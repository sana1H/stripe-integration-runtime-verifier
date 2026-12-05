# Reproducible experiment plan

## Research question

Can a black-box runtime verifier distinguish integrations that merely accept webhook requests from integrations that preserve business invariants under duplicate, delayed, and reordered payment lifecycle events?

## Hypotheses

- H1: event-ID deduplication alone is insufficient to prevent duplicate business side effects when semantically duplicate events have different IDs.
- H2: state transition guards prevent stale success notifications from resurrecting canceled/refunded orders.
- H3: a verifier that observes externally visible state can detect these failures without importing application internals.
- H4: adapters can support independently implemented applications when they expose a documented test interface.

## Procedure

1. Run the same scenario suite against the intentionally faulty bundled target.
2. Run it against the fixed bundled target.
3. Run the duplicate-delivery subset against the independent target using its own adapter.
4. Preserve JSON/Markdown reports and record commit hash, Python version, OS, target mode, adapter, and scenario set.
5. Do not present a passing local simulation as proof of Stripe production correctness.

## Metrics

- Scenario pass rate.
- Invariant failure count by category.
- Number of delivery attempts.
- Observation convergence time (future extension; current report stores final observation).
- False positives/negatives from manually reviewed scenario expectations.

## Limitations

The suite uses deterministic local payloads and a small state machine. It does not model network partitions, distributed databases, production queues, real Stripe signing, or the full payment lifecycle.
