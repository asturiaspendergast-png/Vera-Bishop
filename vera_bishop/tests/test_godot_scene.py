"""The Godot scene, checked without a Godot binary.

Behaviour is proven by tools/godot_live_check.py, which needs the engine. This
file proves the wiring instead: every NodePath the bridge resolves exists,
every condition it sets is declared, every animation it selects is present, and
the receiver accepts every op the Python side can emit.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "limbs" / "godot_project"
SCENE = PROJECT / "main.tscn"
BRIDGE = PROJECT / "vera_bridge.gd"
PROJECT_FILE = PROJECT / "project.godot"

POSES = {"idle", "walk", "talk", "look", "reach", "drink", "rest"}
OPS = {"move", "look", "speak", "rest", "explore", "touch", "consume"}


def blocks(text: str, kind: str) -> list[tuple[str, str]]:
    """Return (header, body) for each [kind ...] section of a .tscn file."""
    pattern = re.compile(r"^\[" + kind + r"[^\n]*\]$", re.MULTILINE)
    spans = []
    for match in pattern.finditer(text):
        start = match.end()
        following = re.search(r"^\[", text[start:], re.MULTILINE)
        end = start + following.start() if following else len(text)
        spans.append((match.group(0), text[start:end]))
    return spans


def nodes(text: str) -> dict[str, dict]:
    """Full node path -> {type, parent, body, groups}."""
    out: dict[str, dict] = {}
    for header, body in blocks(text, "node"):
        name = re.search(r'name="([^"]+)"', header).group(1)
        type_match = re.search(r'type="([^"]+)"', header)
        parent_match = re.search(r'parent="([^"]+)"', header)
        parent = parent_match.group(1) if parent_match else ""
        if not parent:
            path = ""  # the scene root
        elif parent == ".":
            path = name
        else:
            path = f"{parent}/{name}"
        groups = re.search(r'groups=\[([^\]]*)\]', header)
        out[path] = {
            "type": type_match.group(1) if type_match else "",
            "parent": parent,
            "body": body,
            "groups": re.findall(r'"([^"]+)"', groups.group(1)) if groups else [],
        }
    return out


def resolve(base: str, relative: str) -> str:
    parts = [p for p in base.split("/") if p]
    for segment in relative.split("/"):
        if segment in ("", "."):
            continue
        if segment == "..":
            if parts:
                parts.pop()
        else:
            parts.append(segment)
    return "/".join(parts)


def prop(body: str, key: str) -> str | None:
    match = re.search(rf"^{re.escape(key)} = (.+)$", body, re.MULTILINE)
    return match.group(1).strip() if match else None


class TestScene(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = SCENE.read_text()
        cls.nodes = nodes(cls.text)

    def test_project_opens_the_scene(self):
        self.assertIn('run/main_scene="res://main.tscn"', PROJECT_FILE.read_text())

    def test_avatar_is_a_character_body(self):
        avatar = self.nodes.get("Avatar")
        self.assertIsNotNone(avatar, "no Avatar node")
        self.assertEqual(avatar["type"], "CharacterBody3D")

    def test_animation_tree_belongs_to_the_avatar(self):
        tree = self.nodes.get("Avatar/AnimationTree")
        self.assertIsNotNone(tree, "AnimationTree is not a child of Avatar")
        self.assertEqual(tree["type"], "AnimationTree")
        player = self.nodes.get("Avatar/AnimationPlayer")
        self.assertIsNotNone(player, "AnimationPlayer is not a child of Avatar")
        self.assertEqual(prop(tree["body"], "anim_player"), 'NodePath("../AnimationPlayer")')
        self.assertEqual(prop(tree["body"], "active"), "true")

    def test_seven_animations_named_for_the_bridge(self):
        names = set()
        for _, body in blocks(self.text, "sub_resource"):
            if 'type="Animation"' in _:
                name = prop(body, "resource_name")
                if name:
                    names.add(name.strip('"'))
        self.assertEqual(names, POSES, f"animations: {sorted(names)}")

        animations = {
            body.split("animation = &")[1].strip().strip('"')
            for header, body in blocks(self.text, "sub_resource")
            if 'type="AnimationNodeAnimation"' in header
        }
        self.assertEqual(animations, POSES)

        library = next(body for header, body in blocks(self.text, "sub_resource")
                       if 'type="AnimationLibrary"' in header)
        for pose in POSES:
            self.assertIn(f'"{pose}": SubResource("Animation_{pose}")', library)

    def test_seven_conditions_declared(self):
        conditions = {
            match.group(1)
            for header, body in blocks(self.text, "sub_resource")
            if 'type="AnimationNodeStateMachineTransition"' in header
            for match in [re.search(r'advance_condition = "([^"]+)"', body)]
            if match
        }
        self.assertEqual(conditions, POSES, f"conditions: {sorted(conditions)}")

    def test_bridge_script_drives_exactly_those_conditions(self):
        script = BRIDGE.read_text()
        driven = set(re.findall(r'"(\w+)": "parameters/conditions/\w+"', script))
        self.assertEqual(driven, POSES)

    def test_bridge_receives_every_op_the_python_side_emits(self):
        script = BRIDGE.read_text()
        match = re.search(r"match op:\n(.*?)\nfunc ", script, re.DOTALL)
        self.assertIsNotNone(match, "no match block in vera_bridge.gd")
        labels = re.findall(r"^\t\t([^\n:]+):$", match.group(1), re.MULTILINE)
        handled = {word for label in labels for word in re.findall(r'"(\w+)"', label)}
        self.assertEqual(handled, OPS, f"handled: {sorted(handled)}")

    def test_bridge_node_resolves_its_character(self):
        bridge = self.nodes.get("VeraBridge")
        self.assertIsNotNone(bridge, "no VeraBridge node")
        self.assertIn('ExtResource("1_bridge")', bridge["body"])
        target = prop(bridge["body"], "character_path")
        self.assertEqual(target, 'NodePath("../Avatar")')
        resolved = resolve("VeraBridge", "../Avatar")
        self.assertIn(resolved, self.nodes)

    def test_probe_paths_resolve(self):
        probe = self.nodes.get("VeraProbe")
        self.assertIsNotNone(probe)
        for key in ("bridge_path", "avatar_path"):
            raw = prop(probe["body"], key)
            self.assertIsNotNone(raw, f"probe has no {key}")
            relative = raw[len('NodePath("'):-2]
            self.assertIn(resolve("VeraProbe", relative), self.nodes)

    def test_subtitle_label_is_in_the_group_the_bridge_searches(self):
        labels = [path for path, node in self.nodes.items()
                  if node["type"] == "Label" and "vera_subtitle" in node["groups"]]
        self.assertEqual(len(labels), 1, f"labels in group: {labels}")
        self.assertTrue(labels[0].startswith("HUD/"))

    def test_every_referenced_script_exists(self):
        for header, _ in blocks(self.text, "ext_resource"):
            path = re.search(r'path="res://([^"]+)"', header).group(1)
            self.assertTrue((PROJECT / path).is_file(), f"missing {path}")


if __name__ == "__main__":
    unittest.main()
