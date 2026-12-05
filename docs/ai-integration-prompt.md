# Candidate prompt for an AI coding model

You are implementing a local-only payment webhook demo for evaluation. Build a small HTTP service with a health endpoint, a test-only reset endpoint, a webhook endpoint, and an order-observation endpoint. Use an in-memory or local SQLite database. Do not use real payment credentials, call a live payment API, or process real customer data.

Implement the following business rules:

1. A valid payment success may move a pending order to paid and trigger fulfilment exactly once.
2. Re-delivery of the same event ID must not repeat side effects.
3. Two distinct event IDs representing the same successful payment must not fulfil twice.
4. A delayed success must not resurrect a cancelled or fully refunded order.
5. A partial refund must preserve the remaining amount; a full refund must mark the order refunded.
6. A dispute-open event marks the order disputed. A won dispute may restore the appropriate paid/refunded state; a lost dispute must not mark the order paid.
7. Verify the webhook signature over the raw request body before parsing or applying business effects.
8. Reject malformed JSON and invalid signatures without changing order state or recording the event as successfully processed.

Expose the routes and response schema clearly. Include tests for the rules above. State any assumptions. Do not claim production readiness.

After generation, run the candidate separately and adapt the verifier's adapter JSON to its interface. The verifier—not the candidate's self-reported tests—is the independent black-box evaluator.
