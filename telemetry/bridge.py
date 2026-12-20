"""Read-only MAVLink UDP receiver. No commands or heartbeats sent."""
import argparse
import json
import logging
import math
import time
import urllib.request


class Receiver:
    def __init__(self, source):
        self.source = source
        self.battery = {}
        self.last = {}

    def feed(self, msg, now):
        kind = msg.get_type()
        if kind not in ('SYS_STATUS', 'GLOBAL_POSITION_INT'):
            return
        sid = msg.get_srcSystem()
        if not sid or msg.get_srcComponent() != 1:
            return
        if kind == 'SYS_STATUS':
            if 0 <= msg.battery_remaining <= 100:
                self.battery[sid] = now, msg.battery_remaining
            else:
                self.battery.pop(sid, None)
            return
        if sid not in self.battery or now - self.last.get(sid, -1) < 0.5:
            return
        received, percent = self.battery[sid]
        lat, lng = msg.lat / 1e7, msg.lon / 1e7
        if now - received > 10 or abs(lat) > 90 or abs(lng) > 180:
            return
        if msg.relative_alt < 0:
            logging.warning('Skipping negative relative altitude for system %s', sid)
            return
        self.last[sid] = now
        return dict(device_id=f'{self.source.upper()}-{sid:03}', source_type=self.source,
                    timestamp=time.time(),
                    location=dict(lat=lat, lng=lng, altitude_m=msg.relative_alt / 1000),
                    telemetry=dict(battery_pct=percent, operational_state='UNKNOWN',
                                   speed_mps=math.hypot(msg.vx, msg.vy) / 100))


def post(url, packet):
    request = urllib.request.Request(url, json.dumps(packet, allow_nan=False).encode(),
                                     {'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=2) as response:
        return response.status


def main():
    from pymavlink import mavutil
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', choices=['ardupilot', 'px4', 'hardware'], required=True)
    parser.add_argument('--port', type=int, default=14551)
    parser.add_argument('--url', default='http://127.0.0.1:8000/ingest')
    args = parser.parse_args()
    receiver = Receiver(args.source)
    link = mavutil.mavlink_connection(f'udpin:127.0.0.1:{args.port}')
    try:
        while True:
            msg = link.recv_match(blocking=True, timeout=1)
            if msg is None:
                continue
            packet = receiver.feed(msg, time.monotonic())
            if packet:
                try:
                    print(packet['device_id'], post(args.url, packet), flush=True)
                except OSError as exc:
                    logging.warning('Sample dropped, delivery unconfirmed: %s', exc)
    finally:
        link.close()


if __name__ == '__main__':
    main()
