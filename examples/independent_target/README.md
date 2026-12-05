# Independent target demonstration

This is a separately implemented merchant service with a different observation route and response schema.
It demonstrates that the verifier is not coupled to `app.application`: use `adapters/independent_target.json`.

It intentionally implements only a minimal paid/fulfilment contract for the two duplicate-delivery scenarios.
It is a compatibility demonstration, not a complete payment system.
