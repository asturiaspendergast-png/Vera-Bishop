"""Limbs — the Godot bridge.

The ArcaneWardrobeRPG project is a Godot game with a rigged pastel sorceress,
a player controller and a touch HUD. It is a good *body*. It should not be the
place where Vera's policy lives.

This bridge is the seam. Vera's accepted intents are already turned into
frames by ``AvatarController.protocol_message``; this class puts those frames
on a local TCP socket as newline-delimited JSON. ``vera_bridge.gd`` running
inside Godot reads them and drives the character.

Protocol v2, one JSON object per line. The frame carries the body already
solved — one rotation per bone and the seven face bones — because Vera owns the
motor program and the anatomy that clips it; the renderer owns none of it:

    {"v":2,"op":"move","tx":3.1,"ty":2.0,"speed":1.35,"x":1.2,"y":1.4,
     "facing":32.1,"pose":"walk","bones":{"Neck":[..],...},
     "face":{"Jaw":{"r":[..],"t":[..],"s":[..]},...},"pain":0.0}
    {"v":2,"op":"speak","text":"...","pose":"talk",...}
    {"v":2,"op":"rest","pose":"rest",...}

Godot replies on the same socket with one line per command:

    {"ok":true,"x":3.05,"y":1.98,"arrived":true}

Nothing here needs a network: it binds to 127.0.0.1. Law L7 is about not
calling out, not about refusing a loopback socket for a renderer.
"""
from __future__ import annotations

import json
import socket
import threading
import time
from typing import Any, Callable

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765


class GodotBridge:
    """A one-client-at-a-time local server for the Godot avatar."""

    name = "godot_bridge"

    def __init__(self, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
        self.host = host
        self.port = port
        self._server: socket.socket | None = None
        self._client: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.sent: list[dict] = []
        self.received: list[dict] = []
        self.on_reply: Callable[[dict], None] | None = None

    # ------------------------------------------------------------- lifecycle
    def start(self) -> "GodotBridge":
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind((self.host, self.port))
        # port 0 means "any free port"; record what we actually got.
        self.port = self._server.getsockname()[1]
        self._server.listen(1)
        self._server.settimeout(0.5)
        self._stop.clear()
        self._thread = threading.Thread(target=self._accept_loop, daemon=True, name="vera-godot-bridge")
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        for sock in (self._client, self._server):
            if sock:
                try:
                    sock.close()
                except OSError:
                    pass
        if self._thread:
            self._thread.join(timeout=1.0)
        self._server = None
        self._client = None

    @property
    def connected(self) -> bool:
        return self._client is not None

    def _accept_loop(self) -> None:
        while not self._stop.is_set():
            if self._server is None:
                return
            try:
                client, _ = self._server.accept()
            except (socket.timeout, OSError):
                continue
            self._client = client
            client.settimeout(0.2)
            try:
                self._read_loop(client)
            finally:
                try:
                    client.close()
                except OSError:
                    pass
                self._client = None

    def _read_loop(self, client: socket.socket) -> None:
        buffer = b""
        while not self._stop.is_set():
            try:
                chunk = client.recv(4096)
            except (socket.timeout, OSError):
                continue
            if not chunk:
                return
            buffer += chunk
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                line = line.strip()
                if not line:
                    continue
                try:
                    reply = json.loads(line.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue
                self.received.append(reply)
                if len(self.received) > 200:
                    self.received = self.received[-200:]
                if self.on_reply:
                    try:
                        self.on_reply(reply)
                    except Exception:
                        pass

    # ----------------------------------------------------------------- send
    def send(self, frame: dict[str, Any]) -> bool:
        message = (json.dumps(frame, ensure_ascii=False) + "\n").encode("utf-8")
        self.sent.append(frame)
        if len(self.sent) > 500:
            self.sent = self.sent[-500:]
        client = self._client
        if client is None:
            return False
        try:
            client.sendall(message)
            return True
        except OSError:
            self._client = None
            return False

    def wait_for_client(self, timeout: float = 5.0) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.connected:
                return True
            time.sleep(0.05)
        return False


class LoopbackAvatar:
    """Actuator used when Godot is not running: applies the frame to the body.

    It exists so the loop is never blocked by a renderer being closed, and so
    headless tests exercise the same protocol frames the game receives.
    """

    name = "loopback_avatar"

    def __init__(self, controller) -> None:
        self.controller = controller
        self.frames: list[dict] = []

    def execute(self, intent, body):
        result = self.controller.execute(intent, body)
        frame = self.controller.protocol_message(intent, body)
        self.frames.append(frame)
        if len(self.frames) > 200:
            self.frames = self.frames[-200:]
        return result
