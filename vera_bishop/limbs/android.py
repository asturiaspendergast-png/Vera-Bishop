"""Limbs — the Android host.

The APK line of the project (ArcaneWardrobeRPG, the Lerk WebView wrapper, the
Termux install) runs on a phone. This module does not pretend to be a device
driver. It reports what the host can actually do, honestly, so the rest of the
tree can degrade instead of crashing.

If a real sensor bridge is added later it implements ``SensePort`` and this
probe gains a capability; no branch changes.
"""
from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass


@dataclass
class Capabilities:
    platform: str
    termux: bool
    python: str
    has_camera: bool
    has_microphone: bool
    can_vibrate: bool
    storage_writable: bool
    notes: list[str]

    def to_dict(self) -> dict:
        return {
            "platform": self.platform,
            "termux": self.termux,
            "python": self.python,
            "camera": self.has_camera,
            "microphone": self.has_microphone,
            "vibrate": self.can_vibrate,
            "storage": self.storage_writable,
            "notes": list(self.notes),
        }


def probe(storage_dir: str | None = None) -> Capabilities:
    notes: list[str] = []
    termux = "com.termux" in os.environ.get("PREFIX", "") or shutil.which("termux-info") is not None
    if termux:
        notes.append("Termux detected: termux-api commands can supply camera/mic/sensor data.")
    on_android = sys.platform.startswith("linux") and os.path.exists("/system/build.prop")
    if on_android:
        notes.append("Android userspace detected; hardware access needs the termux-api bridge.")
    else:
        notes.append("Not on Android: senses run against the sandbox world.")

    storage = storage_dir or os.path.expanduser("~/.vera_codex")
    try:
        os.makedirs(storage, exist_ok=True)
        probe_file = os.path.join(storage, ".write_test")
        with open(probe_file, "w", encoding="utf-8") as handle:
            handle.write("ok")
        os.remove(probe_file)
        writable = True
    except OSError as exc:
        writable = False
        notes.append(f"storage not writable: {exc}")

    return Capabilities(
        platform=sys.platform,
        termux=termux,
        python=sys.version.split()[0],
        has_camera=shutil.which("termux-camera-photo") is not None,
        has_microphone=shutil.which("termux-microphone-record") is not None,
        can_vibrate=shutil.which("termux-vibrate") is not None,
        storage_writable=writable,
        notes=notes,
    )
