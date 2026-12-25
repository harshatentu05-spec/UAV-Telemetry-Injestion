# Reproduction record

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

The optional rabbitmq mode runs the same scenarios against both live services. No RabbitMQ results are included. The benchmark checks invariants with Python assertions, so keep interpreter optimization disabled. See tests/test_services.py for integration coverage.
