# Stripe Integration Runtime Verifier — v1.0 research prototype

A local research prototype for **black-box runtime verification of payment integrations**. It tests whether externally visible business state remains correct when webhook-like events are duplicated, reordered, or represent refunds, disputes, cancellations, and retries.

This is an independent learning/research project. It is not affiliated with Stripe, does not connect to Stripe, and does not move money.

## What the final prototype includes

- Black-box HTTP verification; verifier does not import the target app or inspect its database.
- Declarative JSON scenarios and configurable adapters.
- Event-ID redelivery and semantic duplicate testing.
- Sequential and parallel duplicate delivery.
- Configurable retries for transient network errors and HTTP 429/5xx responses.
- Eventual-consistency observation polling with a deadline.
- Payment lifecycle cases: success, failure, cancellation, partial/full refund, dispute opened, dispute won/lost.
- Optional target event journal in diagnostic reports.
- JSON and Markdown suite reports with invariant-level results; delivery/observation errors are recorded as failed scenarios so evidence is still written.
- A second, independently implemented FastAPI target with a different API path and nested response schema, proving adapter-based decoupling.
- Faulty and fixed target modes for reproducible negative/positive experiments.
- AI-generated candidate evaluation workflow and reusable generation prompt (model invocation remains external/manual).
- GitHub Actions workflow for automated pytest execution.

## Requirements

- Python 3.10+
- Windows, macOS, or Linux
- No Stripe account or API key required

## Windows PowerShell setup

Run from the extracted project root (the directory containing `requirements.txt`):

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that terminal, then activate again.

## Run the bundled target

Terminal 1:

```powershell
.\.venv\Scripts\Activate.ps1
$env:APP_MODE = "fixed"
$env:DB_PATH = ".\fixed-target.db"
$env:ENABLE_TEST_ENDPOINTS = "1"
python -m uvicorn app.server:app --host 127.0.0.1 --port 8002
```

Terminal 2:

```powershell
.\.venv\Scripts\Activate.ps1
python -m app.external_verifier --base-url http://127.0.0.1:8002
```

Expected: all bundled scenarios pass. The intentionally faulty target should fail safety scenarios:

```powershell
# Stop the fixed target with Ctrl+C, then:
$env:APP_MODE = "faulty"
$env:DB_PATH = ".\faulty-target.db"
python -m uvicorn app.server:app --host 127.0.0.1 --port 8002
```

Run the same verifier command. It should fail at least the full-refund/stale-success and duplicate-fulfilment invariants. Some scenarios are deliberately specified for the fixed model and are expected to expose faulty behaviour.

## Run only selected scenarios

```powershell
python -m app.external_verifier --base-url http://127.0.0.1:8002 --scenario scenarios/refund_out_of_order.json
python -m app.external_verifier --base-url http://127.0.0.1:8002 --scenario scenarios/semantic_duplicate.json --scenario scenarios/partial_refund.json
```

## Run the independent target (adapter compatibility experiment)

Use another terminal and a different port:

```powershell
$env:INDEPENDENT_DB = ".\independent.db"
python -m uvicorn examples.independent_target.server:app --host 127.0.0.1 --port 8003
```

In a separate terminal:

```powershell
python -m app.external_verifier --base-url http://127.0.0.1:8003 --adapter adapters/independent_target.json --scenario scenarios/duplicate_event_id.json --scenario scenarios/semantic_duplicate.json
```

The independent example intentionally supports only the duplicate-delivery subset. It is not expected to pass refund/dispute scenarios.

## Run tests

```powershell
python -m pytest -q
```

## Scenario format

A scenario contains:
- `name`, `description`
- `events`: ordered list of event objects or `{ "event": ..., "deliver": N, "parallel": true }` delivery steps
- optional `delivery.retry` settings
- optional `observation.timeout_seconds` and `interval_seconds`
- `expected`: canonical field values checked after delivery

All event amounts are integer minor units (e.g. 10000 = 100.00 in a two-decimal currency).

## Adapter contract

An adapter describes:
- health endpoint and expected status
- optional test-only reset endpoint
- webhook endpoint, signature header, and local test secret
- observation URL template and canonical-to-JSON field map
- optional event journal endpoint

An adapter is not magic compatibility: the target must expose a testable HTTP contract with the information required by the selected scenarios.

## Safety and limitations

- Use only local loopback (`127.0.0.1`) for this prototype.
- The reset route is destructive test functionality; it is enabled only through an explicit environment variable in the bundled target. Never expose it publicly.
- The local HMAC signature is **not** Stripe's timestamped `Stripe-Signature` protocol.
- No real Stripe API calls, keys, payments, refunds, or customer data are used.
- The business model is simplified. Real payment systems need more careful treatment of partial refunds, multiple refund objects, multiple captures, asynchronous payment methods, retries, disputes, chargebacks, inventory and fulfilment compensation.
- The dispute/refund transitions here are explicit prototype assumptions, not a universal accounting policy.
- Scenarios are hypotheses and tests, not claims that Stripe has these defects in production.

## Project structure

- `app/external_verifier.py` — independent scenario runner, retry/delivery engine, polling, invariant checks, reports
- `app/application.py` — bundled target app, faulty/fixed modes
- `app/database.py` — target persistence
- `app/server.py` — ASGI entry point
- `app/signatures.py` — local test-only HMAC
- `adapters/` — target API contracts
- `scenarios/` — lifecycle and reliability cases
- `examples/independent_target/` — separately implemented target
- `tests/` — automated tests
- `docs/` — architecture and experiment design

## Final validation and submission status

- Automated local test suite: **11 passed** in the packaged environment at finalization.
- Previously executed user experiments (documented in the project conversation): fixed demo 9/9; independent adapter 2/2; faulty demo exposed 3 intended safety failures out of 9; transient HTTP 500 retry succeeded on attempt 3.
- Retry exhaustion and other per-scenario execution errors are now represented as failed scenario results and included in reports. The new reporting path is covered by automated tests; do not claim a live retry-exhaustion server experiment unless you run it yourself.

This is a submission-ready **research prototype**, not a production-ready Stripe integration test product. The AI-generated integration phase is supplied as a reproducible evaluation workflow and prompt, but the model-generated candidate itself must still be created and run separately. This repository does not call an LLM, integrate directly with Stripe Forge, or prove that Stripe has a production defect. Any AI-model comparison requires recording the exact model/version, prompt, candidate commit, adapter, and reports. The local HMAC scheme is not Stripe's real webhook-signature protocol.
