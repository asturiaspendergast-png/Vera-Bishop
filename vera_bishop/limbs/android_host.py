"""Limbs — the client half of vera-host/1.

The phone serves a read-only view of one storage root on loopback; this is what
speaks to it. The wire format is one request line and one response line, so the
client is small on purpose: no dependency, no async machinery, no retry policy
that hides a failure.
"""
from __future__ import annotations

import socket
from dataclasses import dataclass

DEFAULT_PORT = 8787
MAX_READ = 65536


class HostError(Exception):
    """An ``ERR <CODE> <detail>`` reply, or a transport failure."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class Entry:
    name: str
    kind: str
    size: int


def unescape(value: str) -> str:
    """Undo the ``%XX`` escaping the host applies to names and paths."""
    out: list[str] = []
    index = 0
    while index < len(value):
        character = value[index]
        if character == "%" and index + 2 < len(value) + 1:
            pair = value[index + 1 : index + 3]
            if len(pair) == 2:
                try:
                    out.append(chr(int(pair, 16)))
                    index += 3
                    continue
                except ValueError:
                    pass
        out.append(character)
        index += 1
    return "".join(out)


def parse_pairs(payload: str) -> dict[str, str]:
    """Parse ``key=value;key=value``; values keep any ``=`` they contain."""
    pairs: dict[str, str] = {}
    for chunk in payload.split(";"):
        if not chunk:
            continue
        key, _, value = chunk.partition("=")
        pairs[key] = value
    return pairs


class Client:
    """One connection per request. A caller wanting a session can hold `sock`."""

    def __init__(self, host: str = "127.0.0.1", port: int = DEFAULT_PORT, timeout: float = 5.0) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout

    # ---------------------------------------------------------------- transport
    def request(self, line: str) -> str:
        if "\n" in line or "\r" in line:
            raise HostError("E_CLIENT", "a request is one line")
        try:
            with socket.create_connection((self.host, self.port), timeout=self.timeout) as connection:
                connection.sendall(line.encode("utf-8") + b"\n")
                buffer = b""
                while not buffer.endswith(b"\n"):
                    chunk = connection.recv(4096)
                    if not chunk:
                        break
                    buffer += chunk
        except OSError as exc:
            raise HostError("E_TRANSPORT", f"{exc.__class__.__name__}: {exc}") from exc
        reply = buffer.decode("utf-8", "replace").rstrip("\n")
        if not reply:
            raise HostError("E_TRANSPORT", "host closed the connection without a reply")
        if reply.startswith("ERR "):
            _, code, detail = (reply.split(" ", 2) + [""])[:3]
            raise HostError(code, detail)
        if not reply.startswith("OK"):
            raise HostError("E_PROTOCOL", f"unrecognised reply: {reply[:80]}")
        payload = reply[3:] if reply.startswith("OK ") else reply[2:]
        return payload

    # ---------------------------------------------------------------- the verbs
    def ping(self) -> str:
        return self.request("PING")

    def caps(self) -> dict[str, str]:
        return parse_pairs(self.request("CAPS"))

    def list(self, path: str = "") -> list[Entry]:
        payload = self.request(f"LIST {path}".strip())
        count_text, _, records = payload.partition("|")
        pairs = parse_pairs(count_text)
        count = int(pairs.get("count", "0"))
        entries: list[Entry] = []
        if records:
            for record in records.split("|"):
                name, kind, size = record.split(":", 2)
                entries.append(Entry(unescape(name), kind, int(size)))
        if len(entries) != count:
            raise HostError("E_PROTOCOL", f"count={count} but {len(entries)} records")
        return entries

    def stat(self, path: str) -> dict[str, str]:
        return parse_pairs(self.request(f"STAT {path}"))

    def read(self, path: str) -> bytes:
        pairs = parse_pairs(self.request(f"READ {path}"))
        hex_text = pairs.get("hex", "")
        data = bytes.fromhex(hex_text)
        if "size" in pairs and int(pairs["size"]) != len(data):
            raise HostError("E_PROTOCOL", f"size={pairs['size']} but {len(data)} bytes")
        return data
