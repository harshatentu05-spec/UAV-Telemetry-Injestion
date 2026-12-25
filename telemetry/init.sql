CREATE TABLE IF NOT EXISTS drone_telemetry_records (
    drone_id TEXT NOT NULL,
    timestamp DOUBLE PRECISION NOT NULL,
    flight_dynamics JSONB NOT NULL,
    propulsion_systems JSONB NOT NULL,
    tactical_sensors JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS drone_telemetry_history_idx
    ON drone_telemetry_records (drone_id, timestamp DESC);

-- Nullable for pre-migration rows. Apply before restarting the worker.
ALTER TABLE drone_telemetry_records ADD COLUMN IF NOT EXISTS event_id UUID;
CREATE UNIQUE INDEX IF NOT EXISTS telemetry_event_id_idx
    ON drone_telemetry_records (event_id);
