# Evaluating an AI-generated payment integration

## What this phase delivers

The verifier can evaluate a candidate payment integration as a black-box HTTP service. It does not need to know whether the candidate was written by a human, an LLM, or a coding agent. The candidate must expose the endpoints described by an adapter, or the adapter must be configured to match the candidate's existing routes and response fields.

This is an **evaluation workflow**, not an LLM agent, code generator, Stripe Forge plugin, or automatic code-repair loop. No model API is called by this repository.

## Reproducible workflow

1. Ask a coding model to create a small payment-webhook integration in a disposable local project. Use the prompt in `ai-integration-prompt.md`.
2. Keep the generated candidate separate from this verifier. Do not give the candidate access to real Stripe credentials or production data.
3. Run the candidate locally and identify its health, webhook, reset, and order-observation routes.
4. Copy `adapters/local_demo.json` to a new adapter file. Change only the routes, signature header/secret, and dotted response field mappings needed to match the candidate. The verifier signs the exact JSON bytes using the adapter's configured local HMAC scheme.
5. Run a focused scenario first, then the complete suite:

```powershell
python -m app.external_verifier --base-url http://127.0.0.1:9000 --adapter adapters/candidate.json --scenario scenarios/duplicate_event_id.json
python -m app.external_verifier --base-url http://127.0.0.1:9000 --adapter adapters/candidate.json
```

6. Preserve both JSON and Markdown reports. Record the candidate model, model version, prompt, generation date, code commit, adapter, scenario set, and environment alongside the reports. Repeat with a second model or prompt if making a comparative claim.
7. Inspect each failure. A failing scenario is evidence that the candidate failed this test under this setup; it is not proof of a Stripe platform defect.

## Suggested evaluation dimensions

- Correctness: payment state and lifecycle invariants match expected values.
- Idempotency: same event redelivery and semantically duplicate events do not repeat side effects.
- Ordering: stale or delayed events do not resurrect cancelled/refunded orders.
- Resilience: configured transient delivery retries are bounded; observation polling handles delayed state visibility.
- Security boundary: invalid signatures are rejected before business effects.
- Evidence quality: preserve raw reports, candidate revision, prompt, and exact scenario configuration.

## Important limits

The included local apps use a prototype HMAC-SHA256 header, not Stripe's timestamped `Stripe-Signature` verification protocol. The example business state machine is intentionally small. A real Stripe integration should use Stripe's official SDK and webhook-signature verification, test clocks/test mode where appropriate, and never use real customer or payment data in this experiment. The verifier's black-box interface still requires an adapter and does not guarantee compatibility with arbitrary applications.
