"""Drive the real Godot scene from Vera's loop and assert what changed.

    python -m vera_bishop.tools.godot_live_check

This is not part of the unit suite: it needs a Godot binary and a display-less
GL context. It starts the loopback bridge, launches the project headless,
runs Vera for a few hundred ticks, then proves five things from observed state:

* a CharacterBody3D that actually moved,
* bones that actually changed angle — read back out of the Skeleton3D, so a
  frame that arrived and did nothing cannot pass,
* a subtitle label that actually received text,
* arrival reports that actually came back to Python,
* a `self_image` palette that reached the scene light, with a primary colour
  drawn from the Python palette table and a tint different from the base light.

It is the only check that runs the avatar rather than reading it.

Exit code 0 means every assertion held. Exit code 2 means no Godot binary was
found, and the message says exactly what to run once one is installed.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from ..branches.expression.self_image import MOOD_PALETTES
from ..branches.memory.codex_bridge import CodexBridge
from ..limbs.godot_bridge import GodotBridge
from ..sandbox.world import default_world
from ..trunk.loop import VeraLoop

PROJECT = Path(__file__).resolve().parents[1] / "limbs" / "godot_project"
POSES = ("idle", "walk", "talk", "look", "reach", "drink", "rest")


def find_godot(explicit: str | None) -> str | None:
    if explicit:
        return explicit if Path(explicit).is_file() else None
    env = os.environ.get("GODOT_BIN")
    if env and Path(env).is_file():
        return env
    for name in ("godot", "godot4", "godot-headless", "Godot"):
        found = shutil.which(name)
        if found:
            return found
    for home in (Path.home() / "godot-tools", Path.home() / "opt", Path("/opt")):
        if not home.is_dir():
            continue
        for candidate in sorted(home.glob("Godot_v*")):
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
    return None


def _pump(stream, sink: list[str], stop: threading.Event) -> None:
    for line in stream:
        sink.append(line.rstrip("\n"))
        if stop.is_set():
            break


def _pos(line: str) -> tuple[float, float] | None:
    match = re.search(r"PROBE pos=(-?[\d.]+),(-?[\d.]+)", line)
    if not match:
        return None
    return float(match.group(1)), float(match.group(2))


def _number(line: str, key: str) -> float | None:
    match = re.search(rf"{key}=(-?[\d.]+)", line)
    return float(match.group(1)) if match else None


def _swing(values: list[float]) -> float:
    return max(values) - min(values) if values else 0.0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prove Vera moves the Godot avatar.")
    parser.add_argument("--godot", default=None, help="path to the Godot 4 binary")
    parser.add_argument("--ticks", type=int, default=220)
    parser.add_argument("--delay", type=float, default=0.05)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args(argv)

    godot = find_godot(args.godot)
    if godot is None:
        print("no Godot binary found.", file=sys.stderr)
        print("Install Godot 4.3+, then run:", file=sys.stderr)
        print("  python -m vera_bishop.tools.godot_live_check --godot /path/to/godot",
              file=sys.stderr)
        return 2

    bridge = GodotBridge("127.0.0.1", args.port)
    try:
        bridge.start()
    except OSError as exc:
        print(f"could not bind 127.0.0.1:{args.port}: {exc}", file=sys.stderr)
        return 1

    output: list[str] = []
    stop = threading.Event()
    proc = subprocess.Popen(
        [godot, "--headless", "--path", str(PROJECT)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
    )
    assert proc.stdout is not None
    reader = threading.Thread(target=_pump, args=(proc.stdout, output, stop), daemon=True)
    reader.start()

    try:
        if not bridge.wait_for_client(args.timeout):
            print("Godot never connected to the bridge; its output follows:", file=sys.stderr)
            for line in output[-40:]:
                print("  " + line, file=sys.stderr)
            return 1

        home = tempfile.mkdtemp(prefix="vera-godot-live-")
        vera = VeraLoop(default_world(), CodexBridge(home))
        original_send = vera.avatar._send

        def send_and_record(message: dict) -> None:
            original_send(message)
            bridge.send(message)

        vera.avatar._send = send_and_record  # type: ignore[method-assign]

        for _ in range(args.ticks):
            vera.tick()
            time.sleep(args.delay)

        deadline = time.time() + 2.0
        while time.time() < deadline:
            time.sleep(0.1)
    finally:
        stop.set()
        time.sleep(0.2)
        if proc.poll() is None:
            proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        bridge.stop()

    # ------------------------------------------------------------- evidence
    poses_seen = [line.split("->")[-1].strip() for line in output if line.startswith("PROBE_POSE")]
    positions = [p for p in (_pos(line) for line in output if line.startswith("PROBE pos=")) if p]
    subtitles = [line[len("PROBE_SUBTITLE "):].strip()
                 for line in output if line.startswith("PROBE_SUBTITLE ")]
    ready = [line for line in output if line.startswith("PROBE_READY")]
    chest = [value for value in (_number(line, "chest") for line in output
                                 if line.startswith("PROBE pos=")) if value is not None]
    jaw = [value for value in (_number(line, "jaw") for line in output
                               if line.startswith("PROBE pos=")) if value is not None]
    palette_lines = [line for line in output if line.startswith("PROBE pos=") and "light=" in line]
    moods = sorted({line.split("selfmood=")[-1].split()[0] for line in palette_lines})
    primaries = sorted({line.split("primary=")[-1].split()[0].lstrip("#").lower()
                        for line in palette_lines})
    lights = sorted({line.split("light=")[-1].split()[0].lower() for line in palette_lines})
    errors = [line for line in output if "SCRIPT ERROR" in line or "Parse Error" in line]
    arrivals = [reply for reply in bridge.received if reply.get("arrived")]
    ops = sorted({frame.get("op", "") for frame in bridge.sent})
    moved = 0.0
    if positions:
        first, last = positions[0], positions[-1]
        moved = ((last[0] - first[0]) ** 2 + (last[1] - first[1]) ** 2) ** 0.5

    print("--- godot ---")
    print(f"binary      {godot}")
    print(f"project     {PROJECT}")
    print(f"ops sent    {', '.join(ops)}")
    print(f"frames      {len(bridge.sent)} sent, {len(bridge.received)} replies, "
          f"{len(arrivals)} arrivals")
    print(f"poses       {' -> '.join(poses_seen) if poses_seen else '(none)'}")
    print(f"moved       {moved:.2f} units")
    print(f"subtitle    {subtitles[-1] if subtitles else '(never set)'}")
    print(f"bones       chest swing {_swing(chest):.1f} deg, jaw swing {_swing(jaw):.1f} deg")
    print(f"palette     moods {', '.join(moods) or '(none)'}; "
          f"primary {', '.join(primaries) or '(none)'}; light {', '.join(lights) or '(none)'}")
    print(f"memory      {len(vera.lifecycle)} records, levels {vera.lifecycle.counts()}")

    failures: list[str] = []
    if errors:
        failures.append(f"GDScript error: {errors[0]}")
    if not ready:
        failures.append("probe never reported ready (scene did not run)")
    elif "bones=39" not in ready[0]:
        failures.append(f"rig did not load all 39 bones: {ready[0]}")
    elif "fallback=false" not in ready[0]:
        failures.append(f"avatar fell back to the capsule: {ready[0]}")
    if len(set(poses_seen)) < 2:
        failures.append(f"pose never changed (saw {poses_seen or 'none'})")
    if moved < 0.5:
        failures.append(f"avatar did not move (moved {moved:.2f})")
    if _swing(chest) < 0.3:
        failures.append(f"chest bones never moved (swing {_swing(chest):.2f})")
    if "speak" in ops and _swing(jaw) < 0.3:
        failures.append(f"jaw never moved while she spoke (swing {_swing(jaw):.2f})")
    if not subtitles:
        failures.append("subtitle label never received text")
    allowed = {entry["primary"].lstrip("#").lower() for entry in MOOD_PALETTES.values()}
    if not palette_lines:
        failures.append("the probe never reported a self_image palette")
    else:
        extra = set(primaries) - allowed
        if extra:
            failures.append(f"primary colour(s) not from the Python palette: {sorted(extra)}")
        if not moods:
            failures.append("self_image mood was never reported")
        # The room's base moonlight is #DBE0FF; a neutral palette still blends
        # toward #6C7A89, so every applied light must differ from the base.
        if lights and all(value == "dbe0ff" for value in lights):
            failures.append("self_image palette never reached the light")
    if not arrivals:
        failures.append("no arrival report came back to Python")
    if len(vera.lifecycle) == 0:
        failures.append("the loop ran but wrote no memory lifecycle records")

    if failures:
        print("--- result ---")
        for failure in failures:
            print("FAIL " + failure)
        print("--- godot output (tail) ---")
        for line in output[-30:]:
            print("  " + line)
        return 1

    print("--- result ---")
    print(f"PASS {ready[0] if ready else ''}")
    print(f"     pose changed through {len(set(poses_seen))} poses, "
          f"avatar moved {moved:.2f} units, subtitles {len(subtitles)}, "
          f"arrivals {len(arrivals)}, jaw moved {_swing(jaw):.1f} deg")
    return 0


if __name__ == "__main__":
    sys.exit(main())
