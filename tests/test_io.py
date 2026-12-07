import json
import os
import unittest

from helpers import TempBuild, build, fixture, load_json


class CanonicalJson(unittest.TestCase):
    def test_dump_format(self):
        text = build.dump({"b": 1, "a": ["é"]})
        self.assertEqual(text, '{\n  "b": 1,\n  "a": [\n    "é"\n  ]\n}\n')

    def test_dump_sorted(self):
        self.assertEqual(build.dump({"b": 1, "a": 2}, sort_keys=True), '{\n  "a": 2,\n  "b": 1\n}\n')

    def test_digest_ignores_key_order(self):
        self.assertEqual(build.digest({"a": 1, "b": [1, 2]}), build.digest({"b": [1, 2], "a": 1}))
        self.assertNotEqual(build.digest({"a": 1}), build.digest({"a": 2}))

    def test_write_if_changed(self):
        t = TempBuild()
        try:
            p = os.path.join(t.dir, "sub", "x.json")
            self.assertTrue(build.write_if_changed(p, "1\n"))
            mtime = os.stat(p).st_mtime_ns
            self.assertFalse(build.write_if_changed(p, "1\n"))
            self.assertEqual(os.stat(p).st_mtime_ns, mtime)
            self.assertTrue(build.write_if_changed(p, "2\n"))
            with open(p, "rb") as f:
                self.assertEqual(f.read(), b"2\n")
        finally:
            t.cleanup()


class ChangeDetection(unittest.TestCase):
    def setUp(self):
        self.t = TempBuild()

    def tearDown(self):
        self.t.cleanup()

    def test_source_digests_stored_not_raw(self):
        self.t.run()
        files = os.listdir(self.t.path("data", "source"))
        self.assertEqual(files, ["sha256.json"])
        digests = load_json(self.t.path("data", "source", "sha256.json"))
        self.assertEqual(sorted(digests), ["active", "talkers"])

    def test_unchanged_sources_skip(self):
        self.assertTrue(self.t.run())
        self.assertFalse(self.t.run())

    def test_changed_feed_rebuilds(self):
        self.t.run()
        active = fixture("active.json")
        active["dateChecked"] = "2026-12-08T03:00:00.000Z"
        self.assertTrue(self.t.run(active=active))


if __name__ == "__main__":
    unittest.main()
