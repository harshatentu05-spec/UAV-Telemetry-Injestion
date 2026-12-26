# Engineering review for 0.3

## What was verified before the change

The starting [0.2 revision](https://github.com/harshatentu05-spec/UAV-Telemetry-Injestion/tree/c903706650c31484fd72a4fe4a21c8fead052f32) matched the local source tree. It already shipped nine handler-level scenarios, a Python package, CLI, local dashboard, YAML configuration, comparisons and MIT license. The stored benchmark files contain 60 observations each with modeled delivery. All 57 tests passed after enabling both real services locally, including the five broker tests that had previously been skipped.

The old runner called setup and handle in its own process stages, overrode the transaction and controlled all ACKs. Its projection comparison and stable workload were reusable. Its one-batch replay assumptions were unsuitable for a consumer that drains many batches. The new mode launches a registered script directly, reuses publisher confirms and SQL verification, and leaves deliveries to RabbitMQ. The public hook is optional. The handler adapter is still available.

## Alternatives considered

This is a comparison of documented capabilities, not a hands-on performance survey. Products can be extended. Finding no identical documented one-command workflow is not proof of uniqueness.

|Existing approach|Reuse or tradeoff|
|---|---|
|[pytest fixtures](https://docs.pytest.org/en/stable/reference/fixtures.html) and [pytest-rabbitmq](https://pypi.org/project/pytest-rabbitmq/)|Fixture discovery, lifecycle and assertions are established. Broker fixtures help arrange a service. The fixture here adds a registered worker, explicit transaction checkpoints and an SQL oracle.|
|[pytest-exception-script](https://pypi.org/project/pytest-exception-script/)|Scripted exceptions exercise error handling. A hard process exit skips application cleanup and closes the AMQP connection.|
|[Testcontainers](https://pypi.org/project/testcontainers/)|Reusable ephemeral service orchestration. Existing Compose services already supply local endpoints. Avoid requiring a Docker SDK for every developer.|
|[Chaos Toolkit](https://chaostoolkit.org/reference/tutorials/run-flow/)|Probes and fault actions can encode this experiment. Teams already using it can call the CLI and evaluate its exit status.|
|[Jepsen](https://github.com/jepsen-io/jepsen/blob/main/doc/tutorial/05-nemesis.md)|Powerful history checking and nemeses. A known single SQL projection needs a much narrower checker.|
|[Antithesis](https://antithesis.com/docs/reference/fault_types/)|Broader exploration of faults and schedules. A local named checkpoint is sufficient for this test.|
|[Chaos Mesh](https://chaos-mesh.org/docs/2.6.7/simulate-pod-chaos-on-kubernetes/) and [LitmusChaos](https://github.com/litmuschaos/litmus-helm/blob/master/charts/kubernetes-chaos/templates/pod-delete.yaml)|Pod failure is useful for orchestrated deployments. A pod kill alone cannot tell whether this handler committed first.|
|[Steadybit](https://hub.steadybit.com/action/com.steadybit.extension_container.stop) and [Toxiproxy](https://github.com/Shopify/toxiproxy)|Container stops and network disruptions exercise other boundaries. Precise commit-to-ACK placement needs cooperation with the worker.|

The [RabbitMQ transaction discussion](https://stackoverflow.com/questions/2362560/rabbitmq-and-db-transactions) illustrates the problem. Direct pytest plus Pika and psycopg2 is a credible substitute and was faster in this trial. A thin pytest integration around a library preserves the dashboard and CLI without another service. Its value depends on whether reusable diagnostics and repeated failure cases justify adopting the script contract. See the [measured comparison](../benchmarks/README.md).

# Historical review of 0.2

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
