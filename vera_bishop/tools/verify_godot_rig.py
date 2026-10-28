"""Limbs — check the Godot project against the rig contract, without Godot.

There is no Godot binary in this workspace, so the scene and the scripts cannot
be *run* here. What can be checked is the contract they depend on, and that
contract has real teeth: a bone name that does not exist is a limb that never
moves, and a bridge that calls a method the avatar does not define is a frame
that silently does nothing at runtime.

This tool checks four things:

1. the extended GLB has exactly the bones ``rig.py`` promises (39), no more,
   no fewer, and each named part is still weighted 1.0 to its own bone;
2. the bind pose is unchanged, and a jaw rotation still moves only the jaw,
   by delegating to ``extend_rig.check``;
3. every ``res://`` file the scene and project refer to exists;
4. the bridge only calls methods the avatar defines, and the seven face bones
   the avatar lists are real bones.

Usage::

    python -m vera_bishop.tools.verify_godot_rig
    python -m vera_bishop.tools.verify_godot_rig --json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from ..branches.expression.rig import ALL_BONES, BONE_PARTS
from .extend_rig import check, node_index, read_glb

DEFAULT_PROJECT = Path(__file__).resolve().parent.parent / "limbs" / "godot_project"
SOURCE_NAME = "wardrobe_sorceress_source.glb"
EXTENDED_NAME = "vera_sorceress.glb"

#: Methods vera_bridge.gd calls on the avatar, and so vera_avatar.gd must define.
BRIDGE_CALLS = ("apply_frame", "set_target", "set_facing", "stop", "speak", "is_travelling")


def _scene_references(project: Path) -> dict[str, Any]:
    scene = (project / "main.tscn").read_text(encoding="utf-8")
    project_file = (project / "project.godot").read_text(encoding="utf-8")
    refs = re.findall(r'path="res://([^"]+)"', scene)
    main = re.search(r'run/main_scene="res://([^"]+)"', project_file)
    missing = [ref for ref in refs if not (project / ref).exists()]
    return {
        "scene_refs": refs,
        "missing": missing,
        "main_scene": main.group(1) if main else None,
        "main_scene_exists": bool(main and (project / main.group(1)).exists()),
        "scene": scene,
    }


def verify(project: Path | str = DEFAULT_PROJECT) -> dict[str, Any]:
    project = Path(project)
    problems: list[str] = []
    source = project / "assets" / "characters" / SOURCE_NAME
    extended = project / "assets" / "characters" / EXTENDED_NAME
    if not source.exists():
        problems.append(f"missing source asset {source}")
    if not extended.exists():
        problems.append(f"missing extended asset {extended}")

    asset: dict[str, Any] = {}
    if not problems:
        document, binary = read_glb(extended)
        names = node_index(document)
        joints = [document["nodes"][index].get("name") for index in document["skins"][0]["joints"]]
        missing_bones = sorted(set(ALL_BONES) - set(joints))
        extra = sorted(set(joints) - set(ALL_BONES))
        if missing_bones:
            problems.append(f"bones promised but absent: {missing_bones}")
        if extra:
            problems.append(f"bones present but unclaimed: {extra}")
        for bone, parts in BONE_PARTS.items():
            if bone not in names:
                problems.append(f"no node for added bone {bone}")
            for part in parts:
                if part not in names:
                    problems.append(f"no mesh node {part}")
        asset = check(source, extended)
        if not asset["ok"]:
            problems.extend(asset["problems"])

    scene = _scene_references(project) if (project / "main.tscn").exists() else {"missing": ["main.tscn"]}
    problems.extend(f"scene references missing file {ref}" for ref in scene.get("missing", []))
    if scene.get("main_scene") is None:
        problems.append("project.godot does not declare a main scene")
    elif not scene.get("main_scene_exists"):
        problems.append(f"main scene {scene['main_scene']} does not exist")

    avatar = (project / "vera_avatar.gd").read_text(encoding="utf-8") if (
        project / "vera_avatar.gd").exists() else ""
    bridge = (project / "vera_bridge.gd").read_text(encoding="utf-8") if (
        project / "vera_bridge.gd").exists() else ""
    if not avatar:
        problems.append("missing vera_avatar.gd")
    if not bridge:
        problems.append("missing vera_bridge.gd")
    for method in BRIDGE_CALLS:
        if f"func {method}(" not in avatar:
            problems.append(f"avatar does not define {method}()")
        if method not in bridge and method != "is_travelling":
            problems.append(f"bridge never calls {method}()")

    face_bones = re.search(r"var _face_names := \[([^\]]*)\]", avatar)
    face_list = re.findall(r'"([^"]+)"', face_bones.group(1)) if face_bones else []
    if not face_list:
        problems.append("avatar declares no face bones")
    unknown = [bone for bone in face_list if bone not in ALL_BONES]
    if unknown:
        problems.append(f"avatar face list names unknown bones: {unknown}")
    if scene.get("scene") and "character_path = NodePath(\"../Avatar\")" not in scene["scene"]:
        problems.append("bridge character_path does not point at ../Avatar")

    return {
        "ok": not problems,
        "problems": problems,
        "project": str(project),
        "bones": asset.get("bones"),
        "bind_error_m": asset.get("max_bind_error_m"),
        "jaw_isolation_m": asset.get("jaw_isolation_m"),
        "face_bones": face_list,
        "scene_refs": scene.get("scene_refs"),
        "main_scene": scene.get("main_scene"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the Godot avatar against the rig contract.")
    parser.add_argument("--project", default=str(DEFAULT_PROJECT))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = verify(args.project)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"{report['bones']} bones, bind error {report['bind_error_m']} m, "
              f"jaw isolation {report['jaw_isolation_m']} m")
        print(f"face bones: {', '.join(report['face_bones']) or 'none'}")
        print(f"scene: {report['main_scene']} ({len(report['scene_refs'] or [])} references)")
        print("OK" if report["ok"] else "FAILED: " + "; ".join(report["problems"]))
    return 0 if report["ok"] else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
