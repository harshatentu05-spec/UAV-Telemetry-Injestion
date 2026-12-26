# Live application recovery study

**Result.** Both approaches detected the same defect in all six paired vulnerable runs. Both verified the two defenses in all twelve paired corrected runs. Direct pytest was faster at every size. CommitGap reduced application-specific harness code in this example and retained per-run diagnostics. No independent developer usability study or setup time measurement was performed.

## Correctness

[Raw trial records](live.jsonl) cover 108 runs on real services. Each CommitGap cell has two repetitions per policy at each of 10, 100 and 1,000 unique events. The worker processes batches of ten. Every crash run exited at the first selected checkpoint and launched one replacement against the outstanding queue. Instrumentation observed RabbitMQ's redelivered flags. The supervisor inspected committed SQL effects from a separate connection and checked the final projection. No additional publish happens during recovery.

|100 unique IDs|Confirmed publishes / ACKs|Redelivered|Rows at exit|Final append|Final unique|Final inbox|
|---|---:|---:|---:|---:|---:|---:|
|Normal|100 / 100|0|—|100|100|100|
|One duplicate submission|101 / 101|0|—|101|100|100|
|Before commit|100 / 100|10|0|100|100|100|
|After commit, before ACK|100 / 100|10|10|110|100|100|
|After five ACKs|100 / 100|5|10|105|100|100|

All sizes showed the same **excess** counts. Under append, one repeated submission produced one extra row, the interrupted commit-to-ACK interval produced ten and partial ACK produced five. Remaining cases had zero excess. The pre-commit result is consistent with rollback of the interrupted transaction. Duplicate submission is distinct from broker redelivery.

- CommitGap recorded 72 PASS and 18 intentional FAIL verdicts across 90 runs. All saw exactly the requested number of distinct IDs. There were zero missing, unexpected or wrong-valued effects, no infrastructure errors, timeouts or inconclusives and 90 confirmed cleanups.
- The 18 direct controls covered only the after-commit case. Twelve passed and six exposed ten extra rows each. No expected ID/value pair was missing. Both approaches reproduced the same SQL verdict on every matched pair.
- These counts apply to the instrumented billing importer. An uninstrumented interrupt cannot guarantee which transaction was hit. The earlier 120 modeled trials below are separate.

## Cost of the two harnesses

Both run the same [worker](../examples/billing/worker.py), seed 42, UUIDs, amounts, transaction sizes, fault location and fixes. Both use a fresh queue and schema, confirmed publication, real process exit, restart, a queue drain check and comparisons against expected SQL rows. [Direct pytest](../examples/billing/test_conventional.py) uses a [plain Python callback](../examples/billing/probe.py). It checks a multiset of ID/value pairs and records ACK and replay counts. [Assisted pytest](../examples/billing/test_recovery.py) uses the [public callback](../examples/billing/instrumented.py) and [profile](../examples/billing/commitgap.yaml). It also separates missing, unexpected, excess and wrong-valued effects, retains a timeline, stores JSON and supports dashboard comparison.

|Physical lines including blanks|Direct|Assisted|
|---|---:|---:|
|Existing worker changed after standalone baseline|0|0|
|Test module|133|15|
|Test callback or wrapper|16|5|
|YAML|0|10|
|Application-specific test total|149|30|

The direct module also covers normal startup and contains its configuration. The assisted test relies on the installed framework and uses the same service setup. Both use an existing observer seam in the 96-line worker. A separate 11-line profile demonstrates uninstrumented use. The figures describe this checkout, not a general savings estimate. A team with reusable fixtures may need far less direct code. The example was constructed for evaluation. It supplies no adoption evidence.

## Timing and resource observations

The [driver](live.py) calls both Python test helpers in one interpreter, outside pytest collection. Each after-commit row below summarizes six trials, two per policy. Order alternates within each pair. Elapsed time includes setup, worker startup and replacement, verification and cleanup. CommitGap also spawns supervised stage processes and writes a report. Recovery is measured from detection of the worker exit through SQL inspection and completion of the replacement. The direct control does not separately measure recovery.

|Events|Method|Median wall ms|Min–max ms|Median CPU ms|Median sampled peak MiB|Median recovery ms|
|---:|---|---:|---:|---:|---:|---:|
|10|Direct|247.4|245.8–294.6|170|77.2|—|
|10|CommitGap|1097.8|1063.6–1217.4|985|91.8|334.5|
|100|Direct|309.1|256.0–318.9|190|77.5|—|
|100|CommitGap|1096.9|1095.8–1168.6|975|92.1|380.3|
|1000|Direct|684.0|629.9–826.5|405|78.3|—|
|1000|CommitGap|1626.0|1553.9–1804.6|1320|93.4|690.0|

Shared Linux x86_64 host, AMD EPYC 9V74 label, Python 3.12.16, RabbitMQ 4.0.5, PostgreSQL 16.2, Pika 1.5.2 and psycopg2-binary 2.9.13. Services ran directly on loopback. [A separate CI run](https://github.com/harshatentu05-spec/UAV-Telemetry-Injestion/actions/runs/51893903006) exercised Docker Compose with PostgreSQL 15 and RabbitMQ 4. CI duration and these timings are separate measurements.

Host load was uncontrolled. CPU uses os.times for this process and waited children. Memory sums RSS for the driver and descendants every 25 ms and can double-count shared pages or miss short peaks. Neither includes database or broker processes. Two repetitions per variant are insufficient for precise performance estimates. This study makes no throughput or scaling claim. For a single already-covered failure keep direct tests. Consider the plugin for repeated scenarios or when persistent, comparable evidence matters.

## Reproduce

Use the [installation and service setup](../README.md) and the same shell. The optional bench extra installs psutil only for measurement. Keep interpreter optimizations off. The driver requires an unused output file and writes assisted reports to local history.

```sh
python -m pip install ".[live,test,bench]"
python benchmarks/analyze.py
python benchmarks/live.py results.jsonl
python benchmarks/analyze.py results.jsonl
```

The first analysis validates the committed artifact without services. The second validates the new run including every combination, SQL counts, redelivery evidence and cleanup. The script raises on deviations. For direct standalone testing see the [billing instructions](../examples/billing/README.md).

## Historical 0.2 handler study

120 end-to-end trials with real worker processes and **modeled message delivery**. [SQLite data](local.json) and [PostgreSQL data](postgres.json) each contain 60 observations. Recorded on a shared Linux x86_64 environment, AMD EPYC 9V74 host CPU label, approximately 9.7 GiB visible memory, Python 3.12.16, SQLite 3.55.0, PostgreSQL 16.2 on loopback. CPU allocation and host load were uncontrolled. Both matrices ran concurrently. Timing includes Python startup, verification and cleanup. Do not interpret these as production throughput or a database speed comparison.

The input seed was 42. Sizes 3 and 100, two implementations, five scenarios, three repetitions. Variant order alternated. Observations are [run ID, final rows, elapsed milliseconds, recovery milliseconds or null]. Each group includes the median and sample standard deviation of duration.

|Scenario|Vulnerable rows for 3 / 100|Idempotent rows for 3 / 100|
|---|---|---|
|Normal|3 / 100|3 / 100|
|Before commit|3 / 100|3 / 100|
|After commit|6 / 200|3 / 100|
|Mid ACK|5 / 150|3 / 100|
|Duplicate submission|4 / 101|3 / 100|

Counts were identical across all repetitions and both databases. No missing, unexpected or wrong-valued rows were observed. The vulnerable consumer's duplicate effects are intentional failing controls. Example timing for 100 events after commit:

|Backend|Vulnerable median (sample SD)|Idempotent median (sample SD)|
|---|---:|---:|
|SQLite|760.9 ms (17.2)|762.5 ms (18.9)|
|PostgreSQL|1252.4 ms (102.3)|1079.9 ms (91.8)|

Run from the repository root after installation. The second command requires a disposable PostgreSQL service with the environment in the main README. Use a new output path.

```sh
python benchmarks/matrix.py --out my-local.json
python benchmarks/matrix.py --mode postgres --out my-postgres.json
```

The optional rabbitmq mode runs the same scenarios against both live services. These two historical files contain no live broker results. The benchmark checks invariants with Python assertions, so keep interpreter optimization disabled. See tests/test_services.py for integration coverage.
