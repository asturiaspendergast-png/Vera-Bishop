"""Verify the Android host lane where it can actually be verified.

Three layers, each skipped with a reason instead of failed when its toolchain is
absent — CI has no JDK, and a green tick that only means "we did not look" is the
failure this repository keeps writing volumes about:

1. the path contract, driven from ``android_host/protocol/cases.tsv``;
2. the wire, against a real host process started from the same sources the APK
   compiles, spoken to by ``vera_bishop.limbs.android_host.Client``;
3. the APK, when one has been built: signature, package id, SDK levels, and the
   absence of storage permissions the mount decision has not granted.
"""
from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LANE = ROOT / "android_host"
BUILD = ROOT / "build" / "android"
CLASSES = BUILD / "host-classes"
APK = BUILD / "vera-host.apk"


def sdk_root() -> Path:
    configured = os.environ.get("ANDROID_SDK_ROOT") or os.environ.get("ANDROID_HOME")
    return Path(configured) if configured else Path.home() / "android-sdk"


def build_tools() -> Path:
    return sdk_root() / "build-tools" / "34.0.0"


def kotlinc() -> Path:
    configured = os.environ.get("KOTLINC")
    if configured:
        return Path(configured)
    found = shutil.which("kotlinc")
    return Path(found) if found else Path.home() / "tools" / "kotlinc" / "bin" / "kotlinc"


def java_home() -> Path | None:
    configured = os.environ.get("JAVA_HOME")
    if configured and (Path(configured) / "bin" / "java").exists():
        return Path(configured)
    found = shutil.which("java")
    return Path(found).resolve().parent.parent if found else None


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def run(command: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, **kwargs)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="verify the vera-host Android lane")
    parser.add_argument("--build", action="store_true", help="rebuild the APK before verifying")
    parser.add_argument("--strict", action="store_true", help="treat skipped checks as failures")
    options = parser.parse_args(argv)

    skipped: list[str] = []
    failed: list[str] = []

    def skip(name: str, reason: str) -> None:
        skipped.append(name)
        print(f"SKIP {name}: {reason}")

    java = java_home()
    compiler = kotlinc()
    stdlib = compiler.parent.parent / "lib" / "kotlin-stdlib.jar"
    toolchain_ready = bool(java and compiler.exists() and stdlib.exists())
    toolchain_why = (
        "JAVA_HOME/java not found" if not java
        else f"kotlinc not found at {compiler}" if not compiler.exists()
        else f"kotlin-stdlib.jar not found at {stdlib}"
    )

    if options.build:
        if not toolchain_ready:
            skip("apk build", toolchain_why)
        else:
            # d8/apksigner are wrappers that call bare `java`; put it on PATH.
            env = dict(os.environ, JAVA_HOME=str(java), PATH=f"{java / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}")
            result = run(["bash", str(LANE / "build.sh")], env=env)
            if result.returncode != 0:
                failed.append("apk build")
                print(f"FAIL apk build (exit {result.returncode})")
                print((result.stderr or result.stdout)[-2000:])
            else:
                print(result.stdout.strip())

    # 1 + 2: the contract and the wire, from the sources the APK compiles.
    if not toolchain_ready:
        skip("path contract", toolchain_why)
        skip("live wire", toolchain_why)
    else:
        CLASSES.mkdir(parents=True, exist_ok=True)
        compiled = run([
            str(compiler), "-classpath", str(stdlib), "-jvm-target", "1.8",
            "-Xmetadata-version=1.9.0", "-d", str(CLASSES),
            str(LANE / "src" / "main" / "kotlin"),
            str(LANE / "src" / "test" / "kotlin"),
            str(LANE / "src" / "tool" / "kotlin"),
        ])
        if compiled.returncode != 0:
            failed.append("kotlinc")
            print("FAIL kotlinc")
            print((compiled.stderr or compiled.stdout)[-2000:])
        else:
            contract = run([
                str(java / "bin" / "java"), "-cp", f"{CLASSES}{os.pathsep}{stdlib}",
                "vera.host.HostTestKt", str(LANE),
            ])
            tail = contract.stdout.strip().splitlines()[-1:] or [""]
            if contract.returncode != 0:
                failed.append("path contract")
                print("FAIL path contract")
                print("\n".join(contract.stdout.strip().splitlines()[-25:]))
                print(contract.stderr[-1000:])
            else:
                print(f"PASS path contract — {tail[0]}")
                failed.extend(_wire_checks(java, stdlib, failed))

    # 3: the artefact, if there is one.
    signer = build_tools() / "apksigner"
    aapt2 = build_tools() / "aapt2"
    if not APK.exists():
        skip("apk artefact", f"no APK at {APK} (run --build on a host with the SDK)")
    elif not (signer.exists() and aapt2.exists()):
        skip("apk artefact", f"no apksigner/aapt2 in {build_tools()}")
    else:
        verify = run([str(signer), "verify", "--print-certs", str(APK)])
        if verify.returncode != 0:
            failed.append("apk signature")
            print("FAIL apk signature")
            print((verify.stderr or verify.stdout)[-1500:])
        else:
            certificate = next(
                (line.split(": ", 1)[1] for line in verify.stdout.splitlines() if "certificate DN" in line),
                "unknown",
            )
            print(f"PASS apk signature — {APK.name} {APK.stat().st_size} bytes, {certificate}")

        badging = run([str(aapt2), "dump", "badging", str(APK)])
        text = badging.stdout
        checks = {
            "package": "package: name='vera.host'" in text,
            "launchable": "launchable-activity: name='vera.host.app.MainActivity'" in text,
            "minSdk": "sdkVersion:'21'" in text,
            "targetSdk": "targetSdkVersion:'34'" in text,
            "no-storage-permission": "READ_EXTERNAL_STORAGE" not in text
            and "WRITE_EXTERNAL_STORAGE" not in text
            and "MANAGE_EXTERNAL_STORAGE" not in text,
        }
        wrong = [name for name, ok in checks.items() if not ok]
        if wrong:
            failed.append("apk manifest")
            print(f"FAIL apk manifest — {', '.join(wrong)}")
            print(text[-1500:])
        else:
            print("PASS apk manifest — vera.host, MainActivity, min 21 / target 34, no storage permission")

    if options.strict and skipped:
        failed.extend(f"skipped: {name}" for name in skipped)

    print(f"\nRESULT failed={len(failed)} skipped={len(skipped)}")
    return 0 if not failed else 1


def _wire_checks(java: Path, stdlib: Path, failed: list[str]) -> list[str]:
    """Start a real host process and speak to it with the Python client."""
    from vera_bishop.limbs.android_host import Client, HostError

    port = free_port()
    with tempfile.TemporaryDirectory(prefix="vera-host-") as workspace:
        root = Path(workspace)
        (root / "lessons").mkdir()
        (root / "lessons" / "LANG-L0-01-01.md").write_text("---\nid: LANG-L0-01-01\n", encoding="utf-8")
        process = subprocess.Popen(
            [str(java / "bin" / "java"), "-cp", f"{CLASSES}{os.pathsep}{stdlib}",
             "vera.host.JvmHostKt", str(port), str(root)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            client = Client(port=port, timeout=2.0)
            ready = False
            for _ in range(50):
                try:
                    if client.ping() == "pong":
                        ready = True
                        break
                except HostError:
                    time.sleep(0.1)
            if not ready:
                print("FAIL live wire — host did not answer PING")
                return ["live wire"]

            problems: list[str] = []
            caps = client.caps()
            if caps.get("write") != "false" or caps.get("protocol") != "vera-host/1":
                problems.append(f"caps={caps}")
            names = [entry.name for entry in client.list("lessons")]
            if names != ["LANG-L0-01-01.md"]:
                problems.append(f"list={names}")
            body = client.read("lessons/LANG-L0-01-01.md")
            if body != b"---\nid: LANG-L0-01-01\n":
                problems.append(f"read={body!r}")
            if client.stat("lessons/LANG-L0-01-01.md").get("type") != "file":
                problems.append("stat type")
            for path, expected in (("../etc/passwd", "E_BADPATH"), ("/etc/passwd", "E_BADPATH"), ("lessons/nope.md", "E_NOENT")):
                try:
                    client.read(path)
                    problems.append(f"{path} accepted")
                except HostError as error:
                    if error.code != expected:
                        problems.append(f"{path} gave {error.code}, wanted {expected}")
            if problems:
                print(f"FAIL live wire — {'; '.join(problems)}")
                return ["live wire"]
            print("PASS live wire — ping, caps, list, stat, read, traversal and missing-file refusals")
            return []
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()


if __name__ == "__main__":
    sys.exit(main())
