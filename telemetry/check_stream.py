"""Measure unique telemetry samples across simultaneous read-only local clients."""
import asyncio
import json
import time
import websockets


async def measure(clients=5, seconds=15):
    ready = asyncio.Barrier(clients)
    async def listen():
        async with websockets.connect("ws://127.0.0.1:8856/ws/telemetry") as socket:
            await asyncio.wait_for(ready.wait(), timeout=10)
            deadline = time.monotonic() + seconds
            events = set()
            while (remaining := deadline - time.monotonic()) > 0:
                try:
                    msg = json.loads(await asyncio.wait_for(socket.recv(), remaining))
                except asyncio.TimeoutError:
                    break
                events.add((msg["device_id"], msg["timestamp"]))
            return events
    results = await asyncio.gather(*(listen() for _ in range(clients)))
    print(json.dumps(dict(seconds=seconds, clients=clients,
                          unique_per_client=[len(items) for items in results],
                          aircraft_per_client=[len({k for k, _ in items}) for items in results],
                          shared_samples=len(set.intersection(*results)),
                          total_deliveries=sum(map(len, results)))))
    if any(len({k for k, _ in items}) != 20 for items in results):
        raise SystemExit("Expected all 20 simulator IDs on every client")


if __name__ == "__main__":
    asyncio.run(measure())
