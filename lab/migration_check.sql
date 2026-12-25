-- Run only against a disposable PostgreSQL database, after creating a private
-- schema and loading lab/original.sql, then applying telemetry/init.sql twice.
BEGIN;
INSERT INTO drone_telemetry_records VALUES ('legacy',1,'{}','{}','{}',NULL),('legacy',1,'{}','{}','{}',NULL);
INSERT INTO drone_telemetry_records
SELECT 'client', 1, '{}'::jsonb, '{}'::jsonb, '{}'::jsonb, md5(i::text)::uuid
FROM generate_series(1,100) i ON CONFLICT (event_id) DO NOTHING;
INSERT INTO drone_telemetry_records
SELECT 'client', 1, '{}'::jsonb, '{}'::jsonb, '{}'::jsonb, md5(i::text)::uuid
FROM generate_series(1,100) i ON CONFLICT (event_id) DO NOTHING;
SELECT count(*) AS all_rows, count(event_id) AS keyed_rows,
       count(DISTINCT event_id) AS unique_ids FROM drone_telemetry_records;
DO $$
BEGIN
  IF (SELECT count(*) FROM drone_telemetry_records) <> 102 OR
     (SELECT count(DISTINCT event_id) FROM drone_telemetry_records) <> 100 THEN
     RAISE EXCEPTION 'migration check failed';
  END IF;
END $$;
ROLLBACK;
