"""Straight-line server simulation only. The polygon is a UI fixture, not airspace data."""
from math import ceil, isfinite

RESTRICTED = ((12.9800,80.1500), (13.0100,80.1650), (13.0050,80.1950),
              (12.9750,80.1850), (12.9650,80.1600))


def touches_zone(start, end, polygon=RESTRICTED):
    """Separating-axis test for a closed segment and the fixed convex fixture."""
    if len(polygon) < 3 or not all(isfinite(x) for p in (*polygon, start, end) for x in p):
        return True
    edges = list(zip(polygon, polygon[1:] + polygon[:1])) + [(start, end)]
    for a, b in edges:
        nx, ny = a[1] - b[1], b[0] - a[0]
        zone = [x*nx + y*ny for x, y in polygon]
        path = [x*nx + y*ny for x, y in (start, end)]
        if max(path) < min(zone) - 1e-12 or max(zone) < min(path) - 1e-12:
            return False
    return True


def screen(start, end, distance_m, battery, speed, burn, reserve):
    # Simulator consumes a full second on the final partial step of each leg.
    if (not all(map(isfinite, (distance_m, battery, speed, burn, reserve, *start, *end)))
            or distance_m <= 0 or speed <= 0 or burn <= 0
            or not 0 <= battery <= 100 or not 0 <= reserve <= 100):
        return {"required_pct": None, "reasons": ["INVALID_INPUT"]}
    required = 2 * ceil(distance_m / speed) * burn + reserve
    reasons = []
    if battery < required:
        reasons.append("INSUFFICIENT_BATTERY")
    if touches_zone(start, end):
        reasons.append("RESTRICTED_ZONE")
    return {"required_pct": required, "reasons": reasons}
