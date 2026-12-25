import math
import time
from uuid import UUID, uuid4


def normalize_telemetry(payload: dict) -> dict:
    """Normalize simulator and synthetic load-test telemetry."""

    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")

    # Existing simulator format
    if all(key in payload for key in ("device_id", "location", "telemetry")):
        device_id = payload["device_id"]
        location = payload["location"]
        telemetry = payload["telemetry"]

        if not isinstance(location, dict) or not isinstance(telemetry, dict):
            raise ValueError("'location' and 'telemetry' must be objects.")

        lat = location.get("lat")
        lng = location.get("lng")
        altitude = location.get("altitude_m", 0)
        battery = telemetry.get("battery_pct")
        speed = telemetry.get("speed_mps", 0)
        state = telemetry.get("operational_state", "UNKNOWN")
        order = telemetry.get("active_order")
        destination = telemetry.get("destination")
        source_type = payload.get("source_type", "simulator")

    # Existing synthetic load-test format
    elif all(key in payload for key in (
            "drone_id", "flight_dynamics",
            "propulsion_systems", "tactical_sensors"
    )):
        device_id = payload["drone_id"]
        flight = payload["flight_dynamics"]
        propulsion = payload["propulsion_systems"]
        sensors = payload["tactical_sensors"]

        if not all(isinstance(x, dict) for x in (flight, propulsion, sensors)):
            raise ValueError("Telemetry sections must be objects.")

        gps = sensors.get("gps") or {}
        battery_state = propulsion.get("battery_state") or {}

        if not isinstance(gps, dict) or not isinstance(battery_state, dict):
            raise ValueError("'gps' and 'battery_state' must be objects.")

        lat = gps.get("latitude")
        lng = gps.get("longitude")
        altitude = flight.get("altitude_meters", 0)
        battery = battery_state.get("capacity_remaining_percent")

        knots = flight.get("airspeed_knots", 0)
        try:
            speed = float(knots) * 0.514444
        except (TypeError, ValueError):
            raise ValueError("Airspeed must be numeric.")

        state = "UNKNOWN"
        order = None
        destination = None
        source_type = payload.get("source_type", "synthetic_load")

    else:
        raise ValueError("Unsupported telemetry format.")

    if not isinstance(device_id, str) or not device_id.strip():
        raise ValueError("A non-empty device ID is required.")

    try:
        lat, lng, altitude, battery, speed = map(
            float, (lat, lng, altitude, battery, speed)
        )
        timestamp = float(payload.get("timestamp", time.time()))
    except (TypeError, ValueError):
        raise ValueError("Coordinates and telemetry values must be numeric.")

    if not all(math.isfinite(x) for x in (
            lat, lng, altitude, battery, speed, timestamp
    )):
        raise ValueError("Telemetry values must be finite.")

    if not -90 <= lat <= 90 or not -180 <= lng <= 180:
        raise ValueError("GPS coordinates are out of range.")

    if not 0 <= battery <= 100:
        raise ValueError("Battery must be between 0 and 100.")

    if altitude < 0 or speed < 0:
        raise ValueError("Altitude and speed cannot be negative.")

    event_id = payload.get("event_id")
    if event_id is not None:
        if not isinstance(event_id, str) or "timestamp" not in payload:
            raise ValueError("Client event_id requires a UUID string and stable timestamp.")
        event_id = str(UUID(event_id))
    return {
        "event_id": event_id or str(uuid4()),
        "device_id": device_id.strip(),
        "timestamp": timestamp,
        "location": {
            "lat": lat,
            "lng": lng,
            "altitude_m": altitude,
        },
        "telemetry": {
            "battery_pct": battery,
            "speed_mps": speed,
            "operational_state": state,
            "active_order": order,
            "destination": destination,
            "source_type": source_type,
        },
        "processed_at_gateway": int(time.time()),
    }
