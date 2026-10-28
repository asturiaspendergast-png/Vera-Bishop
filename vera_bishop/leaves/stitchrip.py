"""Leaf — boot StitchRIP with Vera behind it.

    python -m vera_bishop.leaves.stitchrip                     # interactive
    python -m vera_bishop.leaves.stitchrip -c "vera status"     # one line
    printf 'vera tick 3\\nvera mood\\n' | python -m vera_bishop.leaves.stitchrip

StitchRIP is the shell; this leaf only attaches her to it. Without StitchReaperOS
installed the core tree still runs headless, so the failure here is a message,
not a traceback.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..limbs import qaz as qaz_limb
from ..limbs import stitchrip


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="vera-stitchrip",
        description="Start the StitchRIP shell with Vera Bishop attached.",
    )
    parser.add_argument("--command", "-c", action="append", default=[],
                        help="run one line and exit (repeatable)")
    parser.add_argument("--home", default=None, help="her codex directory (default: $VERA_HOME or ~/.vera_codex)")
    parser.add_argument("--vfs-root", default=None, metavar="DIR",
                        help="mount a host directory at the shell's virtual root")
    parser.add_argument("--ticks", type=int, default=0, help="run this many ticks before the prompt")
    parser.add_argument("--no-banner", action="store_true", help="skip the StitchRIP banner")
    args = parser.parse_args(argv)

    try:
        from stitchreaperos.terminal.shell import Shell
    except Exception as exc:  # pragma: no cover - only when the host is absent
        print(f"vera-stitchrip: StitchReaperOS is not importable ({exc}).", file=sys.stderr)
        print("The headless tree still runs: python -m vera_bishop.leaves.headless", file=sys.stderr)
        return 2

    # Her codex is her internal storage, so the shell's own config, history and
    # audit log live inside it too rather than scattered through $HOME. One home.
    codex_home = Path(args.home).expanduser() if args.home else stitchrip.DEFAULT_HOME
    shell = Shell(
        banner=not args.no_banner,
        interactive=(sys.stdin.isatty() and sys.stdout.isatty()),
        vfs_root=args.vfs_root,
        home=codex_home / "shell",
    )
    session = stitchrip.install(shell, codex_home)
    if session is None:
        return 2
    # QAZ shares the prompt but not the memory. Her checkout is a separate
    # repository, so an absent one skips the builtin with a note rather than
    # stopping the shell Vera is already attached to.
    try:
        qaz_session = qaz_limb.install(shell, codex_home)
    except RuntimeError as exc:
        qaz_session = None
        shell.write(f"qaz: not attached ({exc})")
    if args.ticks:
        shell.write(session.tick(args.ticks))
    if qaz_session is not None:
        shell.write(f"qaz: attached — the persona reads {qaz_limb.ACADEMY_SCOPE} and writes {qaz_limb.QAZ_SCOPE}")

    if args.command:
        return shell.run(args.command)
    if not sys.stdin.isatty():
        return shell.run(sys.stdin.read().splitlines())
    return shell.run()


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
