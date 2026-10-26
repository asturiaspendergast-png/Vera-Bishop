"""Leaf — watch her think in a terminal.

    python -m vera_bishop.leaves.terminal_demo --ticks 20 --delay 0.2
"""
from __future__ import annotations

import argparse
import sys
import tempfile
import time

from ..branches.memory.codex_bridge import CodexBridge
from ..limbs.terminal import render_tick
from ..sandbox.world import default_world
from ..trunk.loop import VeraLoop


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render Vera's ticks in a terminal.")
    parser.add_argument("--ticks", type=int, default=20)
    parser.add_argument("--delay", type=float, default=0.0)
    parser.add_argument("--home", default=None)
    args = parser.parse_args(argv)

    vera = VeraLoop(default_world(), CodexBridge(args.home or tempfile.mkdtemp(prefix="vera-tui-")))
    for _ in range(max(1, args.ticks)):
        report = vera.tick()
        print(render_tick(report))
        if args.delay:
            time.sleep(args.delay)
    print(vera.identity.self_description())
    return 0


if __name__ == "__main__":
    sys.exit(main())
