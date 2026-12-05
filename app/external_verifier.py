from __future__ import annotations
import argparse, concurrent.futures, json, time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote
import httpx
from .signatures import sign_payload

ROOT = Path(__file__).resolve().parents[1]

class VerificationConfigurationError(ValueError):
    pass

def load_json(path: Path) -> dict[str, Any]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise VerificationConfigurationError(f"File not found: {path}") from None
    except json.JSONDecodeError as exc:
        raise VerificationConfigurationError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(obj, dict):
        raise VerificationConfigurationError(f"{path} must contain a JSON object")
    return obj

def validate_scenario(s: dict[str, Any], source: str = "scenario") -> None:
    if not isinstance(s.get("name"), str) or not s["name"].strip():
        raise VerificationConfigurationError(f"{source}.name must be non-empty")
    if not isinstance(s.get("events"), list) or not s["events"]:
        raise VerificationConfigurationError(f"{source}.events must be a non-empty array")
    if not isinstance(s.get("expected"), dict) or not s["expected"]:
        raise VerificationConfigurationError(f"{source}.expected must be a non-empty object")
    for i, step in enumerate(s["events"]):
        if not isinstance(step, dict):
            raise VerificationConfigurationError(f"{source}.events[{i}] must be an object")
        event = step.get("event", step)
        if not isinstance(event, dict) or not {"id", "type", "data"}.issubset(event):
            raise VerificationConfigurationError(f"{source}.events[{i}] needs an event with id, type, data")
        if not isinstance(event["data"], dict):
            raise VerificationConfigurationError(f"{source}.events[{i}].data must be an object")
        if "deliver" in step and (not isinstance(step["deliver"], int) or not 1 <= step["deliver"] <= 100):
            raise VerificationConfigurationError(f"{source}.events[{i}].deliver must be an integer from 1 to 100")

def validate_adapter(a: dict[str, Any]) -> None:
    for key in ("name", "health", "webhook", "observation"):
        if key not in a:
            raise VerificationConfigurationError(f"Adapter missing {key}")
    if not isinstance(a["health"].get("path"), str):
        raise VerificationConfigurationError("Adapter.health.path must be a string")
    for key in ("path", "signature_header", "secret"):
        if key not in a["webhook"]:
            raise VerificationConfigurationError(f"Adapter.webhook missing {key}")
    for key in ("path_template", "field_map"):
        if key not in a["observation"]:
            raise VerificationConfigurationError(f"Adapter.observation missing {key}")
    if not isinstance(a["observation"]["field_map"], dict):
        raise VerificationConfigurationError("Adapter.observation.field_map must be an object")
    if a.get("reset") and not {"path"}.issubset(a["reset"]):
        raise VerificationConfigurationError("Adapter.reset requires path")

def nested(payload: Any, dotted: str) -> Any:
    value = payload
    for part in dotted.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value

def _send_one(base_url: str, adapter: dict[str, Any], event: dict[str, Any],
              timeout: float, retry: dict[str, Any]) -> dict[str, Any]:
    cfg = adapter["webhook"]
    raw = json.dumps(event, separators=(",", ":"), sort_keys=True).encode()
    headers = {"Content-Type": "application/json", cfg["signature_header"]: sign_payload(raw, cfg["secret"])}
    attempts = max(1, int(retry.get("max_attempts", 1)))
    backoff = float(retry.get("backoff_seconds", 0.1))
    retry_codes = set(retry.get("status_codes", [429, 500, 502, 503, 504]))
    last = None
    with httpx.Client(base_url=base_url, timeout=timeout) as client:
        for attempt in range(1, attempts + 1):
            try:
                response = client.post(cfg["path"], content=raw, headers=headers)
                if response.status_code in retry_codes and attempt < attempts:
                    time.sleep(backoff * (2 ** (attempt - 1)))
                    continue
                response.raise_for_status()
                try: body = response.json()
                except ValueError: body = response.text
                return {"event_id": event["id"], "event_type": event["type"],
                        "attempts": attempt, "http_status": response.status_code, "response": body}
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last = str(exc)
                if attempt < attempts:
                    time.sleep(backoff * (2 ** (attempt - 1)))
                    continue
                raise
    raise RuntimeError(last or "delivery failed")

def _observe(client: httpx.Client, adapter: dict[str, Any], order_id: str,
             expected: dict[str, Any], polling: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    obs = adapter["observation"]
    path = obs["path_template"].format(order_id=quote(order_id, safe=""))
    deadline = time.monotonic() + float(polling.get("timeout_seconds", 0))
    interval = max(0.01, float(polling.get("interval_seconds", 0.1)))
    last_payload: dict[str, Any] = {}
    last_actual: dict[str, Any] = {}
    while True:
        response = client.get(path)
        response.raise_for_status()
        last_payload = response.json()
        last_actual = {k: nested(last_payload, v) for k, v in obs["field_map"].items()}
        if all(last_actual.get(k) == v for k, v in expected.items()):
            return last_payload, last_actual
        if time.monotonic() >= deadline:
            return last_payload, last_actual
        time.sleep(interval)

def run_scenario(base_url: str, scenario: dict[str, Any], adapter: dict[str, Any],
                 timeout: float = 5.0) -> dict[str, Any]:
    validate_scenario(scenario); validate_adapter(adapter)
    base_url = base_url.rstrip("/")
    event_results = []
    order_id = scenario.get("order_id", "order_123")
    with httpx.Client(base_url=base_url, timeout=timeout) as client:
        health = client.get(adapter["health"]["path"])
        health.raise_for_status()
        if health.status_code != adapter["health"].get("expected_status", 200):
            raise RuntimeError(f"Unexpected health status: {health.status_code}")
        if adapter.get("reset"):
            method = adapter["reset"].get("method", "POST").upper()
            if method not in {"POST", "PUT", "DELETE"}:
                raise VerificationConfigurationError("reset method must be POST, PUT or DELETE")
            reset = client.request(method, adapter["reset"]["path"])
            reset.raise_for_status()

    retry = scenario.get("delivery", {}).get("retry", {})
    for step in scenario["events"]:
        copies = int(step.get("deliver", 1))
        if copies < 1 or copies > 100:
            raise VerificationConfigurationError("event deliver must be between 1 and 100")
        delay = float(step.get("delay_before_seconds", 0))
        if delay > 0: time.sleep(delay)
        event = step.get("event", step)
        if "event" in step:
            copies = int(step.get("deliver", 1))
        if step.get("parallel", False) and copies > 1:
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(copies, 16)) as pool:
                futures = [pool.submit(_send_one, base_url, adapter, event, timeout, retry) for _ in range(copies)]
                event_results.extend(f.result() for f in futures)
        else:
            for _ in range(copies):
                event_results.append(_send_one(base_url, adapter, event, timeout, retry))

    expected = scenario["expected"]
    with httpx.Client(base_url=base_url, timeout=timeout) as client:
        payload, actual = _observe(client, adapter, order_id, expected, scenario.get("observation", {}))
        # Capture optional event journal for diagnosis when adapter exposes it.
        journal = None
        journal_path = adapter.get("event_journal", {}).get("path")
        if journal_path:
            r = client.get(journal_path)
            r.raise_for_status()
            journal = r.json()

    checks = {key: {"expected": value, "actual": actual.get(key),
                    "passed": actual.get(key) == value} for key, value in expected.items()}
    return {
        "scenario": scenario["name"], "description": scenario.get("description", ""),
        "target_url": base_url, "adapter": adapter["name"],
        "passed": all(c["passed"] for c in checks.values()), "checks": checks,
        "event_responses": event_results, "observed_payload": payload,
        "event_journal": journal,
    }

def write_report(results: list[dict[str, Any]], output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    summary = {"generated_at": datetime.now(timezone.utc).isoformat(),
               "scenario_count": len(results),
               "passed_count": sum(r["passed"] for r in results),
               "failed_count": sum(not r["passed"] for r in results),
               "passed": bool(results) and all(r["passed"] for r in results),
               "results": results}
    jp, mp = output_dir/f"runtime-suite-{stamp}.json", output_dir/f"runtime-suite-{stamp}.md"
    jp.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    lines = ["# Runtime Verification Report", "",
             f"- Scenarios: **{summary['scenario_count']}**",
             f"- Passed: **{summary['passed_count']}**",
             f"- Failed: **{summary['failed_count']}**",
             f"- Overall: **{'PASS' if summary['passed'] else 'FAIL'}**", ""]
    for r in results:
        lines += [f"## {r['scenario']} — {'PASS' if r['passed'] else 'FAIL'}", "",
                  r.get("description", ""), "",
                  "| Invariant | Expected | Actual | Result |", "|---|---:|---:|---|"]
        for k, c in r["checks"].items():
            lines.append(f"| `{k}` | `{c['expected']}` | `{c['actual']}` | {'PASS' if c['passed'] else 'FAIL'} |")
        lines.append("")
    mp.write_text("\n".join(lines), encoding="utf-8")
    return jp, mp

def failed_scenario_result(base_url: str, adapter: dict[str, Any], scenario: dict[str, Any], exc: Exception) -> dict[str, Any]:
    """Turn delivery/observation failures into reportable scenario failures."""
    detail = f"{type(exc).__name__}: {exc}"
    if isinstance(exc, httpx.HTTPStatusError):
        detail = f"HTTP {exc.response.status_code} for {exc.request.method} {exc.request.url}"
    return {
        "scenario": scenario.get("name", "unnamed-scenario"),
        "description": scenario.get("description", ""),
        "target_url": base_url.rstrip("/"),
        "adapter": adapter.get("name", "unknown-adapter"),
        "passed": False,
        "checks": {"execution": {"expected": "scenario completes and invariants are evaluated",
                                  "actual": detail, "passed": False}},
        "event_responses": [], "observed_payload": None, "event_journal": None,
        "error": detail,
    }

def main():
    p = argparse.ArgumentParser(description="Black-box payment integration runtime verifier")
    p.add_argument("--base-url", required=True)
    p.add_argument("--adapter", default=str(ROOT/"adapters"/"local_demo.json"))
    p.add_argument("--scenario", action="append")
    p.add_argument("--scenarios-dir", default=str(ROOT/"scenarios"))
    p.add_argument("--output", default=str(ROOT/"reports"))
    p.add_argument("--timeout", type=float, default=5.0)
    a = p.parse_args()
    try:
        if a.timeout <= 0:
            raise VerificationConfigurationError("--timeout must be greater than zero")
        adapter = load_json(Path(a.adapter)); validate_adapter(adapter)
        paths = [Path(x) for x in a.scenario] if a.scenario else sorted(Path(a.scenarios_dir).glob("*.json"))
        if not paths:
            raise VerificationConfigurationError("No scenario files found")
        results = []
        for path in paths:
            try:
                scenario = load_json(path)
                result = run_scenario(a.base_url, scenario, adapter, a.timeout)
            except (httpx.HTTPError, RuntimeError, VerificationConfigurationError, ValueError) as exc:
                # Keep failures in the suite report instead of aborting before evidence is written.
                try:
                    scenario = load_json(path)
                except Exception:
                    scenario = {"name": path.stem, "description": "Scenario could not be loaded"}
                result = failed_scenario_result(a.base_url, adapter, scenario, exc)
            results.append(result)
            print(f"{'PASS' if result['passed'] else 'FAIL'} {result['scenario']}")
            if result.get("error"):
                print(f"  ERROR: {result['error']}")
            for key, check in result["checks"].items():
                print(f"  {'✓' if check['passed'] else '✗'} {key}: expected={check['expected']} actual={check['actual']}")
        jp, mp = write_report(results, Path(a.output))
        passed = sum(r["passed"] for r in results)
        print(f"\nSUITE {'PASS' if passed == len(results) else 'FAIL'}: {passed}/{len(results)}")
        print(f"Reports: {jp} | {mp}")
        if passed != len(results):
            raise SystemExit(1)
    except (httpx.HTTPError, VerificationConfigurationError, OSError, ValueError) as exc:
        if isinstance(exc, httpx.ConnectError):
            print("ERROR: Cannot connect to the target application. Check that the server is running and the base URL and port are correct.")
        elif isinstance(exc, httpx.HTTPStatusError):
            print(f"ERROR: Target returned HTTP {exc.response.status_code} for {exc.request.method} {exc.request.url}")
        else:
            print(f"ERROR: {exc}")
        raise SystemExit(2)

if __name__ == "__main__":
    main()
