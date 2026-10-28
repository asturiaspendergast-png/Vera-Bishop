"""Leaf/limb — run Vera and drive the Godot avatar over loopback.

    python -m vera_bishop.limbs.godot_server --ticks 300 --delay 0.1

Start this first, then press Play in Godot with ``vera_bridge.gd`` attached.
If Godot is not running the loop still runs; frames are simply not delivered,
which is why ``--require-client`` exists for when you want to be sure.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
import time

from .. import build
from ..sandbox.world import default_world
from .godot_bridge import DEFAULT_HOST, DEFAULT_PORT, GodotBridge


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Drive the Godot avatar from Vera's loop.")
    parser.add_argument("--ticks", type=int, default=0, help="0 = run until interrupted")
    parser.add_argument("--delay", type=float, default=0.15)
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--home", default=None)
    parser.add_argument("--require-client", action="store_true")
    args = parser.parse_args(argv)

    bridge = GodotBridge(args.host, args.port)
    try:
        bridge.start()
    except OSError as exc:
        print(f"could not bind {args.host}:{args.port}: {exc}", file=sys.stderr)
        return 1
    print(f"listening on {args.host}:{args.port} — press Play in Godot now.")

    if args.require_client and not bridge.wait_for_client(15.0):
        print("no Godot client connected within 15s; stopping.", file=sys.stderr)
        bridge.stop()
        return 2

    # The body should be driven by the same assembled agent the probes use:
    # memory, lessons, adaptation, contradictions and association included.
    vera = build(args.home or tempfile.mkdtemp(prefix="vera-godot-"), world=default_world())
    # Route avatar frames through the socket without changing the loop.
    original_send = vera.avatar._send

    def send_and_emit(message: dict) -> None:
        original_send(message)
        bridge.send(message)

    vera.avatar._send = send_and_emit  # type: ignore[method-assign]

    tick = 0
    try:
        while True:
            tick += 1
            report = vera.tick()
            print(report.summary())
            if args.ticks and tick >= args.ticks:
                break
            if args.delay:
                time.sleep(args.delay)
    except KeyboardInterrupt:
        print("\nstopped.")
    finally:
        state = vera.state()
        print(f"final: body={state['body']} mood={state['affect']['mood']} "
              f"memory={state['memory_count']} sent={len(bridge.sent)}")
        bridge.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
