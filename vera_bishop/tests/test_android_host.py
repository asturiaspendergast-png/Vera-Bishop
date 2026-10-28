"""The Python client against a fake host that fails the way a real one would.

The Kotlin side is proven by `vera_bishop.tools.android_probe`, which needs a
JDK. These tests need nothing, so the client is covered on every machine — and
the fake refuses traversal itself, so a client that stopped checking would not
be flattered by a permissive stub.
"""
from __future__ import annotations

import socket
import threading
import unittest

from vera_bishop.limbs.android_host import Client, Entry, HostError, parse_pairs, unescape


class FakeHost(threading.Thread):
    """A host for one connection: the contract's grammar, no filesystem."""

    def __init__(self) -> None:
        super().__init__(daemon=True)
        self.socket = socket.socket()
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind(("127.0.0.1", 0))
        self.socket.listen(8)
        self.port = self.socket.getsockname()[1]
        self.files = {
            "lessons/LANG-L0-01-01.md": b"---\nid: LANG-L0-01-01\n",
            "notes/2026-10-28.md": b"entry\n",
            "odd/na|me:one.md": b"odd\n",
        }

    def run(self) -> None:
        while True:
            try:
                connection, _ = self.socket.accept()
            except OSError:
                return
            with connection:
                data = b""
                while not data.endswith(b"\n"):
                    chunk = connection.recv(4096)
                    if not chunk:
                        break
                    data += chunk
                connection.sendall(self.reply(data.decode("utf-8").rstrip("\n")).encode("utf-8") + b"\n")

    def reply(self, line: str) -> str:
        verb, _, argument = line.partition(" ")
        verb = verb.upper()
        if verb == "PING":
            return "OK pong"
        if verb == "CAPS":
            return "OK platform=test;read=true;write=false;sensors=none;root=app-private;protocol=vera-host/1"
        if verb == "LIST":
            prefix = f"{argument}/" if argument else ""
            names = sorted(
                {path[len(prefix):].split("/")[0] for path in self.files if path.startswith(prefix)}
            )
            if not names:
                return "OK count=0"
            records = "|".join(f"{name}:file:{len(self.raw(prefix + name))}" for name in names)
            return f"OK count={len(names)}|{records}"
        if verb in {"READ", "STAT"}:
            if argument.startswith("/") or ".." in argument.split("/"):
                return "ERR E_BADPATH dotdot"
            if argument not in self.files:
                return "ERR E_NOENT " + argument
            if verb == "STAT":
                return f"OK type=file;size={len(self.files[argument])}"
            return f"OK size={len(self.files[argument])};hex={self.files[argument].hex()}"
        return f"ERR E_UNSUPPORTED {verb}"

    def raw(self, path: str) -> bytes:
        return self.files.get(path, b"")

    def stop(self) -> None:
        self.socket.close()


class ClientTests(unittest.TestCase):
    def setUp(self) -> None:
        self.host = FakeHost()
        self.host.start()
        self.client = Client(port=self.host.port, timeout=2.0)

    def tearDown(self) -> None:
        self.host.stop()

    def test_ping_and_caps(self) -> None:
        self.assertEqual(self.client.ping(), "pong")
        caps = self.client.caps()
        self.assertEqual(caps["protocol"], "vera-host/1")
        self.assertEqual(caps["write"], "false")
        self.assertEqual(caps["sensors"], "none")

    def test_list_is_sorted_and_counted(self) -> None:
        names = [entry.name for entry in self.client.list("lessons")]
        self.assertEqual(names, ["LANG-L0-01-01.md"])

    def test_read_returns_exact_bytes(self) -> None:
        self.assertEqual(self.client.read("lessons/LANG-L0-01-01.md"), b"---\nid: LANG-L0-01-01\n")

    def test_stat_reports_type_and_size(self) -> None:
        self.assertEqual(self.client.stat("notes/2026-10-28.md"), {"type": "file", "size": "6"})

    def test_traversal_is_refused_by_the_host(self) -> None:
        with self.assertRaises(HostError) as caught:
            self.client.read("../etc/passwd")
        self.assertEqual(caught.exception.code, "E_BADPATH")

    def test_missing_file_is_its_own_error(self) -> None:
        with self.assertRaises(HostError) as caught:
            self.client.read("lessons/nope.md")
        self.assertEqual(caught.exception.code, "E_NOENT")

    def test_unknown_verb_is_reported_not_guessed(self) -> None:
        with self.assertRaises(HostError) as caught:
            self.client.request("DELETE everything")
        self.assertEqual(caught.exception.code, "E_UNSUPPORTED")
        self.assertEqual(caught.exception.detail, "DELETE")

    def test_multiline_request_is_rejected_locally(self) -> None:
        with self.assertRaises(HostError) as caught:
            self.client.request("READ a\nREAD b")
        self.assertEqual(caught.exception.code, "E_CLIENT")

    def test_escaped_names_survive_the_wire(self) -> None:
        self.assertEqual(unescape("na%7Cme%3Aone.md"), "na|me:one.md")


class ParsingTests(unittest.TestCase):
    def test_pairs_allow_equals_in_values(self) -> None:
        self.assertEqual(parse_pairs("a=1;b=x=y;c"), {"a": "1", "b": "x=y", "c": ""})

    def test_unescape_leaves_lone_percent(self) -> None:
        self.assertEqual(unescape("100%"), "100%")
        self.assertEqual(unescape("%zz"), "%zz")

    def test_entry_is_immutable(self) -> None:
        entry = Entry("a.md", "file", 3)
        with self.assertRaises(Exception):
            entry.name = "b.md"  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
