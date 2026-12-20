CREATE TABLE IF NOT EXISTS drone_telemetry_records (
    drone_id TEXT NOT NULL,
    timestamp DOUBLE PRECISION NOT NULL,
    flight_dynamics JSONB NOT NULL,
    propulsion_systems JSONB NOT NULL,
    tactical_sensors JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS drone_telemetry_history_idx
    ON drone_telemetry_records (drone_id, timestamp DESC);
