"""Laws are only laws if they are checked."""
from __future__ import annotations

import ast
import pathlib
import unittest

import vera_bishop
from vera_bishop.root.laws import LAWS, law_codes
from vera_bishop.root.manifest import TREE, by_layer, verify

PACKAGE = pathlib.Path(vera_bishop.__file__).parent
FORBIDDEN = {"requests", "urllib", "http", "socket", "ftplib", "smtplib", "telnetlib", "xmlrpc"}
LOOPBACK_BRIDGES = {"godot_bridge.py", "android_host.py", "android_probe.py"}


class TestLaws(unittest.TestCase):
    def test_every_law_declares_its_enforcement(self):
        self.assertEqual(len(law_codes()), len(set(law_codes())))
        for law in LAWS:
            self.assertTrue(law.statement.strip())
            self.assertTrue(law.enforced_by.strip(), msg=f"{law.code} has no enforcement")

    def test_no_branch_opens_a_network_connection(self):
        """L7: sockets exist only for loopback bridges, and only those two."""
        offenders = []
        for path in PACKAGE.rglob("*.py"):
            # vendor/ is Tom's own third-party-free codex, left untouched.
            # tests/ is allowed to open a socket: that is how the bridge is tested.
            if "vendor" in path.parts or "tests" in path.parts:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [alias.name.split(".")[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module.split(".")[0]]
                else:
                    continue
                hits = FORBIDDEN.intersection(names)
                if not hits:
                    continue
                # Two loopback bridges are allowed and each is asserted to name
                # 127.0.0.1 in test_allowed_sockets_are_loopback_only: the Godot
                # renderer bridge and the vera-host/1 phone storage host.
                if path.name in LOOPBACK_BRIDGES:
                    continue
                offenders.append(f"{path.relative_to(PACKAGE)}: {sorted(hits)}")
        self.assertEqual(offenders, [], msg="network imports outside the loopback bridge")

    def test_bridge_binds_loopback_only(self):
        from vera_bishop.limbs.godot_bridge import DEFAULT_HOST
        self.assertEqual(DEFAULT_HOST, "127.0.0.1")

    def test_allowed_sockets_are_loopback_only(self):
        """Permission to import a socket is not permission to reach the network."""
        for name, folder in (
            ("godot_bridge.py", "limbs"),
            ("android_host.py", "limbs"),
            ("android_probe.py", "tools"),
        ):
            text = (PACKAGE / folder / name).read_text(encoding="utf-8")
            self.assertIn("127.0.0.1", text, msg=f"{name} does not name loopback")
            self.assertNotIn("0.0.0.0", text, msg=f"{name} names all interfaces")


class TestManifest(unittest.TestCase):
    def test_every_declared_node_imports(self):
        report = verify()
        self.assertEqual(report["broken"], [], msg="; ".join(report["broken"]))
        self.assertTrue(report["ok"])

    def test_the_tree_has_all_seven_layers(self):
        layers = by_layer()
        for layer in ("root", "bark", "trunk", "sandbox", "limbs"):
            self.assertIn(layer, layers)
        for branch in ("perception", "cognition", "memory", "affect", "learning", "expression", "action"):
            self.assertIn(f"branch:{branch}", layers)
        self.assertGreaterEqual(len(TREE), 25)

    def test_no_module_is_declared_twice(self):
        modules = [node.module for node in TREE]
        self.assertEqual(len(modules), len(set(modules)))


if __name__ == "__main__":
    unittest.main()
