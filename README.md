# SKYGRID · Fleet monitoring and incident review

[Open the Tambaram simulation](https://uav-telemetry-injestion.onrender.com/)

An operator following 20 moving aircraft can miss a low battery or mistake a frozen marker for a current location. SKYGRID flags stale telemetry, groups repeated warnings into incidents and lets the operator inspect the readings that led up to the alert. This project uses simulated aircraft for demonstration. It sends no flight commands.

## A 60-second walkthrough

1. Inspect the server fleet. Select UAV-03, open the flight recorder and query its recent readings.
2. Choose Run Demo to switch to six browser-simulated aircraft. Open Alerts / Logs. Critical incidents appear ahead of advisories.
3. Choose History beside an alert. Query the aircraft and compare speed, battery and position. A heartbeat timeout means the last observation is stale, not that the aircraft has landed.
4. Acknowledge the incident. It remains visible in the log. A recurrence or escalation needs fresh acknowledgement. Export the JSON report before refreshing or switching sources. The log retains active conditions and the last 100 ended conditions in the current tab.

## Where the data goes

| Configuration | Storage | Behavior |
|---|---|---|
| Browser demo | Tab memory | Up to 120 samples per aircraft. Reset, exit or refresh clears them. |
| Standalone gateway | Server memory | Latest 120 samples per simulated aircraft. Restart clears them. |
| Local Compose | RabbitMQ → worker → PostgreSQL | Full simulator records go to drone_telemetry_records in the postgres_data volume. |
| Optional hosted archive | External PostgreSQL with SSL | With ENABLE_BROKER=false and DATABASE_URL configured, a background thread samples the server fleet every 30 seconds. |

The optional archive creates public.skygrid_sim_samples_v1 and uses 120 rolling slots per aircraft, up to 2,400 rows for 20 IDs. It stores roughly one hour of continuous simulation, not a forensic archive. Supply a dedicated database user with permission to create this table and read and write its rows. Use a hosted connection string in Render's secret environment settings. Never commit credentials. Leave DATABASE_URL unset on Render when your database only exists on your laptop. If the archive is unavailable the simulator continues and history uses memory. Check /health for simulator_archive and last_archive_write. Browser demo samples stay on the client.

## Reproduce the WebSocket check

Run a single local gateway from backend with ENABLE_BROKER=false and uvicorn main:app --port 8856. From the repository root run python telemetry/check_stream.py with Python 3.11+ and websockets installed. Run node --test tests/incidents.test.js from frontend for incident lifecycle checks.

In a 15-second local run, five simultaneous test clients each received 300 distinct simulator samples from all 20 aircraft. The same 300 samples were delivered to each client, for 1,500 deliveries. The test exercises broadcast fan-out. It does not measure maximum throughput, network latency, physical aircraft performance or database write capacity.

## Render web service

Use the branch containing this change. Select Docker, leave Root Directory blank, set Dockerfile Path to ./Dockerfile and use the repository root for the Docker build context. Leave the Docker command override empty. The image listens on PORT. Set the health check to /health.

For a standalone simulation set ENABLE_BROKER=false and TELEMETRY_MODE=simulator. No database is required for the map. In this configuration POST /ingest and database history are unavailable. The UI uses the current origin and upgrades its WebSocket to wss on HTTPS. A backend-only build redirects / to /docs and does not include the UI.

After deployment visit /, check /health for telemetry_mode, and confirm /drones returns 20 IDs. In browser developer tools check /ws/telemetry for new messages. Use one gateway process and instance because snapshot and socket state are in memory.

## Local persistence

Set POSTGRES_PASSWORD to a URL-safe local development password in the shell, then run:

```sh
docker compose up --build telemetry-api telemetry-worker
```

Open http://localhost:8000/ and check /drones/UAV-01/history after the first flush. Compose initializes new PostgreSQL volumes using telemetry/init.sql. For an existing database missing the table, apply that file with psql. Keep existing volumes intact. Rebuild after source changes.

The worker flushes at 100 records or on a two-second timer. The gateway returns HTTP 200 after broker confirmation for /ingest. This does not guarantee storage. Check broker_ready and the history endpoint separately. The default broker settings are for private local development. Do not expose the unauthenticated ingestion endpoint or broker to untrusted networks. Restrict access before connecting external feeds.

## Read-only MAVLink

Set TELEMETRY_MODE=mixed to include simulator and external vehicles, or external to disable the built-in simulator. Recreate the gateway after changes. Keep RabbitMQ enabled for external packets. Run the bridge on the host:

```sh
python -m pip install pymavlink==2.4.50
python telemetry/bridge.py --source px4 --port 14551
```

Forward UDP to 127.0.0.1 on the chosen port. Alternatives are --source ardupilot and --source hardware. Use distinct ports per bridge and unique system IDs per source. Override --url for a different trusted /ingest endpoint.

The bridge needs component 1 SYS_STATUS with a battery percentage within ten seconds and GLOBAL_POSITION_INT. It skips negative relative altitudes because the gateway rejects them. It reports receipt time, horizontal ground speed and unknown flight state. It sends at most two samples per second per system, with no durable retry. Source labels are self-reported. External rows leave the REST snapshot after 15 seconds without updates. There is no position fix quality check. Use for development only.

## Checks

```sh
python -m pip install -r backend/requirements.txt pytest httpx pymavlink==2.4.50
python -m pytest telemetry/test_gateway.py
python telemetry/test_wire.py
cd frontend
npm ci
npm run lint
npm run build
```

Gateway tests mock broker delivery. The wire test sends MAVLink frames over local UDP to an HTTP capture server. Verify live broker, worker, database and a real simulator separately.
