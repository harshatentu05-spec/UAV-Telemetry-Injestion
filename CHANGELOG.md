# Changelog

## 0.3.0 · Developer preview

- Added application-owned execution for finite Python consumers using real AMQP and PostgreSQL, with an optional observation hook.
- Added a bounded queue observer for best-effort process interruption. Unavailable ACK and redelivery counts are null.
- Added pytest discovery, a fixture, a live example, paired benchmarks and a container-based Actions workflow.
- Added reviewed dashboard registrations and per-profile checkpoint choices.
- Changed test queues to durable, expiring declarations after a live compatibility failure. This does not test broker restarts or persistent message delivery.
- Preserved the local demonstration and prior controlled SQL handler adapter. Added an optional psutil benchmark extra. No package was published.

## 0.2.0

Initial packaged local runner, SQLite model, SQL effect checker, order and inventory examples, FastAPI dashboard, CLI and MIT license. Original measurements remain available as historical modeled-delivery data.
