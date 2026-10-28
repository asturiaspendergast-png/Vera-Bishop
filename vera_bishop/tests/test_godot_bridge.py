"""The avatar link, tested with a real socket standing in for Godot."""
from __future__ import annotations

import json
import shutil
import socket
import tempfile
import time
import unittest

from vera_bishop import build
from vera_bishop.limbs.godot_bridge import GodotBridge


class TestBridge(unittest.TestCase):
    def setUp(self):
        self.bridge = GodotBridge(port=0)
        self.bridge.start()
        self.client = socket.create_connection(("127.0.0.1", self.bridge.port), timeout=2.0)
        self.client.settimeout(2.0)
        self.assertTrue(self.bridge.wait_for_client(2.0), "bridge never saw the client")

    def tearDown(self):
        try:
            self.client.close()
        except OSError:
            pass
        self.bridge.stop()

    def test_frame_crosses_the_wire(self):
        ok = self.bridge.send({"v": 1, "op": "move", "tx": 3.0, "ty": 2.0, "speed": 1.35})
        self.assertTrue(ok)
        line = self.client.recv(4096).decode("utf-8").strip()
        frame = json.loads(line)
        self.assertEqual(frame["op"], "move")
        self.assertEqual(frame["tx"], 3.0)

    def test_godot_reply_is_read(self):
        self.client.sendall((json.dumps({"ok": True, "x": 3.0, "y": 2.0, "arrived": True}) + "\n").encode())
        for _ in range(50):
            if self.bridge.received:
                break
            time.sleep(0.02)
        self.assertTrue(self.bridge.received)
        self.assertTrue(self.bridge.received[0]["arrived"])

    def test_send_without_client_is_false_not_an_error(self):
        self.client.close()
        time.sleep(0.1)
        self.assertFalse(self.bridge.send({"v": 1, "op": "rest"}))


class TestLoopToGodot(unittest.TestCase):
    """The whole chain: percept -> intent -> frame on a socket."""

    def test_loop_frames_reach_the_peer(self):
        home = tempfile.mkdtemp(prefix="vera-godot-")
        bridge = GodotBridge(port=0)
        bridge.start()
        try:
            client = socket.create_connection(("127.0.0.1", bridge.port), timeout=2.0)
            self.assertTrue(bridge.wait_for_client(2.0))
            vera = build(home)
            original = vera.avatar._send

            def send_and_forward(message, _original=original):
                _original(message)
                bridge.send(message)

            vera.avatar._send = send_and_forward  # type: ignore[method-assign]

            for _ in range(6):
                vera.tick()
            client.settimeout(1.0)
            payload = b""
            try:
                while True:
                    chunk = client.recv(8192)
                    if not chunk:
                        break
                    payload += chunk
            except socket.timeout:
                pass
            frames = [json.loads(line) for line in payload.decode().splitlines() if line.strip()]
            self.assertTrue(frames, "no frames were delivered to the peer")
            self.assertTrue(all(frame["v"] == 2 for frame in frames))
            self.assertTrue({"move", "look", "speak", "rest", "consume", "touch"} & {f["op"] for f in frames})
            for frame in frames:
                self.assertIn("pose", frame)
                self.assertIn("facing", frame)
                # v2 carries the solved body: every bone and the seven face bones.
                self.assertEqual(len(frame["bones"]), 39)
                self.assertEqual(len(frame["face"]), 7)
            client.close()
        finally:
            bridge.stop()
            shutil.rmtree(home, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
