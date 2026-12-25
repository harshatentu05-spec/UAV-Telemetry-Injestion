# SKYGRID · Tambaram UAV telemetry

The root Dockerfile builds the Vite dashboard and serves it with FastAPI. The simulator shows 20 virtual aircraft. Monitoring and mission evaluation do not dispatch or control aircraft.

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
