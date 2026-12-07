import unittest

from helpers import build


class Scrub(unittest.TestCase):
    def test_text(self):
        self.assertEqual(build.scrub("write to staff@example.net today"), "write to today")
        self.assertEqual(build.scrub("write to staff@example.net."), "write to.")
        self.assertEqual(build.scrub("x@y.example"), "")

    def test_list_drops_empty(self):
        self.assertEqual(build.scrub_list(["Old Foo", "a@b.example", "  "]), ["Old Foo"])

    def test_list_ignores_non_strings(self):
        self.assertEqual(build.scrub_list(["A", None, 3]), ["A"])
        self.assertEqual(build.scrub_list("not a list"), [])

    def test_resources(self):
        res = [
            {"type": "email", "url": "mailto:a@b.example"},
            {"type": "website", "url": "mailto:c@d.example"},
            {"type": "website", "url": "http://old.example/", "broken": True},
            {"type": "website", "url": "https://ok.example/"},
        ]
        self.assertEqual(build.website(res), "https://ok.example/")
        self.assertIsNone(build.website([{"type": "email", "url": "mailto:a@b.example"}]))
        self.assertIsNone(build.website(None))

    def test_html_cleaning(self):
        src = 'Mail <a href="mailto:foo@example.com">the admins</a> &amp; friends<br>next <b>line</b>'
        self.assertEqual(build.clean_html(src), "Mail the admins & friends\nnext line")

    def test_html_cleaning_br_variants_and_blank_lines(self):
        self.assertEqual(build.clean_html("a<br />b<BR/>c<br><br><br>d"), "a\nb\nc\n\nd")
        self.assertIsNone(build.clean_html("<br>me@x.example<br>"))
        self.assertIsNone(build.clean_html(None))


if __name__ == "__main__":
    unittest.main()
