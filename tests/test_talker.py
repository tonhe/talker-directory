import os
import unittest

from helpers import TempBuild, all_up, check_schema, schema

ORDER = ["id", "name", "formerNames", "mergedInto", "codebase", "description",
         "website", "opened", "closed", "hosts"]
# Every visible talker is online in all_up() except Blocked One, whose only host is blocked.
EXPECTED_IDS = ["bar", "castle", "castle-two", "foo", "no-port",
                "shared-a", "shared-b", "shell-talker"]


class Talker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = TempBuild()
        cls.t.run(active=all_up())

    @classmethod
    def tearDownClass(cls):
        cls.t.cleanup()

    def test_ids_and_hidden_skipped(self):
        names = sorted(n[:-5] for n in os.listdir(self.t.path("talkers")) if n.endswith(".json"))
        self.assertEqual(names, EXPECTED_IDS)

    def test_key_order_and_schema(self):
        s = schema("talker.schema.json")
        for tid in EXPECTED_IDS:
            rec = self.t.talker(tid)
            self.assertEqual(list(rec), ORDER, tid)
            self.assertEqual(check_schema(rec, s), [], tid)

    def test_foo(self):
        rec = self.t.talker("foo")
        self.assertEqual(rec["name"], "Foo Talker")
        self.assertEqual(rec["formerNames"], ["Old Foo"])
        self.assertIsNone(rec["mergedInto"])
        self.assertEqual(rec["codebase"], {"name": "pgplus", "family": "ewtoo"})
        self.assertEqual(rec["description"], "A test talker. Mail the admins or write to.")
        self.assertEqual(rec["website"], "https://foo.example/")
        self.assertEqual(rec["opened"], 1996)
        self.assertEqual(rec["closed"], 2004)

    def test_codebase_variants(self):
        self.assertEqual(self.t.talker("bar")["codebase"], {"name": "nuts", "family": "nuts"})
        self.assertEqual(self.t.talker("castle")["codebase"], {"name": "made-up-base", "family": None})
        self.assertEqual(self.t.talker("castle-two")["codebase"], {"name": None, "family": None})

    def test_missing_fields_null(self):
        rec = self.t.talker("no-port")
        for key in ("description", "website", "opened", "closed"):
            self.assertIsNone(rec[key], key)
        self.assertEqual(rec["formerNames"], [])

    def test_notes(self):
        with open(self.t.path("notes", "foo.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "First line\nSecond line\ncontact:\n\nAdmins: Alice\nCoders: Carol\n")
        with open(self.t.path("notes", "bar.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "Typo field note.\n")
        self.assertEqual(sorted(os.listdir(self.t.path("notes"))), ["bar.md", "foo.md"])

    def test_no_emails_anywhere(self):
        for rel, data in self.t.snapshot().items():
            self.assertNotRegex(data.decode("utf-8"), r"[\w.+-]+@[\w-]+\.[\w.]+", rel)


if __name__ == "__main__":
    unittest.main()
