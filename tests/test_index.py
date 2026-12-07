import unittest

from helpers import TempBuild, check_schema, load_json, schema

T = "2026-12-07T03:00:00.000Z"


class Index(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = TempBuild()
        cls.t.run()
        cls.index = load_json(cls.t.path("index.json"))

    @classmethod
    def tearDownClass(cls):
        cls.t.cleanup()

    def test_schema(self):
        self.assertEqual(check_schema(self.index, schema("index.schema.json")), [])

    def test_key_order(self):
        self.assertEqual(list(self.index), ["schemaVersion", "updated", "talkers"])
        self.assertEqual(self.index["schemaVersion"], 1)
        self.assertEqual(self.index["updated"], T)
        for entry in self.index["talkers"]:
            self.assertEqual(list(entry), ["id", "name", "family", "file", "notes", "hosts"])

    def test_sorted_online_unmerged(self):
        ids = [e["id"] for e in self.index["talkers"]]
        self.assertEqual(ids, ["bar", "foo", "shared-a", "shared-b"])

    def test_only_up_hosts(self):
        up = {(e["id"], h["host"], h["port"]) for e in self.index["talkers"] for h in e["hosts"]}
        self.assertEqual(up, {("foo", "foo.example", 4000), ("bar", "bar.example", 7000),
                              ("shared-a", "shared.example", 8000),
                              ("shared-b", "shared.example", 8000)})
        foo = next(e for e in self.index["talkers"] if e["id"] == "foo")
        self.assertEqual(foo, {"id": "foo", "name": "Foo Talker", "family": "ewtoo",
                               "file": "talkers/foo.json", "notes": foo["notes"],
                               "hosts": [{"host": "foo.example", "port": 4000, "lastUp": T}]})

    def test_paths_point_at_published_files(self):
        import os
        with_notes = 0
        for e in self.index["talkers"]:
            self.assertEqual(e["file"], "talkers/%s.json" % e["id"])
            self.assertTrue(os.path.isfile(self.t.path(e["file"])))
            notes = self.t.path("notes", e["id"] + ".md")
            if os.path.isfile(notes):
                with_notes += 1
                self.assertEqual(e["notes"], "notes/%s.md" % e["id"])
            else:
                self.assertIsNone(e["notes"])
        # Control: the fixtures must exercise both branches.
        self.assertTrue(0 < with_notes < len(self.index["talkers"]))

    def test_merged_left_out(self):
        t = TempBuild()
        try:
            t.run()
            t.set_merges({"shared-b": "shared-a"})
            t.run(force=True)
            ids = [e["id"] for e in load_json(t.path("index.json"))["talkers"]]
            self.assertNotIn("shared-b", ids)
            self.assertIn("shared-a", ids)
            self.assertEqual(t.talker("shared-b")["mergedInto"], "shared-a")
        finally:
            t.cleanup()

    def test_schema_check_catches_errors(self):
        bad = dict(self.index, extra=1)
        self.assertTrue(check_schema(bad, schema("index.schema.json")))


if __name__ == "__main__":
    unittest.main()
