import os
import unittest

from helpers import TempBuild, all_up, load_json

T = "2026-12-07T03:00:00.000Z"
D = "2026-12-07"


def up(host, port, **extra):
    h = {"host": host, "port": port}
    h.update(extra)
    h.update({"status": "up", "lastChecked": T, "lastUp": T, "firstSeen": D})
    return h


def unknown(host, port, **extra):
    h = {"host": host, "port": port}
    h.update(extra)
    h.update({"status": "unknown", "lastChecked": None, "lastUp": None, "firstSeen": D})
    return h


class Hosts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = TempBuild()
        cls.t.run()

    @classmethod
    def tearDownClass(cls):
        cls.t.cleanup()

    def hosts(self, tid):
        return self.t.talker(tid)["hosts"]

    def test_foo_lowercase_sorted_tls(self):
        self.assertEqual(self.hosts("foo"), [
            unknown("alt.foo.example", 2323),
            up("foo.example", 4000, protocols=["tls"]),
        ])

    def test_feed_match_case_and_string_port(self):
        self.assertEqual(self.hosts("bar"), [up("bar.example", 7000)])

    def test_blocked_is_never_up(self):
        t = TempBuild()
        try:
            t.run(active=all_up())
            self.assertFalse(os.path.exists(t.path("talkers", "blocked-one.json")))
            state = load_json(t.path("data", "state.json"))
            self.assertEqual(state["blocked.example:6000"], {"firstSeen": D, "lastUp": None})
        finally:
            t.cleanup()

    def test_no_port_and_talker_level_ssh(self):
        t = TempBuild()
        try:
            t.run(active=all_up())
            self.assertEqual(t.talker("no-port")["hosts"], [up("noport.example", None)])
            self.assertEqual(t.talker("shell-talker")["hosts"],
                             [up("shell.example", 22, protocols=["ssh"])])
        finally:
            t.cleanup()

    def test_shared_host_both_up(self):
        self.assertEqual(self.hosts("shared-a"), [up("shared.example", 8000)])
        self.assertEqual(self.hosts("shared-b"), [up("shared.example", 8000, protocols=["web"])])

    def test_talker_flag_needs_single_host(self):
        from helpers import fixture
        talkers = fixture("talkers.json")
        talkers["talkers"] = [{"name": "Two", "ssl": True, "hosts": [
            {"hostname": "b.example", "port": 2}, {"hostname": "a.example", "port": None},
            {"hostname": "A.example"}, {"hostname": "a.example", "port": 1}]}]
        active = fixture("active.json")
        active["talkers"].append({"name": "Two", "hostname": "b.example", "port": 2})
        t = TempBuild()
        try:
            t.run(talkers=talkers, active=active)
            hosts = t.talker("two")["hosts"]
            self.assertEqual([(h["host"], h["port"]) for h in hosts],
                             [("a.example", None), ("a.example", 1), ("b.example", 2)])
            self.assertTrue(all("protocols" not in h for h in hosts))
        finally:
            t.cleanup()

    def test_state(self):
        state = load_json(self.t.path("data", "state.json"))
        self.assertEqual(state["foo.example:4000"], {"firstSeen": D, "lastUp": T})
        self.assertEqual(state["noport.example:"], {"firstSeen": D, "lastUp": None})
        self.assertNotIn("hidden.example:9000", state)
        self.assertNotIn("nowhere.example:1111", state)
        self.assertEqual(list(state), sorted(state))


if __name__ == "__main__":
    unittest.main()
