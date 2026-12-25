from uuid import UUID
import os
import json
import time
import logging
import pika
import psycopg2
from psycopg2.extras import execute_values

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
logger = logging.getLogger("telemetry-worker")
logging.getLogger("pika").setLevel(logging.WARNING)

DATABASE_URL = os.getenv("DATABASE_URL")
RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")

# --- BATCH SETTINGS ---
BATCH_SIZE = 100
message_buffer = []

def get_db_connection():
    try:
        return psycopg2.connect(DATABASE_URL, connect_timeout=4)
    except psycopg2.OperationalError as e:
        logger.error(f"Database connection failed: {e}")
        return None

def setup_rabbitmq():
    connection = pika.BlockingConnection(pika.ConnectionParameters(host=RABBITMQ_HOST))
    channel = connection.channel()

    # 1. Setup the Dead Letter Exchange (The Quarantine Zone)
    channel.exchange_declare(exchange='dlx_telemetry', exchange_type='direct')
    channel.queue_declare(queue='telemetry_dead_letter')
    channel.queue_bind(exchange='dlx_telemetry', queue='telemetry_dead_letter', routing_key='quarantine')

    # 2. Setup the Main Queue to route failures to the Quarantine Zone
    args = {
        'x-dead-letter-exchange': 'dlx_telemetry',
        'x-dead-letter-routing-key': 'quarantine'
    }
    channel.queue_declare(queue='uav_telemetry', durable=True, arguments=args)

    return connection, channel

def flush_buffer_to_db(ch):
    global message_buffer
    if not message_buffer:
        return

    tags = [msg['tag'] for msg in message_buffer]
    records = [msg['record'] for msg in message_buffer]

    conn = get_db_connection()
    if not conn:
        raise RuntimeError("Database unavailable, close channel to requeue")

    try:
        with conn.cursor() as cur:
            execute_values(cur, """
                INSERT INTO drone_telemetry_records
                (drone_id, timestamp, flight_dynamics, propulsion_systems, tactical_sensors, event_id)
                VALUES %s ON CONFLICT (event_id) DO NOTHING
            """, records)
        conn.commit()
    finally:
        conn.close()

    # A lost ACK is ambiguous. Let the channel close and replay outstanding
    # deliveries. Never reject tags that may have already been acknowledged.
    for tag in tags:
        ch.basic_ack(delivery_tag=tag)
    message_buffer.clear()


def process_message(ch, method, properties, body):
    global message_buffer
    try:
        payload = json.loads(body)

        # Map incoming packet structure (location & telemetry) to DB columns
        key = payload.get("event_id")
        if key is not None:
            key = str(UUID(key))
        if not isinstance(payload.get("device_id"), str) or not payload["device_id"].strip():
            raise ValueError("missing device")
        loc = payload.get('location', {})
        tel = payload.get('telemetry', {})

        flight_dynamics = {
            "lat": loc.get("lat"),
            "lng": loc.get("lng"),
            "altitude_m": loc.get("altitude_m"),
            "speed_mps": tel.get("speed_mps")
        }
        propulsion_systems = {
            "battery_pct": tel.get("battery_pct"),
            "operational_state": tel.get("operational_state")
        }
        tactical_sensors = {
            "source_type": tel.get("source_type"),
            "active_order": tel.get("active_order"),
            "destination": tel.get("destination")
        }

        record = (
            payload.get('device_id'),
            payload.get('timestamp', time.time()),
            json.dumps(flight_dynamics),
            json.dumps(propulsion_systems),
            json.dumps(tactical_sensors), key
        )

        message_buffer.append({
            'tag': method.delivery_tag,
            'record': record
        })

    except (ValueError, TypeError, AttributeError) as exc:
        logger.warning("Invalid message: %s", exc)
        ch.basic_reject(delivery_tag=method.delivery_tag, requeue=False)
        return

    if len(message_buffer) >= BATCH_SIZE:
        flush_buffer_to_db(ch)


def schedule_flush(connection, channel):
    # Run on the consumer thread so ACKs stay on their original channel.
    def flush():
        flush_buffer_to_db(channel)
        connection.call_later(2, flush)
    connection.call_later(2, flush)


if __name__ == "__main__":
    logger.info("Starting High-Performance telemetry worker...")
    time.sleep(5)

    while True:
        connection = None
        try:
            # Delivery tags are channel-specific. RabbitMQ requeues unacked rows.
            message_buffer.clear()
            connection, channel = setup_rabbitmq()
            channel.basic_qos(prefetch_count=BATCH_SIZE)
            channel.basic_consume(queue='uav_telemetry', on_message_callback=process_message)
            logger.info("Worker actively consuming from uav_telemetry queue.")
            schedule_flush(connection, channel)
            channel.start_consuming()
        except Exception:
            logger.exception("Worker stopped. Retrying in five seconds")
        finally:
            if connection and connection.is_open:
                try:
                    connection.close()
                except Exception:
                    logger.exception("Channel cleanup failed")
            message_buffer.clear()
        time.sleep(5)
