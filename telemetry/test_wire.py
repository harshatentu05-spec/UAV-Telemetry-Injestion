"""Loopback MAVLink UDP to HTTP smoke test. No aircraft required."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from threading import Thread
from pymavlink import mavutil
from bridge import Receiver, post


class Sink(BaseHTTPRequestHandler):
    def do_POST(self):
        self.server.sample = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.send_response(200)
        self.end_headers()


def check():
    rx = mavutil.mavlink_connection('udpin:127.0.0.1:0')
    port = rx.port.getsockname()[1]
    tx = mavutil.mavlink_connection(f'udpout:127.0.0.1:{port}', source_system=3, source_component=1)
    try:
        tx.mav.sys_status_send(0, 0, 0, 0, 12000, 0, 81, 0, 0, 0, 0, 0, 0)
        tx.mav.global_position_int_send(100, 129249000, 801000000, 32000, 12300, 300, 400, 0, 0)
        receiver = Receiver('ardupilot')
        for kind in ['SYS_STATUS', 'GLOBAL_POSITION_INT']:
            msg = rx.recv_match(type=kind, blocking=True, timeout=2)
            assert msg is not None, kind
            packet = receiver.feed(msg, 1)
        with HTTPServer(('127.0.0.1', 0), Sink) as server:
            server.timeout = 3
            thread = Thread(target=server.handle_request)
            thread.start()
            assert post(f'http://127.0.0.1:{server.server_port}/ingest', packet) == 200
            thread.join()
            assert server.sample['device_id'] == 'ARDUPILOT-003'
            assert server.sample['telemetry']['battery_pct'] == 81
            assert server.sample['telemetry']['speed_mps'] == 5
            assert server.sample['location']['altitude_m'] == 12.3
            print('UDP to HTTP passed', server.sample)
    finally:
        rx.close()
        tx.close()


if __name__ == '__main__':
    check()
