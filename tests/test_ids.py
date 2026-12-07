"""Ids survive renames and host moves, are never reused, and merges keep both files.

Every build here has all fixture talkers online, since only online talkers get files."""
import os
import unittest

from helpers import TempBuild, all_up, fixture, load_json


def ids_of(tb):
    """Map talker name to id from the registry."""
    return {v["name"]: k for k, v in load_json(tb.path("data", "ids.json")).items()}


def source_talker(doc, name, nth=0):
    return [t for t in doc["talkers"] if t["name"] == name][nth]


class IdTest(unittest.TestCase):
    def setUp(self):
        self.tb = TempBuild()
        self.addCleanup(self.tb.cleanup)
        self.assertTrue(self.build())
        self.first = load_json(self.tb.path("data", "ids.json"))

    def build(self, **kw):
        """Build with every fixture talker online, so each has its file."""
        return self.tb.run(active=all_up(kw.get("talkers")), **kw)

    def files(self):
        return sorted(n[:-5] for n in os.listdir(self.tb.path("talkers")) if n.endswith(".json"))

    def test_rename_keeps_id(self):
        doc = fixture("talkers.json")
        source_talker(doc, "Shell Talker")["name"] = "Shell World"
        self.assertTrue(self.build(talkers=doc))
        self.assertEqual(self.tb.talker("shell-talker")["name"], "Shell World")
        self.assertNotIn("shell-world", self.files())

    def test_host_move_keeps_id(self):
        doc = fixture("talkers.json")
        source_talker(doc, "Castle", 1)["hosts"] = [{"hostname": "castle.three.example", "port": 5050}]
        self.assertTrue(self.build(talkers=doc))
        self.assertEqual(self.tb.talker("castle-two")["hosts"][0]["host"], "castle.three.example")
        self.assertEqual(self.tb.talker("castle")["hosts"][0]["host"], "castle.one.example")

    def test_reordered_source_keeps_ids(self):
        doc = fixture("talkers.json")
        doc["talkers"].reverse()
        self.assertTrue(self.build(talkers=doc))
        self.assertEqual(load_json(self.tb.path("data", "ids.json")), self.first)

    def test_rebuild_keeps_registry(self):
        self.assertTrue(self.build(force=True))
        self.assertEqual(load_json(self.tb.path("data", "ids.json")), self.first)

    def test_new_name_and_host_is_a_new_talker(self):
        doc = fixture("talkers.json")
        t = source_talker(doc, "Shell Talker")
        t["name"] = "Elsewhere"
        t["hosts"] = [{"hostname": "elsewhere.example", "port": 23}]
        self.assertTrue(self.build(talkers=doc))
        self.assertIn("elsewhere", self.files())
        registry = load_json(self.tb.path("data", "ids.json"))
        self.assertEqual(registry["shell-talker"], self.first["shell-talker"])
        self.assertNotEqual(ids_of(self.tb)["Elsewhere"], "shell-talker")

    def test_retired_id_stays_and_is_not_reused(self):
        doc = fixture("talkers.json")
        doc["talkers"] = [t for t in doc["talkers"] if t["name"] != "Bar"]
        doc["talkers"].append({"name": "Barn", "ewtooAbbr": "BAR",
                               "hosts": [{"hostname": "barn.example", "port": 7001}]})
        self.assertTrue(self.build(talkers=doc))
        registry = load_json(self.tb.path("data", "ids.json"))
        self.assertEqual(registry["bar"], self.first["bar"])
        self.assertEqual(self.tb.talker("bar")["name"], "Bar")
        self.assertEqual(ids_of(self.tb)["Barn"], "bar-barn")
        self.assertIn("bar", [t["id"] for t in load_json(self.tb.path("index.json"))["talkers"]])

    def test_retired_id_not_reused_after_two_runs(self):
        doc = fixture("talkers.json")
        doc["talkers"] = [t for t in doc["talkers"] if t["name"] != "Bar"]
        self.assertTrue(self.build(talkers=doc))
        doc["talkers"].append({"name": "Barn", "ewtooAbbr": "BAR",
                               "hosts": [{"hostname": "barn.example", "port": 7001}]})
        self.assertTrue(self.build(talkers=doc))
        self.assertEqual(self.tb.talker("bar")["name"], "Bar")
        self.assertEqual(ids_of(self.tb)["Barn"], "bar-barn")

    def test_merge_keeps_both_files(self):
        self.tb.set_merges({"castle-two": "castle"})
        self.assertTrue(self.build(force=True))
        self.assertEqual(self.tb.talker("castle-two")["mergedInto"], "castle")
        self.assertIsNone(self.tb.talker("castle")["mergedInto"])
        index_ids = [t["id"] for t in load_json(self.tb.path("index.json"))["talkers"]]
        self.assertNotIn("castle-two", index_ids)
        self.assertIn("castle", index_ids)

    def test_merge_chain_resolves_to_end(self):
        self.tb.set_merges({"shared-a": "shared-b", "shared-b": "foo"})
        self.assertTrue(self.build(force=True))
        self.assertEqual(self.tb.talker("shared-a")["mergedInto"], "foo")
        self.assertEqual(self.tb.talker("shared-b")["mergedInto"], "foo")

    def test_merge_cycle_fails_without_writing(self):
        before = self.tb.snapshot()
        self.tb.set_merges({"shared-a": "shared-b", "shared-b": "shared-a"})
        with self.assertRaisesRegex(ValueError, "cycle"):
            self.build(force=True)
        self.assertEqual(self.tb.snapshot(), before)

    def test_merge_unknown_id_fails_without_writing(self):
        before = self.tb.snapshot()
        self.tb.set_merges({"castle": "no-such-talker"})
        with self.assertRaisesRegex(ValueError, "unknown id"):
            self.build(force=True)
        self.assertEqual(self.tb.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
