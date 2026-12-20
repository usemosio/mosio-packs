import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import recipe_locales as rl  # noqa: E402


def index(*items):
    return {"items": [dict(type="mosio:recipe", tags=["cerita"], description="A story.", **i) for i in items]}


class LocaleTests(unittest.TestCase):
    def test_repo_files_are_in_step(self):
        self.assertEqual(rl.problems(rl.load(rl.INDEX), rl.load(rl.LOCALE)), [])

    def test_merge_sets_and_drops_locales(self):
        idx = index({"name": "a"}, {"name": "b", "locales": {"id": {"title": "Lama", "description": "Lama."}}})
        out = rl.merged(idx, {"a": {"title": "Cerita", "description": "Sebuah cerita."}})
        self.assertEqual(out["items"][0]["locales"], {"id": {"title": "Cerita", "description": "Sebuah cerita."}})
        self.assertNotIn("locales", out["items"][1])
        self.assertNotIn("locales", idx["items"][0], "the input index is left alone")

    def test_limits_and_coverage(self):
        idx = rl.merged(index({"name": "a"}), {"a": {"title": "x" * 27, "description": "y" * 171}})
        found = rl.problems(idx, {"a": {"title": "x" * 27, "description": "y" * 171}, "z": {"title": "Z", "description": "Z."}}, verify_items=False)
        self.assertTrue(any("title 27" in p for p in found))
        self.assertTrue(any("description 171" in p for p in found))
        self.assertTrue(any(p.startswith("z:") for p in found))

    def test_stray_tags_and_out_of_step_index(self):
        idx = index({"name": "a"})
        idx["items"][0]["tags"] = ["social"]
        found = rl.problems(idx, {"a": {"title": "A", "description": "A."}}, verify_items=False)
        self.assertTrue(any("social" in p for p in found))
        self.assertTrue(any("not in step" in p for p in found))

    def test_item_sha_matches_registry_rule(self):
        files = [{"path": "b", "content": "2"}, {"path": "a", "content": "1"}]
        import hashlib

        self.assertEqual(rl.item_sha(files), hashlib.sha256(b"a\x001\x00b\x002\x00").hexdigest())


if __name__ == "__main__":
    unittest.main()
