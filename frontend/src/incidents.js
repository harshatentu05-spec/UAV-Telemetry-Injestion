// Each condition is tracked once until it clears. A recurrence needs a new acknowledgement.
export function conditions(drones) {
  const result = [];
  for (const d of drones) {
    const label = d.callsign || d.id;
    function add(type, severity, title, desc) {
      result.push({ id: type + '-' + d.id, droneId: d.id, label, type, severity, title, desc,
        battery: d.battery ?? null, lastSeen: d.lastSeen ?? null, lat: d.lat ?? null, lng: d.lng ?? null });
    }
    if (d.status === 'OFFLINE') {
      add('offline', 'critical', 'Telemetry timeout', label + ' · No fresh packet for over 8 seconds. Position and battery are stale.');
      continue;
    }
    if (d.operationalState === 'LOW_BATTERY_HOLD' || d.status === 'CRITICAL' || (d.battery != null && d.battery <= 15)) {
      add('battery-critical', 'critical', 'Critical battery', label + ' · ' + (d.battery ?? 'Unknown') + '% remaining. Review recent readings.');
    } else if (d.status === 'WARNING' || (d.battery != null && d.battery <= 30)) {
      add('battery-low', 'warning', 'Low battery', label + ' · ' + (d.battery ?? 'Unknown') + '% remaining.');
    }
    if (d.proximityThreat) {
      add('proximity', 'critical', 'Proximity alert', label + ' · Check the reported position and boundary overlay.');
    }
  }
  return result;
}

export function incidentReducer(state, action) {
  if (action.type === 'ack') {
    return { ...state, active: state.active.map(row =>
      row.id === action.id && !row.acknowledgedAt ? { ...row, acknowledgedAt: action.now } : row) };
  }
  const { source, now, drones } = action;
  const previous = new Map((state.source === source ? state.active : []).map(row => [row.id, row]));
  const active = conditions(drones).map(item => {
    const old = previous.get(item.id);
    previous.delete(item.id);
    return { ...item, openedAt: old?.openedAt ?? now, acknowledgedAt: old?.acknowledgedAt ?? null };
  }).sort((a, b) => Number(!!a.acknowledgedAt) - Number(!!b.acknowledgedAt)
    || Number(b.severity === 'critical') - Number(a.severity === 'critical') || a.openedAt - b.openedAt);
  const closed = Array.from(previous.values(), row => ({ ...row, endedAt: now }));
  return { source, active, past: [...closed, ...(state.source === source ? state.past : [])].slice(0, 100) };
}

export function exportReport(state) {
  const report = { ...state, exportedAt: new Date().toISOString(), timeUnit: 'Unix milliseconds' };
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' }));
  link.download = 'skygrid-' + state.source + '-incidents.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
