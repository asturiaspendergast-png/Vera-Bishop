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
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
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


def _uleb128(data: bytes, offset: int) -> tuple[int, int]:
    result = 0
    shift = 0
    while True:
        byte = data[offset]
        offset += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, offset
        shift += 7


def dex_types(data: bytes) -> tuple[set[str], set[str]]:
    """The type descriptors a dex file references, and the ones it defines.

    Parsed from the header rather than shelled out, because `dexdump -f` prints
    only class definitions and `apkanalyzer` is not guaranteed to be present (it
    is broken in this SDK layout). The layout is fixed, so nothing here guesses:
    string ids, type ids and class defs are three tables at known offsets.
    """
    if data[:4] != b"dex\n":
        raise ValueError("not a dex file")
    string_count, string_off = struct.unpack_from("<II", data, 0x38)
    type_count, type_off = struct.unpack_from("<II", data, 0x40)
    class_count, class_off = struct.unpack_from("<II", data, 0x60)

    def string_at(index: int) -> str:
        offset = struct.unpack_from("<I", data, string_off + index * 4)[0]
        _, body = _uleb128(data, offset)
        end = data.index(b"\x00", body)
        # MUTF-8 is byte-compatible with UTF-8 for the ASCII descriptors here.
        return data[body:end].decode("utf-8", "replace")

    # class_def_item.class_idx indexes the *type* table, not the string table;
    # reading it as a string index yields body text from the string pool.
    types = [string_at(struct.unpack_from("<I", data, type_off + index * 4)[0]) for index in range(type_count)]
    defined = {
        types[struct.unpack_from("<I", data, class_off + index * 0x20)[0]] for index in range(class_count)
    }
    return set(types), defined


def jar_members(path: Path) -> set[str]:
    try:
        with zipfile.ZipFile(path) as archive:
            return set(archive.namelist())
    except (OSError, zipfile.BadZipFile):
        return set()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="verify the vera-host Android lane")
    parser.add_argument("--build", action="store_true", help="rebuild the APK before verifying")
    parser.add_argument("--strict", action="store_true", help="treat skipped checks as failures")
    parser.add_argument("--device", action="store_true", help="install on an attached phone and speak to it")
    parser.add_argument("--adb", help="path to adb (default: the SDK's platform-tools)")
    parser.add_argument("--serial", help="adb serial, when more than one device is attached")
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

        # 4: the dex — every type it names has to exist somewhere.
        android_jar = sdk_root() / "platforms" / "android-34" / "android.jar"
        if not android_jar.exists():
            skip("apk dex", f"no android.jar at {android_jar}")
        elif not stdlib.exists():
            skip("apk dex", f"no kotlin-stdlib.jar at {stdlib}")
        else:
            failed.extend(_dex_checks(APK, android_jar, stdlib))

        # 5: the device — the only layer that proves the APK runs.
        if options.device:
            adb = Path(options.adb) if options.adb else sdk_root() / "platform-tools" / "adb"
            if not adb.exists():
                skip("device", f"no adb at {adb}")
            else:
                failed.extend(_device_checks(adb, APK, options.serial))

    if options.strict and skipped:
        failed.extend(f"skipped: {name}" for name in skipped)

    print(f"\nRESULT failed={len(failed)} skipped={len(skipped)}")
    return 0 if not failed else 1


def _dex_checks(apk: Path, android_jar: Path, stdlib: Path) -> list[str]:
    """Resolve every type the dex names against the platform jar and the stdlib.

    A missing entry here is a `NoClassDefFoundError` on the phone, at the moment
    the class is first touched — the failure that no amount of manifest
    inspection catches. Primitives are skipped; arrays are resolved by element.
    """
    try:
        with zipfile.ZipFile(apk) as archive:
            referenced, defined = dex_types(archive.read("classes.dex"))
    except (KeyError, ValueError, struct.error, zipfile.BadZipFile) as error:
        print(f"FAIL apk dex — {error.__class__.__name__}: {error}")
        return ["apk dex"]

    platform = jar_members(android_jar)
    runtime = jar_members(stdlib)

    def resolves(descriptor: str) -> bool:
        element = descriptor.lstrip("[")
        if not element.startswith("L"):
            return True
        name = element[1:-1] + ".class"
        return name in platform or name in runtime

    app_types = {item for item in referenced if item.startswith("Lvera/")}
    # Everything the dex names but does not define has to come from somewhere
    # else. d8's own desugaring synthetics are defined in the dex, so they drop
    # out here; dalvik/annotation/* are runtime system annotations android.jar
    # does not stub, so their absence there proves nothing.
    undefined = referenced - defined
    missing_app = sorted(app_types - defined)
    unresolved = sorted(
        item
        for item in undefined
        if not resolves(item) and not item.startswith("Ldalvik/annotation/")
    )

    problems: list[str] = []
    if "Lvera/host/app/MainActivity;" not in defined:
        problems.append("MainActivity is not in classes.dex")
    if missing_app:
        problems.append(f"app types referenced but not defined: {missing_app[:5]}")
    if unresolved:
        problems.append(f"unresolved against android-34/kotlin-stdlib: {unresolved[:5]}")
    if problems:
        print(f"FAIL apk dex — {'; '.join(problems)}")
        return ["apk dex"]

    print(
        f"PASS apk dex — {len(referenced)} types, {len(defined)} defined, "
        f"{len(app_types)} app, {len(undefined)} external, 0 unresolved"
    )
    return []


def _device_checks(adb: Path, apk: Path, serial: str | None) -> list[str]:
    """Install the APK on an attached phone and speak to the running app.

    Everything above proves the artefact; only this proves the *program*. It is
    the one layer that needs hardware, so it is skipped with that reason rather
    than faked: the host on the phone is reached through `adb forward`, which is
    the same loopback wire the JVM layer exercises, against app-private storage.
    """
    base = [str(adb)] + (["-s", serial] if serial else [])
    listing = run(base + ["devices"])
    attached = [
        line.split("\t")[0].strip()
        for line in listing.stdout.splitlines()[1:]
        if line.strip().endswith("device")
    ]
    if not attached:
        print("SKIP device install: no device attached (adb devices is empty)")
        return []
    device = serial or attached[0]
    adb_cmd = [str(adb), "-s", device]

    install = run(adb_cmd + ["install", "-r", "-g", str(apk)])
    if install.returncode != 0 or "Success" not in install.stdout:
        print(f"FAIL device install — {(install.stderr or install.stdout).strip()[:300]}")
        return ["device install"]
    print(f"PASS device install — {apk.name} on {device}")

    run(adb_cmd + ["shell", "am", "force-stop", "vera.host"])
    run(adb_cmd + ["logcat", "-c"])
    start = run(adb_cmd + ["shell", "am", "start", "-W", "-n", "vera.host/vera.host.app.MainActivity"])
    if "Status: ok" not in start.stdout:
        print(f"FAIL device launch — {(start.stdout or start.stderr).strip()[:300]}")
        return ["device launch"]

    port = 0
    for _ in range(40):
        log = run(adb_cmd + ["logcat", "-d", "-s", "VeraHost:I"])
        for token in log.stdout.replace("I/VeraHost:", " ").split():
            if token.startswith("listening="):
                port = int(token.split("=", 1)[1])
        if port:
            break
        time.sleep(0.25)
    if not port:
        print("FAIL device launch — the app never logged a listening port")
        return ["device launch"]

    run(adb_cmd + ["forward", f"tcp:{port}", f"tcp:{port}"])
    from vera_bishop.limbs.android_host import Client, HostError

    problems: list[str] = []
    try:
        client = Client(port=port, timeout=3.0)
        if client.ping() != "pong":
            problems.append("ping")
        caps = client.caps()
        if not caps.get("platform", "").startswith("android"):
            problems.append(f"platform={caps.get('platform')}")
        if caps.get("protocol") != "vera-host/1":
            problems.append(f"protocol={caps.get('protocol')}")
        names = [entry.name for entry in client.list("")]
        if "README.md" not in names:
            problems.append(f"list={names}")
        elif b"Vera host storage" not in client.read("README.md"):
            problems.append("seed README did not read back")
        try:
            client.read("../etc/passwd")
            problems.append("traversal accepted")
        except HostError as error:
            if error.code != "E_BADPATH":
                problems.append(f"traversal gave {error.code}")
    except HostError as error:
        problems.append(f"transport: {error}")

    screenshot = BUILD / "device.png"
    capture = subprocess.run([*adb_cmd, "exec-out", "screencap", "-p"], capture_output=True)
    if capture.returncode == 0 and capture.stdout.startswith(b"\x89PNG"):
        screenshot.write_bytes(capture.stdout)

    crashes = [line for line in run(adb_cmd + ["logcat", "-d"]).stdout.splitlines() if "FATAL EXCEPTION" in line]
    if crashes:
        problems.append(f"crash in logcat: {crashes[0][:120]}")

    if problems:
        print(f"FAIL device wire — {'; '.join(problems)}")
        return ["device wire"]
    print(
        f"PASS device wire — {device} port {port}: ping, caps, list, read, traversal refused; "
        f"screen saved to {screenshot.relative_to(ROOT) if screenshot.exists() else 'none'}"
    )
    return []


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
