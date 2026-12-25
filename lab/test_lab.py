import json
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from uuid import UUID

from backend.packet import normalize_telemetry
from backend import worker
from lab.run import check, workload, canonical


class TestContract(unittest.TestCase):
    def setUp(self):
        self.packet = next(workload(1, 42))
        self.channel = Mock()
        worker.message_buffer.clear()
        self.addCleanup(worker.message_buffer.clear)

    def deliver(self, data):
        worker.process_message(self.channel, SimpleNamespace(delivery_tag=7),
                               None, json.dumps(data))

    def test_equal_counts_can_hide_loss(self):
        self.assertEqual(check(["A", "B"], ["A", "A"]),
                         {"missing": ["B"], "extra": ["A"]})

    def test_corruption(self):
        self.assertTrue(check([canonical({"a": 1})], [canonical({"a": 2})])["missing"])

    def test_ambiguous_manifest(self):
        with self.assertRaises(ValueError):
            check(["a", "a"], [])

    def test_repeatable(self):
        self.assertEqual(list(workload(4, 2)), list(workload(4, 2)))

    def test_client_key(self):
        self.assertEqual(normalize_telemetry(self.packet)["event_id"], self.packet["event_id"])
        del self.packet["timestamp"]
        with self.assertRaises(ValueError):
            normalize_telemetry(self.packet)

    def test_server_keys(self):
        del self.packet["event_id"]
        self.assertNotEqual(UUID(normalize_telemetry(self.packet)["event_id"]),
                            UUID(normalize_telemetry(self.packet)["event_id"]))

    def test_bad_uuid(self):
        self.deliver(dict(self.packet, event_id="x"))
        self.channel.basic_reject.assert_called_once_with(delivery_tag=7, requeue=False)
        self.assertFalse(worker.message_buffer)

    def test_legacy(self):
        del self.packet["event_id"]
        self.deliver(self.packet)
        self.assertIsNone(worker.message_buffer[0]["record"][-1])

    @patch.object(worker, "get_db_connection", return_value=None)
    def test_outage(self, _):
        self.deliver(self.packet)
        with self.assertRaises(RuntimeError):
            worker.flush_buffer_to_db(self.channel)
        self.channel.basic_reject.assert_not_called()
        self.channel.basic_ack.assert_not_called()

    @patch.object(worker, "execute_values")
    @patch.object(worker, "get_db_connection")
    def test_ack_failure_cannot_reject_committed_tags(self, connect, _):
        self.deliver(self.packet)
        self.channel.basic_ack.side_effect = OSError()
        with self.assertRaises(OSError):
            worker.flush_buffer_to_db(self.channel)
        connect.return_value.commit.assert_called_once()
        self.channel.basic_reject.assert_not_called()

    @patch.object(worker, "execute_values")
    @patch.object(worker, "get_db_connection")
    def test_commit_failure(self, connect, _):
        self.deliver(self.packet)
        connect.return_value.commit.side_effect = OSError()
        with self.assertRaises(OSError):
            worker.flush_buffer_to_db(self.channel)
        self.channel.basic_ack.assert_not_called()
        connect.return_value.close.assert_called_once()
