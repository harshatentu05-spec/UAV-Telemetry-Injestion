# SKYGRID engineering review · 25 December 2026

**Decision — Build CommitGap, a regression test for a queue consumer's database effects under process failure.** Keep the telemetry service as the first real fixture. Sell the experiment in interviews. The strongest part is that the old worker actually supplies the counterexample. Someone who only needs a faster bulk importer should start with BatchProbe.

[Run and inspect results](README.md) · [Original tree](https://github.com/harshatentu05-spec/UAV-Telemetry-Injestion/tree/c2c9d35f682c6e189b11af769e4bc8349d4ca2c8) · [Detailed designs](#five-design-reviews) · [Sources](#evidence-register)

## What the repository actually contains

I audited the GitHub default branch deploy/skygrid-demo at c2c9d35. The separate main branch points elsewhere. This is a source review of the paths below. I did not exercise Render or review every feature branch.

|Source at revision|Evidence|Implication|
|---|---|---|
|[Gateway](https://github.com/harshatentu05-spec/UAV-Telemetry-Injestion/blob/c2c9d35/backend/main.py)|FastAPI accepts two packet shapes. A dedicated thread publishes persistent messages with mandatory routing and confirms. A caller waits up to 10 s. The original Python queue is unbounded.|Keep the normalizer and threaded publisher. Timeout can leave the caller uncertain about publication. HTTP success establishes broker acceptance only. The history handler calls blocking psycopg2 inside async code.|
|[Worker](lab/original.py)|Blocking Pika consumer, prefetch 100, global buffer, execute_values, one new SQL connection per flush, timer every two seconds on the consumer thread. Commit precedes individual ACKs.|Useful atomic batch and precisely observable failure window. A blocked database can delay timers or heartbeats. The two seconds are a scheduling interval, not a bound.|
|[Failure path](lab/original.py)|Connection failure sends the batch to the dead-letter path. SQL and ACK errors share a handler that rolls back and rejects even after commit. The DLQ declaration lacks durability.|A rollback cannot undo a completed commit. Sending valid rows to quarantine during an outage and rejecting already ACKed delivery tags are separate risks. No proof of permanent loss here.|
|[Schema](lab/original.sql)|Three JSONB documents, device and floating timestamp, nonunique history index.|Two independent observations could share a timestamp. Assign event identity before publishing.|
|[Generator](simulator/load_test.py)|25 simulated senders despite a comment about 200, indefinite loop, randomized delay after each request, ignored HTTP outcomes and exceptions.|Reuse the payload function only. A slow service suppresses offered load and hides failures.|
|[Compose](docker-compose.yml) and [build](Dockerfile)|Local database volume and init SQL, exposed ports, separate worker and web builds, Vite frontend. The web service supports broker-disabled simulation.|Use a separate internal network with disposable data. A moving map proves neither durability nor queue health.|
|[UI](frontend/src/components/DroneHistoryPanel.jsx) and [tests](telemetry/test_gateway.py)|React history query and a recorder label. Mocked broker in gateway tests. [Bridge](telemetry/bridge.py) supports an optional MAVLink source.|I could not establish replay or incident export from the reviewed default paths. No reuse credit for those features. External input is possible. Historical production traffic is unverified.|

**Hidden capability.** The same synthetic input can be normalized once and replayed byte-for-byte through two worker versions. Before/after data comparison does not need the UI, FastAPI listener, GPU or physical devices. The original batch and ACK order supply deterministic fault boundaries. A simulator is suitable here because the expected output is known.

**Scope choices.** Remove maps, routes, weather, dispatch, WebSockets and Render from the lab path. Preserve the application as a fixture. Do not delete old history. Modify packet identity, timeout handling at the queue boundary, post-commit error handling and the index. Add a bounded supervisor, two transport modes and a checker. The API queue cap limits buffered items only. It does not bound all ASGI tasks or memory. A permanently invalid SQL row can stall the revised worker by repeated retries. A production rollout needs error classification and a tested quarantine policy.

## Evidence and alternatives

Keys refer to direct links in the evidence register.

- **Documented.** RabbitMQ describes redelivery and idempotence (rm) and failure modes of dead lettering (rm2). PostgreSQL supplies a unique-index conflict action (insert). AWS discusses retry intent and reusing identifiers (aws). A database effect and an AMQP acknowledgment have separate completion points.
- **Observed reports.** Stack Overflow (so) frames the same commit gap. Reddit (rd) reports duplicate processing, without proving a broker defect. Hacker News (hn) discusses idempotency tokens and scope. These are examples of confusion and debugging cost. They cannot estimate prevalence or demand.
- **Maintainer signals.** OpenTelemetry Collector resiliency documentation (cn) discusses queue exhaustion. Open issue #12788 (gh at retrieval) describes stale backlog preceding fresh events. #45147 (issue) reports difficult-to-explain drops. #12022 (road) discusses batching direction without a firm timeline. Milestones (gh2) are mutable. These do not establish a missing commercial product.
- **Prior art.** PGVal (PVLDB, vldb) validates processing guarantees and benchmarks Kafka Streams, Storm and Flink. PDSP-Bench (SIGMOD 2025 demo, sig) covers distributed stream benchmarking. OSDI 2025 work (paper) derives semantic checkers for silent failures. Effort spent claiming novelty here would be wasted. The narrower proposition is a readable, executable test for a particular Python consumer and SQL schema.
- **Adjacent evidence.** OSDI 2024 (sched) studies fairness in LLM serving. The rate-control preprint (adapt) explores learned control. These motivate questions, without predicting results on this machine. Netflix's limiter (back), Grafana k6 (k6) and the Google SRE workbook (slo) provide practical baselines.
- **Hypotheses.** A small local harness could be easier to adopt for Python consumers than a full distributed test framework. Adaptive control may outperform a fixed setting during a change in service rate. A fixed cap or SQL constraint may deliver most of the value. Validate adoption by having an unrelated maintainer adapt one fixture and record time and friction.
- **Speculative transfer.** Test duplicate metering for shared compute, reordered inventory reservations, or freshness versus completeness in emergency sensor backlogs using synthetic event logs. No claims about regulated systems, operational readiness or market size.

## Ranking

Each raw rating is 1–10. Score = (20 depth + 20 reuse + 15 usefulness + 15 ease + 10 interview impact + 10 measurability + 5 differentiation + 5 OSS potential) / 10. Ease increases as effort and dependencies decrease. Higher depth means more reasoning about correctness or algorithms. Differentiation rewards a specific contribution relative to named tools. Ties use descending name. These are my assessments, not recruiter survey data. A one-point shift in either leading criterion changes the total by two. The top three are close.

All hours are estimates for a student starting from the audited base, including a basic demo and tests, excluding learning Docker or external product support. At 1–2 hours/day the 28-day budget is 28–56 hours. Estimates above 42 hours carry real schedule risk. Roles % estimates how much of the required component design can be retained or closely adapted. It is an optimistic architectural estimate, never a measured percentage of unchanged code. The code denominator is especially misleading for a repository containing an unused UI. See README for the winner's narrower accounting.

|Rank|Project|Depth|Reuse|Use|Ease|CV|Measure|Diff|OSS|Hours|Roles %|Score|
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|1|CommitGap|9|8|9|9|10|10|7|8|20–30|65|**88.5**|
|2|BatchProbe|8|9|9|9|9|10|5|7|14–22|75|**86.0**|
|3|Quarantine|8|9|9|8|9|9|6|8|19–29|70|**84.5**|
|4|FlowGate|9|8|9|7|9|9|6|7|28–42|65|**82.5**|
|5|DrainFair|9|7|8|8|9|9|8|8|25–38|55|**82.0**|
|6|WALBudget|8|8|8|8|8|9|6|7|18–28|65|**79.5**|
|7|RetryLab|8|7|9|8|8|9|6|7|18–29|55|**79.0**|
|8|OutboxAudit|9|6|9|7|9|9|6|8|30–44|45|**79.0**|
|9|ReplayDiff|8|7|8|8|8|9|7|8|21–34|55|**78.5**|
|10|WebhookProof|7|7|9|8|8|9|6|8|20–32|55|**77.5**|
|11|TailCheck|8|6|9|8|8|9|6|8|20–32|45|**77.5**|
|12|CopySwitch|8|8|8|7|8|9|5|7|24–36|65|**77.5**|
|13|TraceShrink|9|5|8|7|9|9|8|9|27–42|35|**77.0**|
|14|PrefetchFit|8|8|8|7|8|9|5|6|23–36|65|**77.0**|
|15|Waterline|8|6|8|8|8|9|6|7|22–32|45|**75.5**|
|16|QueueScope|6|9|7|9|7|9|4|6|10–14|75|**75.0**|
|17|QuotaClock|8|6|8|7|8|9|6|7|22–34|45|**74.0**|
|18|FaultMatrix|8|7|8|6|8|8|4|6|33–50|55|**72.0**|
|19|BurnReplay|7|6|8|8|7|9|5|7|16–25|45|**72.0**|
|20|StageLens|8|6|8|6|8|8|5|6|32–48|45|**70.5**|
|21|InferFair|9|4|8|6|9|9|5|6|32–50|30|**70.5**|
|22|ProbeGrid|8|6|8|5|8|8|4|6|40–60|45|**68.5**|

## Category decisions

|Goal|Pick|Reason|
|---|---|---|
|Overall, backend and distributed systems|CommitGap|Requires explaining two independent durability boundaries, stable identity, ambiguous outcomes and a falsifiable invariant.|
|Least redevelopment and safest 14 days|QueueScope|10–14 hours. Count acknowledgments and final writes and wait for drain. The ceiling is mainly instrumentation.|
|Best depth per estimated hour|QueueScope|6 / 12 = 0.50 raw depth points per midpoint hour. Among depth ≥8, BatchProbe wins at 8 / 18 = 0.44. This heuristic over-rewards small scopes.|
|AI infrastructure|InferFair|Scheduling is relevant, yet the trace-only prototype cannot substantiate GPU serving improvements.|
|Research|DrainFair|The fresh-versus-backlog fairness tradeoff has strong competing baselines and an explicit practitioner report.|
|OSS upside|TraceShrink|Potentially works across stacks with a documented predicate API. Requires a reproducible history first. CommitGap can supply that later.|

The twelve starting ideas are covered by FlowGate and PrefetchFit (adaptive ingestion and backpressure), BatchProbe and CopySwitch (tuning and write optimization), ProbeGrid (distributed load and performance testing), StageLens (diagnosis), TailCheck (regressions), ReplayDiff (replay), FaultMatrix and CommitGap (failure testing), InferFair (inference) and QueueScope (broker benchmarking). ProbeGrid loses because multiple laptop processes contend for the same CPU. StageLens needs labeled counterexamples before it can claim causation. Tuning a global PostgreSQL configuration is outside the credible time budget.

## Candidate cards

Evidence keys support the underlying problem or related prior work. Differentiation, costs, outcomes and user fit are hypotheses. The demos and CV assessments describe proposals. Only CommitGap has implementation results here.

### CommitGap · developer tool

Backend teams can silently write twice after a crash, inflating usage bills. Evidence keys — **rm so vldb**. Alternatives include PerfTest, Jepsen, PGVal.

- **Proposed distinction** — Pair a frozen worker with a fix and show the exact excess payloads. Core method — Commit hooks, replay suffix and multiset difference.
- **Migration** — Retain producer, mapper, worker, SQL, Compose roles. Add process supervisor and checker. Estimated 65% role reuse and 20–30 hours.
- **CS** — transactions, counters, at-least-once delivery. **Experiment** — Crash after commit against append-only writes, count missing and excess.
- **Placement value** — Strong failure reasoning. **Main risk** — Reused keys hide changed payloads. **Smallest demo** — Kill after 100 writes and compare tables.

### BatchProbe · developer tool

Backend engineers pick batch sizes without knowing the cost in delay. Evidence keys — **pg2 road**. Alternatives include pgbench, PerfTest.

- **Proposed distinction** — Rank settings by deadline-compliant durable rows per second. Core method — Constrained grid search and Pareto pruning.
- **Migration** — Retain producer, worker, broker, schema. Add timers and sweep runner. Estimated 75% role reuse and 14–22 hours.
- **CS** — queueing, percentiles, dominance. **Experiment** — Compare fixed 100/2s with best held-out setting at equal rates.
- **Placement value** — Strong database tuning. **Main risk** — Local disk cache biases results. **Smallest demo** — Show sparse and burst optima.

### Quarantine · library

Data engineers lose good rows when one invalid record poisons a batch. Evidence keys — **rm2 cn**. Alternatives include DLX, per-row inserts.

- **Proposed distinction** — Report per-record dispositions and bound retry work. Core method — Bisect deterministic row errors inside savepoints.
- **Migration** — Retain worker, batch SQL, broker. Add SQLSTATE classifier and rejection ledger. Estimated 70% role reuse and 19–29 hours.
- **CS** — divide and conquer, savepoints. **Experiment** — Inject 1 and 10 bad rows per 100, count valid writes and SQL calls.
- **Placement value** — Strong backend correctness. **Main risk** — Interdependent constraints break isolation. **Smallest demo** — Recover 99 valid records.

### FlowGate · infrastructure component

Service owners accumulate unbounded backlog when storage slows. Evidence keys — **cn back adapt**. Alternatives include Netflix concurrency-limits, broker flow control.

- **Proposed distinction** — Bound admission using measured completion age and queue pressure. Core method — EWMA plus hysteretic AIMD.
- **Migration** — Retain FastAPI, broker, consumer, generator. Add feedback and bounded permits. Estimated 65% role reuse and 28–42 hours.
- **CS** — Little’s law, sampled control. **Experiment** — Step down DB service rate and compare fixed permits on p99, drops, recovery.
- **Placement value** — Strong systems experiment. **Main risk** — Delayed feedback oscillates. **Smallest demo** — Pause writes then restore.

### DrainFair · research prototype

Observability teams see stale backlog delay live alerts after outages. Evidence keys — **gh cn**. Alternatives include FIFO, strict priority queues.

- **Proposed distinction** — Protect fresh events and give backlog a service floor. Core method — Two-class deficit round robin with age promotion.
- **Migration** — Retain broker, worker, packets. Add class routing and age histograms. Estimated 55% role reuse and 25–38 hours.
- **CS** — fair scheduling, starvation. **Experiment** — Compare FIFO and strict priority on age p95 and time to drain.
- **Placement value** — Strong scheduling story. **Main risk** — Misclassified urgency and skew. **Smallest demo** — Restore a stalled collector.

### WALBudget · developer tool

Database owners lack per-payload write cost for JSON ingestion. Evidence keys — **wal pg2**. Alternatives include pg_stat_wal, pgbench.

- **Proposed distinction** — Report incremental WAL bytes per unique row by index. Core method — Paired counter deltas and cost frontier.
- **Migration** — Retain worker, JSONB, schema. Add counter collector and index variants. Estimated 65% role reuse and 18–28 hours.
- **CS** — WAL, B-trees, amplification. **Experiment** — Same input with zero, one and two indexes, compare WAL and lookup p95.
- **Placement value** — Good DB depth. **Main risk** — Other writers contaminate counters. **Smallest demo** — Show cost of a history index.

### RetryLab · research prototype

Service teams amplify overload with synchronized retries. Evidence keys — **aws cn**. Alternatives include SDK backoff, Tenacity.

- **Proposed distinction** — Compare recovery under equal attempt budgets. Core method — Discrete event heap and seeded jitter.
- **Migration** — Retain simulator clock, queue, API. Add retry schedule and outage model. Estimated 55% role reuse and 18–29 hours.
- **CS** — probability, feedback. **Experiment** — Compare fixed, exponential and jittered policies on peak retries.
- **Placement value** — Good reliability tradeoffs. **Main risk** — Unrealistic timing model. **Smallest demo** — Recover 100 virtual clients.

### OutboxAudit · developer tool

Payments teams face inconsistent DB and broker state on dual writes. Evidence keys — **outbox aws**. Alternatives include Debezium outbox, polling relay.

- **Proposed distinction** — Check both missing emissions and repeated effects per transaction. Core method — Transactional outbox plus polling leases and reconciliation.
- **Migration** — Retain broker, SQL, FastAPI. Add relay, consumer ledger. Estimated 45% role reuse and 30–44 hours.
- **CS** — atomicity, locks, lease expiry. **Experiment** — Crash relay versus direct publish and count divergences.
- **Placement value** — Strong transaction design. **Main risk** — Relay retries duplicate sends. **Smallest demo** — Commit order and kill publisher.

### ReplayDiff · framework

API maintainers cannot tell whether replay changed durable semantics. Evidence keys — **paper vldb**. Alternatives include golden tests, Jepsen.

- **Proposed distinction** — Compare database effects across two worker versions under reorder. Core method — Canonicalization and per-key multiset diff.
- **Migration** — Retain normalizer, SQL, generator. Add trace format, field masks. Estimated 55% role reuse and 21–34 hours.
- **CS** — equivalence, hashing. **Experiment** — Seed field mutations and measure recall and false alarms.
- **Placement value** — Good testing signal. **Main risk** — Masks hide real drift. **Smallest demo** — Detect one swapped field.

### WebhookProof · framework

Commerce developers receive duplicate or out-of-order callbacks. Evidence keys — **stripe aws**. Alternatives include Stripe CLI, webhook fixtures.

- **Proposed distinction** — Show wrong final state despite matching event counts. Core method — Permutation generator and versioned state reducer.
- **Migration** — Retain FastAPI, broker, SQL. Add fixture schema and state oracle. Estimated 55% role reuse and 20–32 hours.
- **CS** — state machines, partial orders. **Experiment** — Compare naive last arrival with version-aware reducer.
- **Placement value** — Strong practical backend. **Main risk** — Missing version semantics. **Smallest demo** — Replay cancelled before created.

### TailCheck · developer tool

CI owners mistake noisy tail changes for regressions. Evidence keys — **k6 hist**. Alternatives include k6 thresholds, pytest-benchmark.

- **Proposed distinction** — Explain uncertainty and dropped arrivals together. Core method — Paired run-level bootstrap with effect threshold.
- **Migration** — Retain generator, API, SQL. Add sample recorder and CI gate. Estimated 45% role reuse and 20–32 hours.
- **CS** — quantiles, resampling. **Experiment** — Blind known delays and estimate detection and false positives.
- **Placement value** — Good statistical discipline. **Main risk** — Autocorrelation. **Smallest demo** — Detect a seeded 30 ms delay.

### CopySwitch · infrastructure component

Ingestion maintainers cannot predict when COPY staging pays off. Evidence keys — **pg2 insert**. Alternatives include COPY, execute_values.

- **Proposed distinction** — Learn crossover including conflict cost. Core method — Piecewise fit and threshold selection.
- **Migration** — Retain Postgres, worker, generator. Add staging and merge paths. Estimated 65% role reuse and 24–36 hours.
- **CS** — regression, indexes. **Experiment** — Hold out batch and duplicate ratios, compare fixed strategies.
- **Placement value** — Strong SQL focus. **Main risk** — COPY setup dominates small batches. **Smallest demo** — Show crossover or absence.

### TraceShrink · developer tool

Test maintainers struggle to reduce long failing histories. Evidence keys — **jeps paper**. Alternatives include delta debugging, Hypothesis.

- **Proposed distinction** — Keep required causal predecessors when shrinking. Core method — Dependency graph plus ddmin with repeat checks.
- **Migration** — Retain generator, event records, worker. Add trace runner and failure predicate. Estimated 35% role reuse and 27–42 hours.
- **CS** — DAGs, search, nondeterminism. **Experiment** — Compare plain ddmin on solver calls and retained failure rate.
- **Placement value** — High algorithms signal. **Main risk** — Nonrepeatable errors. **Smallest demo** — Minimize a duplicate sequence.

### PrefetchFit · infrastructure component

Consumer maintainers trade in-flight memory against utilization. Evidence keys — **perf cn**. Alternatives include Static QoS, PerfTest.

- **Proposed distinction** — Tune prefetch independently of batch deadlines. Core method — Bounded hill climb with cooldown.
- **Migration** — Retain Pika worker, broker, simulator. Add RSS sampler and controller. Estimated 65% role reuse and 23–36 hours.
- **CS** — bandwidth-delay product, search. **Experiment** — Compare fixed prefetch under changing service times, RSS and rows/s.
- **Placement value** — Good networking story. **Main risk** — Prefetch below batch stalls flush. **Smallest demo** — Change consumer speed.

### Waterline · library

Analytics engineers miscount windows when events arrive late. Evidence keys — **flink**. Alternatives include Flink watermarks.

- **Proposed distinction** — Small replayable audit of lateness versus freshness. Core method — Heap, per-source watermarks, idle detection.
- **Migration** — Retain timestamps, SQL, generator. Add window state and oracle. Estimated 45% role reuse and 22–32 hours.
- **CS** — event time, ordering. **Experiment** — Compare offline truth at three lateness budgets.
- **Placement value** — Good algorithms. **Main risk** — Idle partitions stall output. **Smallest demo** — Recover late orders.

### QueueScope · developer tool

Teams conflate broker throughput with committed throughput. Evidence keys — **perf rm**. Alternatives include PerfTest.

- **Proposed distinction** — Chart confirmed-to-committed lag for one consumer. Core method — Per-stage counters and drain barrier.
- **Migration** — Retain broker, worker, load script. Add run IDs and monotonic timing. Estimated 75% role reuse and 10–14 hours.
- **CS** — pipeline throughput, Little’s law. **Experiment** — Vary prefetch and compare sink versus broker rate.
- **Placement value** — Moderate instrumentation. **Main risk** — In-flight records skew short tests. **Smallest demo** — Show backlog after publisher stops.

### QuotaClock · library

Multi-tenant API owners need predictable shares during bursts. Evidence keys — **back sched**. Alternatives include Token buckets, gateway rate limits.

- **Proposed distinction** — Audit fairness and unused capacity together. Core method — Hierarchical token buckets with borrowing.
- **Migration** — Retain API, simulator, metrics. Add tenant queues and token ledger. Estimated 45% role reuse and 22–34 hours.
- **CS** — weighted shares, Jain index. **Experiment** — Compare global limiter with two unequal tenants.
- **Placement value** — Good resource allocation. **Main risk** — Identity and burst gaming. **Smallest demo** — Protect quiet tenant.

### FaultMatrix · framework

Operators miss partial failure cases in dependency tests. Evidence keys — **toxi commercial**. Alternatives include Toxiproxy, Antithesis.

- **Proposed distinction** — Rank local scenarios by violated invariants. Core method — Pairwise covering arrays and bounded recovery checks.
- **Migration** — Retain Compose, broker, worker. Add proxy and orchestrator. Estimated 55% role reuse and 33–50 hours.
- **CS** — combinatorics, timeouts. **Experiment** — Compare pairwise matrix against small exhaustive suite on mutation recall.
- **Placement value** — Good testing depth. **Main risk** — Flaky timing. **Smallest demo** — Delay broker and disconnect DB.

### BurnReplay · developer tool

On-call teams need to tune alert noise against missed incidents. Evidence keys — **slo**. Alternatives include Prometheus rule tests.

- **Proposed distinction** — Evaluate alert policies on labeled event timelines. Core method — Rolling sums and multi-window burn rates.
- **Migration** — Retain timestamps, SQL, simulation. Add labels and alert engine. Estimated 45% role reuse and 16–25 hours.
- **CS** — rates, precision, recall. **Experiment** — Compare static and multi-window alerts on detection delay and precision.
- **Placement value** — Moderate SRE value. **Main risk** — Unrealistic incident labels. **Smallest demo** — Replay a spike and slow burn.

### StageLens · developer tool

SREs cannot isolate whether broker or database causes slow drains. Evidence keys — **cn issue**. Alternatives include OpenTelemetry traces, Jaeger.

- **Proposed distinction** — Rank suspect stages with counterfactual checks. Core method — Change points and controlled perturbation.
- **Migration** — Retain worker, API, SQL. Add stage spans and fault labels. Estimated 45% role reuse and 32–48 hours.
- **CS** — correlation, causal inference. **Experiment** — Blind seeded faults and report top-one accuracy.
- **Placement value** — Strong only if validated. **Main risk** — Correlation mistaken for cause. **Smallest demo** — Locate a delayed commit.

### InferFair · research prototype

Inference platform owners face short jobs blocked by long requests. Evidence keys — **sched ai**. Alternatives include vLLM, virtual token counter.

- **Proposed distinction** — Trace-only fairness study under bursty tenants. Core method — Virtual token accounting and priority heap.
- **Migration** — Retain simulator, event logging. Add token cost model and trace importer. Estimated 30% role reuse and 32–50 hours.
- **CS** — weighted fairness, scheduling. **Experiment** — Compare FIFO on per-tenant service gap and simulated first-token delay.
- **Placement value** — Strong AI infra if calibrated. **Main risk** — No GPU validation. **Smallest demo** — Replay two synthetic tenants.

### ProbeGrid · framework

Performance engineers need coordinated load across generators. Evidence keys — **k6 sig**. Alternatives include Locust, k6.

- **Proposed distinction** — Local shard skew and missed-arrival audit. Core method — Rate partitioning, barriers and histogram merge.
- **Migration** — Retain broker, generator, API. Add coordinator and agents. Estimated 45% role reuse and 40–60 hours.
- **CS** — clocks, distributed barriers. **Experiment** — Compare one versus two capped local agents and schedule error.
- **Placement value** — Moderate distributed story. **Main risk** — Shared CPU distorts results. **Smallest demo** — Split a fixed rate.
## Five design reviews

### Shared experimental protocol

These are proposed protocols except where the README links raw observations. Use only the disposable Compose project on one laptop, no public targets, capped containers, synthetic data, no CUDA. Log OS, CPU, power mode, Docker allocation, dependency and image versions, seed and Git revision. Warm up separately. For timed comparisons alternate baseline and treatment order across at least five paired runs per workload. Use identical offered schedules, count rejected and late arrivals, drain with a deadline and invalidate incomplete runs. Use one monotonic host clock for elapsed measurements. Count time to the observed commit, not HTTP acceptance. Record CPU time, peak RSS, errors and queue age. Report per-run p50/p95/p99 and paired differences with ranges. With few samples do not claim stable p99 or statistical significance. Keep durability settings and data size constant. Check a negative control and publish failures too.

### 1 · CommitGap

A worker writes 100 metering samples. The SQL server commits, then the process dies before ACK 1. A queue that redelivers outstanding messages behaves correctly. Without an identity constraint, the second transaction can double a bill. The same risk exists in this project's worker.

PerfTest loads a broker. Its publish and consume counts alone cannot verify a particular SQL projection. Toxiproxy can disturb TCP but cannot by itself choose the instruction immediately after commit. Jepsen can express richer histories but needs a workload and checker. Antithesis documents broad fault injection. PGVal is close academic prior art. The narrow contribution is an inspectable paired regression with a real failing baseline, precise fault placement and a concrete discrepant row.

```mermaid
flowchart TD
 M[Seeded manifest] --> Q[Model or private RabbitMQ]
 Q --> W[One worker process]
 W --> T[Batch transaction]
 T --> D[(SQL rows)]
 T --> A[ACK prefix]
 A --> Q
 S[Parent supervisor] -->|restart after exit| W
 M --> C[Multiset comparison]
 D --> C
```

**Algorithm.** Generate immutable UUIDs and distinct fixture timestamps. Spawn a child, deliver a bounded batch, terminate before commit, after commit, or after floor(n/2) ACKs. Recover the suffix in model mode. Live mode pulls the expected number of actual redeliveries and checks the redelivery flag and drain. For clean and duplicate-submission controls there is no crash. If k ACKs reached the broker after commit, the original should leave 2n−k rows. A pre-commit exit leaves zero before recovery. A unique nonnull key plus conflict-ignore makes a repeated write harmless under the immutable-ID contract.

Build counters E and O over canonical projected tuples. Missing = sum of positive E−O, excess = sum of positive O−E. An altered tuple contributes to both. This catches a missing A replaced by a second B even at equal total counts. Baseline lacks a UUID, so fixtures make the original projection unique. The keyed check includes identity. Expected linear time and space in total bounded payload bytes with a fixed schema. Indexed writes introduce lookup and WAL cost. At scale compare ordered streams or partition by key.

**Systems and migration.** OS process exit closes sockets and abandons the transaction. TCP acceptance does not certify database commit. AMQP tags are channel-local. ACKs and SQL have no shared atomic commit here. Reuse the worker, packet generator, SQL layout and Pika. Add a child supervisor, driver adapters, index and checker. Moderate complexity, 20–30 estimated hours. The original live gateway is outside the experiment.

**Tests.** Repeat both workers across all five scenarios for n = 3, 20, 100. Verify intermediate counts, excess identities, missing records and exit codes. Force commit and ACK exceptions in unit tests. The retry case adds one message to a logical batch, so the runner adjusts the flush threshold. Real broker order, ACK timing, durable restart, multiple consumers and lost publisher confirms require separate tests. Identical IDs with changed payloads are a correctness risk. The unique index protects this table alone. A webhook or email inside the worker needs its own protocol.

**Three minutes.** 0–40 s show commit and ACK lines. 40–100 s run the matrix with images ready. 100–150 s inspect a duplicate and the mid-ACK suffix. 150–180 s show the SQL fix and explain the null-key exception. Questions — Why not ACK first? What if commit succeeds but its response vanishes? How long must keys be retained? After validation use the scoped résumé text in README.

### 2 · BatchProbe

A service that receives one event every second can wait most of a timer interval, while a burst reaches the row cap first. A PostgreSQL load benchmark alone misses queue residence and a broker benchmark misses commit time. The question is which threshold pair makes the most unique rows useful before a fixed deadline.

```mermaid
flowchart TD
 G[Scheduled arrivals] --> Q[Queue]
 Q --> B[Size or age flush]
 B --> P[(PostgreSQL)]
 P --> R[Commit receipts]
 G --> R
 R --> F[Feasible frontier]
```

**Method.** Extract batch and timer parameters, retain the 100/2-second periodic implementation as baseline. Compare caps 1, 10, 50, 100 and oldest-age deadlines 50, 250, 2000 ms. Match prefetch to at least the largest cap and keep it fixed. Start a one-shot timer on the first row. Record effective fill and flush cause in a deque and histogram. Sort configurations by p95 and retain increasing useful throughput. Maximize unique rows committed within 500 ms per wall second subject to zero missing rows and a memory cap. Tune on one trace and validate on another. O(m log m) ranking for m configurations.

**Systems.** OS scheduling jitter, fsync, group commit, TCP round trips, broker credit and queue residence all matter. For steady arrival rate λ and full batches of B, mean fill wait approximates (B−1)/(2λ) without a timer. It is invalid during bursts. Keep connection policy constant, then test pooling separately. Estimated 14–22 hours, low to moderate complexity.

**Tests and demo.** Fake-clock tests for simultaneous timer and size triggers, partial drain, and no double ACK. Use 30-second sparse and burst traces at capped 5 and 100 events/s with a 5-second warmup. Repeat a small shortlist before exploring all 12 pairs. Show baseline wait for 45 s, two stored frontiers for 75 s and a held-out run for 60 s. Small samples and a slow generator can reverse rankings. Questions — Why can larger batches worsen p99? How do you separate connection setup cost? After validation — “Evaluated size and age flush policies against a fixed consumer using held-out arrival traces and deadline-compliant throughput.” Loses because a configuration sweep is less distinctive and environment-sensitive.

### 3 · Quarantine

One constraint violation can abort a whole transaction of valid events. A DLX routes rejected messages but cannot determine which row caused the failure. Per-row commits isolate errors at a cost. The contribution is selective isolation with a strict work budget.

```mermaid
flowchart TD
 B[Received batch] --> S[SQL savepoint]
 S -->|valid| V[Stage accepted rows]
 S -->|row error| H[Split or quarantine singleton]
 H -->|smaller groups| S
 H -->|singleton| L[Rejection ledger]
 V --> C[Commit then ACK]
 L --> C
```

**Method.** Retain execute_values, stable IDs and manual ACKs. Wrap each sub-batch in a savepoint and roll back to it on explicitly supported deterministic row errors. Divide ranges using a stack. Write bad singletons to an idempotent ledger in the same outer transaction. Commit once. Abort and requeue on connectivity, serialization or unknown errors. Cap attempts and record an unresolved disposition when the budget runs out, without ACKing uncertain rows. One bad leaf gives roughly 1 + 2 ceil(log2 n) probes in a balanced tree. All bad rows can cost 2n−1 probes and O(n log n) row work.

**Systems.** Transaction abort state, locks, constraint dependencies, WAL, socket failure, heartbeat deadlines, channel ownership and scheduler stalls constrain batch duration. Cross-row unique conflicts require a defined winner and order. A deferred constraint can fail at commit. Start with independent CHECK constraints only. Moderate complexity, estimated 19–29 hours.

**Tests and demo.** For batches of 100 use 0, 1, 10, 100 invalid rows with known positions. Compare original batch rejection, single-row writes and bisection on valid yield, bad IDs, statements and elapsed time. Force an outage and require no permanent rejection. In three minutes spend one minute showing the bad fixture, one on the split tree and one comparing the ledger with expected IDs. Questions — Why use savepoints? When does splitting make things worse? After validation — “Implemented bounded SQL savepoint bisection and reconciled accepted and quarantined IDs across injected constraint failures.” Loses because SQL error taxonomy and retry policy expand the correctness surface.

### 4 · FlowGate

When the database slows, publisher confirms can remain fast while queue age rises. A fixed queue cap bounds one buffer. Broker flow control protects broker resources. Netflix-style concurrency limiting is a useful baseline but end-to-end storage completion needs its own signal.

```mermaid
flowchart TD
 A[Fixed arrival schedule] --> G[Admission permits]
 G --> Q[Broker]
 Q --> W[SQL consumer]
 W --> R[Commit receipts]
 R --> F[Window controller]
 F --> G
 G --> X[Explicit rejection]
```

**Method.** Retain the FastAPI route, publisher and consumer. Add a bounded dictionary keyed by UUID, a monotonic timestamp deque, and completion receipts. Limit admitted, uncommitted events. Every 500 ms smooth delay with EWMA weight 0.2. After two windows above 500 ms or stale receipts, halve permits down to a floor. After three below 250 ms with demand, increase by one to a cap. Return 429 at capacity. These illustrative parameters need tuning. Missing receipts require expiry and database reconciliation. Never interpret silence as success.

**Systems.** Little’s law L = λW provides a starting estimate only in steady state. Delayed control can oscillate. Distinguish threadpool saturation, TCP backpressure and lock or disk waits. Avoid deadlock by flushing partially filled batches on age. High complexity, estimated 28–42 hours.

**Tests and demo.** Compare fixed limits 10, 50, 100 with AIMD under identical 90-second traces. At second 30 add a 200 ms per-batch delay for 30 seconds inside the owned worker. Report offered, denied, committed, late, peak RSS, time back within target and oscillation. Test lost receipts, idle windows and permit leaks. In three minutes show a fixed run for 45 s, a controller trace for 90 s and compare rejected work for 45 s. Questions — Can a controller win by rejecting everything? What if acknowledgments stop? After validation — “Compared a feedback admission policy with fixed caps under a controlled database slowdown, reporting latency, recovery and rejected work.” Loses on tuning burden and confounding effects from the generator.

### 5 · DrainFair

After an outage, FIFO can make current alerts wait behind obsolete measurements. Strict priority can starve the old queue. OpenTelemetry #12788 supplies a concrete use case. This is a scheduling study for independent records where out-of-order processing is allowed.

```mermaid
flowchart TD
 T[Timestamped input] --> C[Classify on recovery]
 C --> O[Backlog queue]
 C --> N[Fresh queue]
 O --> S[Deficit round robin]
 N --> S
 S --> D[(Idempotent sink)]
 D --> M[Age and service shares]
```

**Method.** Start with a fixed recovery epoch and route pre-epoch input to backlog. Keep two bounded deques and byte deficit counters. Add weighted quanta 1 and 3 per round. Send affordable head items, carrying unused credit for active queues. Clear credit for empty queues. Promote an aged head for one turn with charged service. Measure share during jointly backlogged intervals. A 1:3 ratio targets a quarter of bytes for old data before promotion, subject to packet sizes and sufficient service. Bytes may misrepresent CPU work.

**Systems.** OS fair scheduling analogies, broker prefetch, TCP head-of-line blocking, SQL batching, timestamp skew and out-of-order delivery matter. Keep independent identities and index by event time. Preserve per-key order where required or reject that workload. Reuse generator, worker and broker, add routing, aging and a trace oracle. Moderate to high complexity, estimated 25–38 hours.

**Tests and demo.** Use 1,000 queued items and 60 s of arrivals at 50%, 90%, 110% of measured capacity, capped at 100/s. Compare FIFO and strict priority on fresh age p95, maximum old wait, byte share and outstanding work at cutoff. Test idle classes, oversized events and sustained overload. No scheduler can drain a growing total backlog indefinitely. Show FIFO for 45 s, strict priority for 45 s, then share and age curves for 90 s. Questions — Why bytes instead of messages? Can fairness break causality? After validation — “Evaluated weighted queue draining against FIFO and strict priority using fresh-event delay and backlog service share.” Loses because the urgency model is workload-specific.

## Evidence register

- [rm](https://www.rabbitmq.com/docs/reliability) — Reliability Guide | RabbitMQ
- [pg2](https://www.postgresql.org/docs/15/populate.html) — PostgreSQL: Documentation: 15: 14.4. Populating a Database
- [rm2](https://www.rabbitmq.com/docs/dlx) — Dead Letter Exchanges | RabbitMQ
- [perf](https://perftest.rabbitmq.com/) — RabbitMQ PerfTest
- [aws](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/?did=ba_card) — AWS Builders’ Library on safe retries
- [cn](https://opentelemetry.io/docs/collector/resiliency/) — Resiliency | OpenTelemetry
- [gh](https://github.com/open-telemetry/opentelemetry-collector/issues/12788) — exporterhelper persistent queue: prioritize new data · Issue #12788 · open-telemetry/opentelemetry-collector · GitHub
- [issue](https://github.com/open-telemetry/opentelemetry-collector-contrib/issues/45147) — Exporting failed Dropping data in sending_queue · Issue #45147 · open-telemetry/opentelemetry-collector-contrib · GitHub
- [road](https://github.com/open-telemetry/opentelemetry-collector/issues/12022) — Deprecate the batch processor · Issue #12022 · open-telemetry/opentelemetry-collector · GitHub
- [gh2](https://github.com/open-telemetry/opentelemetry-collector/milestones) — Milestones · open-telemetry/opentelemetry-collector · GitHub
- [paper](https://www.usenix.org/conference/osdi25/presentation/lou) — Deriving Semantic Checkers from Tests to Detect Silent Failures in Production Distributed Systems
- [vldb](https://www.vldb.org/pvldb/vol18/p585-tahir.pdf#page=1) — How Reliable Are Streams? End-to-End Processing-Guarantee Validation and Performance Benchmarking of Stream Processing Systems
- [sig](https://www.dfki.de/en/web/research/projects-and-publications/publication/16433) — Demonstrating PDSP-Bench: A Benchmarking System for Parallel and Distributed Stream Processing
- [sched](https://www.usenix.org/conference/osdi24/presentation/sheng) — Fairness in Serving Large Language Models
- [adapt](https://arxiv.org/abs/2506.11710) — Generalised Rate Control Approach For Stream Processing Applications
- [so](https://stackoverflow.com/questions/2362560/rabbitmq-and-db-transactions/2371287) — database - RabbitMQ and DB transactions - Stack Overflow
- [rd](https://www.reddit.com/r/aws/comments/1p55vuc) — Strange occurrence where messages from Amazon MQ start being delivered twice to services.
- [hn](https://news.ycombinator.com/item?id=45757097) — Semantic but important point, Kafka is not a queue, it's a distributed append on... | Hacker News
- [back](https://github.com/Netflix/concurrency-limits/blob/main/README.md) — concurrency-limits/README.md at main · Netflix/concurrency-limits · GitHub
- [k6](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/dropped-iterations/) — Dropped iterations | Grafana k6 documentation
- [ai](https://docs.vllm.ai/en/stable/benchmarking/cli/) — Benchmark CLI - vLLM
- [flink](https://nightlies.apache.org/flink/flink-docs-stable/docs/ops/debugging/debugging_event_time/) — Debugging Windows & Event Time | Apache Flink
- [jeps](https://github.com/jepsen-io/jepsen) — GitHub - jepsen-io/jepsen: A framework for distributed systems verification, with fault injection · GitHub
- [toxi](https://github.com/shopify/toxiproxy) — GitHub - Shopify/toxiproxy: :alarm_clock: A TCP proxy to simulate network and system conditions for chaos and resiliency testing · GitHub
- [commercial](https://antithesis.com/docs/reference/fault_types/) — Fault types | Antithesis Docs
- [outbox](https://microservices.io/patterns/data/transactional-outbox) — Pattern: Transactional outbox
- [slo](https://sre.google/workbook/alerting-on-slos/?hl=bg) — Google SRE - Prometheus Alerting: Turn SLOs into Alerts
- [hist](https://github.com/HdrHistogram/HdrHistogramJS) — GitHub - HdrHistogram/HdrHistogramJS: TypeScript port of HdrHistogram · GitHub
- [insert](https://www.postgresql.org/docs/15/sql-insert.html) — PostgreSQL conflict handling
- [stripe](https://docs.stripe.com/webhooks) — webhook delivery contract
- [wal](https://www.postgresql.org/docs/15/monitoring-stats.html#MONITORING-PG-STAT-WAL-VIEW) — PostgreSQL WAL counters
