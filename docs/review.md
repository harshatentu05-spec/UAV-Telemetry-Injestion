# Engineering review

## Audit and migration

The starting point was [57b7276](https://github.com/harshatentu05-spec/UAV-Telemetry-Injestion/tree/57b7276b5e1bc4a1aed6c4cd9c3924985d3aa6d1). The seven branches included a separate default deployment branch and incident-review experiments. I reconstructed the file inventory from commit history and inspected the lab, SQL, backend, packaging, UI and deployment paths. The gateway answered /health with the broker disabled. Pytest initially lacked the optional MAVLink package. After installing it, 22 discovered tests passed. A five-event CLI baseline produced ten rows after a post-commit exit and eight after two ACKs. The old harness considered reproduction of those duplicates an expected result.

The old repository had two service definitions, a map-focused Vite frontend, duplicated FastAPI/Uvicorn requirements, unused database clients, empty backend modules, global batch state and a hardcoded lab schema. The runner monkey-patched a particular worker. The archived UI was not an experiment dashboard. Its historical simulations and load script do not provide measured integrity evidence.

The current branch preserves the earlier revision through its parent. It reuses the seeded manifest, process-exit checkpoints, SQL conflict rule, Pika confirmation and ACK fencing, SQL comparison and FastAPI approach. Consumer-specific data conversion, hardcoded credentials, mapping dependencies and deployment files are absent from the new tree. A packaged HTML/CSS/JS dashboard avoids a Node build for Python users. The project is local by design. No hosted service was changed.

New runs use independent files, database schemas and queues. No old database tables are renamed or dropped. Old reports measure a different contract. Keep them with the archived revision. Replace the old paired lab command with separate vulnerable and idempotent runs. A failing baseline now returns exit code 1. The previous deployment remains separate.

## Engineering context

- [RabbitMQ acknowledgements and confirms](https://www.rabbitmq.com/docs/confirms) distinguishes publisher confirmation from consumer completion. The tool records those separately.
- [Idempotent consumer pattern](https://microservices.io/patterns/communication-style/idempotent-consumer.html) describes tracking processed IDs in the same transaction as the business effect. The inbox example demonstrates this when the business table itself permits duplicates.
- [Medium case study on e-commerce microservices](https://medium.com/%40rhutu.takle/practical-projects-e-commerce-microservices-product-order-inventory-payment-and-notification-941232a31383) illustrates an inbox around order processing. This is practitioner context, not independent proof of demand.
- [Celery task documentation](https://docs.celeryq.dev/en/stable/userguide/tasks.html) describes late ACKs and worker-loss behavior. An adapter result does not establish what a deployed task framework will requeue.
- [Pact messaging](https://docs.pact.io/implementation_guides/jvm/consumer/junit5) addresses message contracts. CommitGap targets durable effects after a known process exit. Both checks can be useful.
- [PGVal, PVLDB](https://www.vldb.org/pvldb/vol18/p585-tahir.pdf) studies end-to-end processing guarantees. This work applies established ideas to a small Python/SQL test fixture. It makes no novelty or market-adoption claim.

The next highest-value validation is running the full RabbitMQ matrix on the supplied private Compose stack. Follow it with an independent team's adapter before promising compatibility with other frameworks.
