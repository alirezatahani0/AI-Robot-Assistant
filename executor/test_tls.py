#!/usr/bin/env python3
"""The Mac executor refuses an unencrypted WebSocket address."""

import unittest

from ws_client import WebSocketClient


class ExecutorTlsTests(unittest.TestCase):
    def test_rejects_plain_websocket_address(self):
        client = WebSocketClient("ws://127.0.0.1:8788/executor")
        with self.assertRaises(ValueError):
            client.connect()


if __name__ == "__main__":
    unittest.main()
