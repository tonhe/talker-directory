"""A rerun writes nothing, and a feed change touches only what it must."""
import os
import unittest

from helpers import TempBuild, fixture, load_json


def changed(before, after):
    """Paths added, removed or rewritten between two snapshots."""
    return {p for p in set(before) | set(after) if before.get(p) != after.get(p)}


class DiffTest(unittest.TestCase):
    def setUp(self):
        self.tb = TempBuild()
        self.addCleanup(self.tb.cleanup)
        self.assertTrue(self.tb.run())

    def up_ids(self):
        return {t["id"] for t in load_json(self.tb.path("index.json"))["talkers"] if t["hosts"]}

    def test_same_input_writes_nothing(self):
        before = self.tb.snapshot()
        mtimes = {p: os.stat(self.tb.path(p)).st_mtime_ns for p in before}
        self.assertFalse(self.tb.run())
        self.assertEqual(self.tb.snapshot(), before)
        self.assertEqual({p: os.stat(self.tb.path(p)).st_mtime_ns for p in before}, mtimes)

    def test_forced_rebuild_is_byte_identical(self):
        before = self.tb.snapshot()
        mtimes = {p: os.stat(self.tb.path(p)).st_mtime_ns for p in before}
        self.assertTrue(self.tb.run(force=True))
        self.assertEqual(self.tb.snapshot(), before)
        # Unchanged files are not rewritten either, so their times stay.
        self.assertEqual({p: os.stat(self.tb.path(p)).st_mtime_ns for p in before}, mtimes)

    def test_talker_going_down_loses_its_files(self):
        before = self.tb.snapshot()
        active = fixture("active.json")
        active["talkers"] = [a for a in active["talkers"] if a["name"] != "Bar"]
        self.assertTrue(self.tb.run(active=active))
        after = self.tb.snapshot()
        self.assertNotIn(os.path.join("talkers", "bar.json"), after)
        self.assertNotIn(os.path.join("notes", "bar.md"), after)
        self.assertEqual(changed(before, after), {
            os.path.join("talkers", "bar.json"),
            os.path.join("notes", "bar.md"),
            "index.json",
            os.path.join("data", "source", "sha256.json"),
        })

    def test_new_check_time_touches_only_up_talkers(self):
        up = self.up_ids()
        self.assertTrue(up)
        before = self.tb.snapshot()
        active = fixture("active.json")
        active["dateChecked"] = "2026-12-08T03:00:00.000Z"
        self.assertTrue(self.tb.run(active=active))
        expected = {os.path.join("talkers", tid + ".json") for tid in up}
        expected |= {"index.json", os.path.join("data", "state.json"),
                     os.path.join("data", "source", "sha256.json")}
        self.assertEqual(changed(before, self.tb.snapshot()), expected)


if __name__ == "__main__":
    unittest.main()
