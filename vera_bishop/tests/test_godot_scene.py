"""The Godot scene, checked without a Godot binary.

Behaviour needs the engine. This file proves the wiring instead: every
``res://`` reference resolves, the avatar script owns a body and a rig, the
bridge forwards the frame it is given rather than interpreting it, every op the
Python side can emit is handled, and the seven face bones the avatar applies are
bones the model actually has.

The animation state machine is deliberately gone. A pose is now solved by Vera
before it is sent, checked against her anatomy, and applied one bone at a time;
a clip would be somebody else's motion layered on top of hers.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

from vera_bishop.tools.extend_rig import node_index, read_glb
from vera_bishop.branches.expression.rig import ALL_BONES

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "limbs" / "godot_project"
SCENE = PROJECT / "main.tscn"
BRIDGE = PROJECT / "vera_bridge.gd"
AVATAR = PROJECT / "vera_avatar.gd"
PROJECT_FILE = PROJECT / "project.godot"
MODEL = PROJECT / "assets" / "characters" / "vera_sorceress.glb"
VERA_WINDOW = PROJECT / "os" / "scenes" / "vera_window.tscn"

#: Every op that can reach the bridge. The first seven are her actions; ``hurt``
#: is the world telling the renderer that something happened to her body.
OPS = {"move", "look", "speak", "rest", "explore", "touch", "consume", "hurt"}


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
            path = ""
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
        cls.avatar_script = AVATAR.read_text()
        cls.bridge_script = BRIDGE.read_text()

    def test_project_opens_the_scene(self):
        text = PROJECT_FILE.read_text()
        self.assertIn('run/main_scene="res://os/scenes/session.tscn"', text)
        self.assertTrue((PROJECT / "main.tscn").is_file())

    def test_avatar_is_a_character_body(self):
        avatar = self.nodes.get("Avatar")
        self.assertIsNotNone(avatar, "no Avatar node")
        self.assertEqual(avatar["type"], "CharacterBody3D")
        self.assertIn('ExtResource("2_avatar")', avatar["body"])

    def test_the_avatar_loads_the_extended_rig(self):
        match = re.search(r'const MODEL_PATH := "res://([^"]+)"', self.avatar_script)
        self.assertIsNotNone(match, "avatar does not declare a model path")
        self.assertTrue((PROJECT / match.group(1)).is_file(), f"missing {match.group(1)}")
        self.assertEqual((PROJECT / match.group(1)), MODEL)
        # The GLB is Z-up; without this correction the rig lies on the floor.
        self.assertIn("model.rotation_degrees = Vector3(-90, 0, 0)", self.avatar_script)

    def test_no_animation_clips_remain(self):
        self.assertNotIn("AnimationTree", self.text)
        self.assertNotIn("AnimationPlayer", self.text)
        for header, _ in blocks(self.text, "sub_resource"):
            self.assertNotIn('type="Animation"', header)
        self.assertNotIn("AnimationTree", self.avatar_script)

    def test_the_avatar_applies_bones_and_face(self):
        for fragment in ("set_bone_pose_rotation", "set_bone_pose_scale",
                         "set_bone_pose_position", "func apply_frame", "func _apply_face"):
            self.assertIn(fragment, self.avatar_script)

    def test_the_bridge_forwards_the_solved_frame(self):
        self.assertIn("_avatar.apply_frame(frame)", self.bridge_script)
        self.assertNotIn("_apply_pose", self.bridge_script)

    def test_face_bones_are_real_bones(self):
        document, _ = read_glb(MODEL)
        names = node_index(document)
        joints = [document["nodes"][i].get("name") for i in document["skins"][0]["joints"]]
        self.assertEqual(sorted(joints), sorted(ALL_BONES))
        declared = re.search(r"var _face_names := \[([^\]]*)\]", self.avatar_script)
        self.assertIsNotNone(declared)
        face = re.findall(r'"([^"]+)"', declared.group(1))
        self.assertEqual(len(face), 7)
        for bone in face:
            self.assertIn(bone, names, f"face bone {bone} is not in the model")

    def test_bridge_receives_every_op_the_python_side_emits(self):
        match = re.search(r"match op:\n(.*?)\nfunc ", self.bridge_script, re.DOTALL)
        self.assertIsNotNone(match, "no match block in vera_bridge.gd")
        labels = re.findall(r"^\t\t([^\n:]+):$", match.group(1), re.MULTILINE)
        handled = {word for label in labels for word in re.findall(r'"(\w+)"', label)}
        self.assertEqual(handled, OPS, f"handled: {sorted(handled)}")

    def test_bridge_node_resolves_its_character(self):
        bridge = self.nodes.get("VeraBridge")
        self.assertIsNotNone(bridge, "no VeraBridge node")
        self.assertIn('ExtResource("3_bridge")', bridge["body"])
        target = prop(bridge["body"], "character_path")
        self.assertEqual(target, 'NodePath("../Avatar")')
        self.assertIn(resolve("VeraBridge", "../Avatar"), self.nodes)

    def test_the_body_is_solid_without_the_model(self):
        self.assertIn("func _ensure_collider", self.avatar_script)
        self.assertIn("using_fallback", self.avatar_script)

    def test_probe_paths_resolve(self):
        probe = self.nodes.get("VeraProbe")
        self.assertIsNotNone(probe)
        for key in ("bridge_path", "avatar_path"):
            raw = prop(probe["body"], key)
            self.assertIsNotNone(raw, f"probe has no {key}")
            relative = raw[len('NodePath("'):-2]
            self.assertIn(resolve("VeraProbe", relative), self.nodes)

    def test_subtitle_label_is_in_the_group_the_avatar_searches(self):
        labels = [path for path, node in self.nodes.items()
                  if node["type"] == "Label" and "vera_subtitle" in node["groups"]]
        self.assertEqual(len(labels), 1, f"labels in group: {labels}")
        self.assertTrue(labels[0].startswith("HUD/"))

    def test_every_referenced_script_exists(self):
        for header, _ in blocks(self.text, "ext_resource"):
            path = re.search(r'path="res://([^"]+)"', header).group(1)
            self.assertTrue((PROJECT / path).is_file(), f"missing {path}")

    def test_the_opt_in_vera_panel_is_a_real_window(self):
        self.assertTrue(VERA_WINDOW.is_file(), "no Vera panel window scene")
        scene = VERA_WINDOW.read_text(encoding="utf-8")
        self.assertIn('path="res://os/scripts/vera_window.gd"', scene)
        self.assertIn('path="res://os/scripts/window_frame.gd"', scene)
        self.assertNotIn("main.tscn", scene, "the panel must not duplicate the body")
        desktop = (PROJECT / "os" / "scripts" / "desktop.gd").read_text(encoding="utf-8")
        self.assertIn('load("res://os/scenes/vera_window.tscn")', desktop)
        self.assertIn('and app != "vera"', desktop)
        self.assertIn('OS.get_environment("STITCHREAPEROS_VERA")', desktop)
        shell = (PROJECT / "os" / "scripts" / "session_shell.gd").read_text(encoding="utf-8")
        for intent in ("vera.status", "vera.ask", "vera.disable"):
            self.assertIn(f'client.send_intent("{intent}"', shell)
        self.assertIn("dock.vera_pressed", desktop)
        client = (PROJECT / "os" / "scripts" / "session_client.gd").read_text(encoding="utf-8")
        for kind in ("vera.status", "vera.answer", "vera.disabled"):
            self.assertIn(f'kind == "{kind}"', client)

    def test_the_3d_feed_is_separate_and_opt_in(self):
        stage = (PROJECT / "os" / "scripts" / "avatar_stage.gd").read_text(encoding="utf-8")
        self.assertIn('OS.get_environment("STITCHREAPEROS_VERA_3D")', stage)
        self.assertIn('OS.get_environment("STITCHREAPEROS_VERA_BRIDGE_PORT")', stage)
        self.assertIn('bridge.set("auto_connect", true)', stage)
        self.assertIn('bridge.set("auto_connect", false)', stage)
        self.assertTrue((PROJECT / "os" / "tests" / "smoke_vera3d.gd").is_file(),
                        "no 3D bridge smoke")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
