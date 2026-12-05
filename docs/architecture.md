# Architecture and design notes

## Runtime path

1. Scenario loader validates a declarative event sequence and expected invariants.
2. Adapter translates the verifier's abstract operations into the target's HTTP contract.
3. Delivery engine sends signed test payloads, supports repeated and parallel delivery, and retries configured transient failures.
4. Observation engine polls the target's public read API until expected state appears or a deadline expires.
5. Invariant checker compares observed values to expectations.
6. Report writer records the complete evidence, including event responses and optional event journal.

## Trust boundary

The verifier does not import target application code or inspect its database. It sees the target only over HTTP. The independent target example uses different paths, a different signature header, a different secret, and nested JSON response fields to exercise adapter mapping.

## Invariants

- Event-ID idempotency: a redelivery with the same event ID should not be applied twice.
- Business-effect idempotency: semantically equivalent events with distinct IDs must not create duplicate fulfilment.
- Monotonic lifecycle constraints: stale success should not resurrect a fully refunded or canceled order.
- Monetary correctness: partial refunds preserve the remaining amount; full refund reaches zero.
- Dispute correctness: open/lost/won outcomes are represented distinctly.

## Important model boundaries

The demo is a deliberately small state machine, not a full Stripe object model. It uses integer minor currency units and a simplified one-order/one-payment relationship. It does not implement multiple captures, multiple partial-refund objects with independent IDs, subscription billing, Connect, tax, currency conversion, asynchronous payment method settlement, inventory reservations, real fulfilment compensation, or production-grade dispute accounting.

The HMAC scheme is local test signing only. A real Stripe adapter must use Stripe's documented timestamped webhook signature verification, raw request body handling, and official SDK or equivalent verified implementation. Never reuse these test secrets in production.
