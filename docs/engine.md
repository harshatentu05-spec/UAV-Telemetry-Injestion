# Evidence model

```mermaid
flowchart TD
  S[Seeded manifest] --> Q[Modeled queue or confirmed AMQP publish]
  Q --> W[Worker subprocess]
  W --> T[Handler batch in SQL transaction]
  T --> C[Commit returns]
  C --> A[ACK prefix]
  W -->|checkpoint exit| R[Observe persisted rows]
  R --> N[Replacement subprocess]
  N -->|unacknowledged deliveries| T
  A --> V[SQL projection and drain check]
  S --> V
  V --> J[JSON verdict]
```

## Application-owned execution in 0.3

The CLI, pytest fixture and local API call one supervisor. It records the seed, payload fingerprint and a fresh run ID. Setup creates a private schema and a durable queue with a five-minute idle expiry. Confirmed publication completes before the registered script starts. In external and instrumented modes the worker owns its DDL, sessions, consume loop, transactions, retry decisions, acknowledgement order and shutdown. Only a finite drain-and-exit worker is supported. It can process multiple batches. The supervisor can restart it once.

- **External** uses the application directly. A separate observer arms before worker launch and watches for the first decline in ready messages. The supervisor then terminates only its registered child. Scheduling can allow further work before exit. Successful termination does not establish an exact instruction or prove broker redelivery. If the process finishes before the observer can confirm interruption the run is inconclusive.
- **Instrumented** records explicit application calls. The first matching hook exits with code 73. The replacement starts without injection. Receipt and ACK counters are optional, application-reported observations. The billing example counts the real AMQP redelivered flags and uses synchronous passive declarations as ACK fences. The supervisor verifies the exit marker and code, queries the intermediate SQL state, then checks queue drain and final effects separately.
- **Verification** compares all effect IDs and, when enabled, values against the original manifest. The queue's ready count alone never yields PASS. A successful result is scoped to these checks. A worker that performs no observation callbacks leaves those metrics unknown. A pre-commit failure after a hidden prior commit can surface as premature persistence. Place the first hook in the first transaction. When the worker has not completed DDL, the intermediate count is unknown.

See [the environment contract](external.md), [pytest](pytest.md) and [local safety](../SECURITY.md). The remainder of the checkpoint table describes the original handler-level adapter.

## Adapter injections

One batch, one initial consumer and at most one recovery consumer per run. The supervisor invokes fixed Python stages without a shell. A checkpoint is recorded before the child calls os._exit(73), which skips normal cleanup. The supervisor requires both the marker and exit code. Real process termination will close open DB sockets. Rollback is inferred from transaction rules and intermediate SQL observations. A low-level WAL rollback record is not observed.

|Scenario|Injection|Recovery|
|---|---|---|
|normal|None|No restart|
|crash-before-processing|After receipt, before transaction|Full batch|
|crash-mid-batch|After floor(n/2) handler calls|Full batch|
|crash-before-commit|After final handler, before commit|Full batch|
|crash-after-commit|After successful commit, before ACK|Full batch|
|crash-mid-ack|After floor(n/2) ACKs|Remaining suffix|
|duplicate|Republish the first ID at the end of the same batch|No restart or broker redelivery required|
|consumer-offline|After publication, hold consumer startup for one second|Start first worker|
|database-locked|Exclusive SQLite lock until first attempt observes SQLITE_BUSY and exits 74|Release lock and replay|

Recovery is part of interruption scenarios. Temporary unavailability is scoped to the consumer or an isolated SQLite file. No server is deliberately stopped. No randomly timed crash. The short polling waits observe process state or await deliveries. They do not select the failure boundary.

## Adapter transport and measurements

Local and postgres modes supply a deterministic in-memory sequence persisted in a temporary manifest. The modeled delivery layer replays the suffix indicated by the ACK prefix. It cannot test broker behavior. RabbitMQ mode uses a unique expiring queue, confirmed mandatory publishes, manual basic_get, channel-local delivery tags, and a passive queue RPC after the tested ACK prefix. On replacement it requires the expected body, order and broker redelivery flag. A reorder or unexpected flag is inconclusive. Missing deliveries can time out. The final queue must be empty. This deliberately narrow test assumes a single consumer, ordered deliveries, no concurrent publisher and no broker restart.

Submitted includes intentional duplicates. Published records modeled submissions or a checkpointed count of confirmed sends. Acknowledged counts the observed ACK prefix and completed batch ACKs. On interrupted infrastructure calls counts are last observed progress, not proof that later frames did or did not arrive. Redelivery counts reflect recovery receipts, not duplicate database effects. Failed attempts count observed injected exits and stage errors. Timeline events use monotonic elapsed time. Recovery spans post-exit inspection to replacement completion. Duration includes setup, process launch, verification and cleanup. A separate cleanup allowance of up to six seconds can extend the requested deadline.

## Correctness checks

For each expected ID let m be the expected number of effects and c the observed row count.

- Missing events count IDs with c = 0. Missing effects sum max(m − c, 0).
- Excess effects sum max(c − m, 0) for known IDs only.
- Unexpected effects count all rows containing unknown IDs.
- Wrong values count known-ID rows that fail exact integer equality. This overlaps other categories.
- Observed rows = expected rows − missing effects + excess effects + unexpected effects.

The checker builds counters and issue lists. Counting is linear in events and rows, with O(k log k) sorting for k affected identities. A 20,000-row ceiling prevents unbounded report growth in ordinary adapters. Missing records describe the verification point. They cannot prove permanent loss. Queue and schema names include a new run UUID. The generator's event IDs are stable across matching inputs. The manifest hash distinguishes changed values or order.

## Safe operation and limitations

The dashboard binds to loopback, checks Host and write origins, requires a custom request header, and accepts one experiment at a time. It is intended for a trusted workstation. Do not reverse proxy, port-forward or publicly expose it. The CLI is independent. The runner kills only children it started. Cancellation is cooperative at the supervisor and enforced on an active child. Cleanup releases temporary files and drops only the per-run schema and queue. If the supervisor itself is killed, check for stale schemas and discard the dedicated test environment. A failed cleanup is reported.

The tool omits driver tracebacks and adapter output from reports. On infrastructure errors run doctor, check dependencies and permissions, then inspect the stage and exception class. Confirm the fixture schema, column types and adapter behavior separately. Reports are stored locally without authentication. History reads the local run directory. Archive it periodically for large workloads.

A unique index with conflict-ignore assumes immutable identity and values. Conflicting reuse of an ID and downstream side effects outside SQL need additional application-specific checks. This test does not model multiple concurrent consumers, distributed consensus, power failures or a production throughput profile.
