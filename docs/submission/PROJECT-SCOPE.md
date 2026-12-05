# Submission scope and claims

## Project claim

An adapter-driven, black-box runtime verification harness for testing payment-integration business invariants under duplicate, reordered, delayed, and failure-prone webhook delivery.

## Demonstrated in local experiments

- The bundled fixed target passed the nine-scenario lifecycle suite.
- A separately implemented target with different routes and a nested response schema passed the two duplicate-delivery scenarios supported by its adapter.
- The deliberately faulty target failed three targeted safety scenarios, exposing stale-success resurrection after cancellation/refund and duplicate fulfilment across semantically duplicate events.
- A transient-failure target returned HTTP 500 twice and then succeeded; the configured retry mechanism delivered successfully on attempt three.
- The final packaged automated test suite contains eleven tests and passed at packaging time.

## Implemented but not yet demonstrated by a live experiment in the final package

- Retry exhaustion is now serialized as a failed scenario in JSON/Markdown reports. Unit tests cover the failure-result and report behavior; a dedicated live-server exhaustion experiment remains recommended.
- AI-generated candidate evaluation is documented as a repeatable external workflow. No LLM call or generated candidate is bundled.
- GitHub Actions CI is configured but requires pushing the repository to GitHub to observe a hosted run.

## Non-claims

- Not affiliated with, endorsed by, or built on behalf of Stripe.
- Does not call Stripe APIs or handle real money, keys, or customer data.
- Does not implement Stripe's official webhook signature verification.
- Does not integrate directly with Stripe Forge.
- Does not establish that Stripe has a vulnerability or lacks internal tools.
