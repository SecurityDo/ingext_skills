#!/usr/bin/env python3
"""Tests for the Fluency 9 Applications page logic ported in evaluate_health.py and reduce_history.py.

  python3 -m unittest test_evaluate_health.py
"""
import importlib.util, json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


eh = load("evaluate_health")
DAY = 86400000
NOW = 1_790_000_000_000


def app(**over):
    base = {"application": "WinNXLog", "instance": "i", "state": "Running", "errorMsg": None, "errorStates": [], "actions": [],
            "sources": [{"id": "src", "name": "Src", "type": "syslog", "integration": None, "disable": False}],
            "routers": [{"id": "rt", "name": "Router"}], "pipes": [{"id": "pipe1", "name": "Pipe", "sinkIDs": ["shared"]}],
            "sinks": [{"id": "own", "name": "Own sink"}], "integrations": [], "lastActive": {}, "traffic": {}}
    base.update(over)
    return base


def reduce_history(series_by_file, now_ms=NOW):
    with tempfile.TemporaryDirectory() as d:
        raws = []
        for i, series in enumerate(series_by_file):
            path = os.path.join(d, "r%d.json" % i)
            with open(path, "w") as f:
                json.dump({"series": series}, f)
            raws += ["--raw", path]
        out = os.path.join(d, "history.json")
        subprocess.run([sys.executable, os.path.join(HERE, "reduce_history.py"), *raws, "--out", out, "--now-ms", str(now_ms)], check=True, capture_output=True)
        with open(out) as f:
            return json.load(f)


def points(values, end=NOW):
    return [{"timestamp": end - (len(values) - 1 - i) * DAY, "value": v} for i, v in enumerate(values)]


class PipeOutput(unittest.TestCase):
    def test_pipe_to_a_shared_sink_counts_as_output(self):
        r = eh.evaluate_full(app(traffic={"pipe1": {"pass": 4096}}), NOW)
        self.assertEqual(r["outputBytes"], 4096)
        self.assertEqual(r["status"], "running")

    def test_pipe_that_also_writes_to_an_own_sink_is_not_double_counted(self):
        r = eh.evaluate_full(app(pipes=[{"id": "pipe1", "name": "Pipe", "sinkIDs": ["own", "shared"]}], traffic={"pipe1": {"pass": 4096}, "own": {"output": 100}}), NOW)
        self.assertEqual(r["outputBytes"], 100)

    def test_history_includes_pipe_output(self):
        hist = reduce_history([[{"metric": {"id": "pipe1"}, "points": points([5] * 31)}]])
        r = eh.evaluate_full(app(), NOW, None, True, True, hist["slots"], hist["pipes"])
        self.assertEqual(r["history"]["status"], "active")
        self.assertEqual(r["history"]["days"], 31)


class HistoryPlacement(unittest.TestCase):
    def test_points_go_in_their_own_day(self):
        series = [{"metric": {"application": "Old"}, "points": points([1] * 16, NOW - 10 * DAY)},
                  {"metric": {"application": "Full"}, "points": points([1] * 31)}]
        hist = reduce_history([series])
        daily = hist["apps"]["Old"]["daily"]
        self.assertEqual(len(daily), 31)
        self.assertEqual([i for i, v in enumerate(daily) if v is not None], list(range(5, 21)))
        old = eh.assess_history(daily)
        self.assertEqual(old["seenDays"], 26)   # in the history since slot 5 of 31, though its series ended 10 days ago
        r = eh.evaluate_full(app(application="Old"), NOW, hist["apps"]["Old"], True, True, hist["slots"], hist["pipes"])
        self.assertFalse(r["new"])

    def test_new_application_is_decided_by_its_first_day(self):
        series = [{"metric": {"application": "Fresh"}, "points": points([0, 0, 7, 9, 3], NOW)},
                  {"metric": {"application": "Full"}, "points": points([1] * 31)}]
        hist = reduce_history([series])
        r = eh.evaluate_full(app(application="Fresh"), NOW, hist["apps"]["Fresh"], True, True, hist["slots"], hist["pipes"])
        self.assertTrue(r["new"])
        self.assertEqual(r["firstSeenMs"], hist["slots"][-5])
        self.assertTrue(r["newReason"].startswith("First seen in traffic on "))
        # a tenant with no full history is not all NEW
        young = reduce_history([[series[0]]])
        r = eh.evaluate_full(app(application="Fresh"), NOW, young["apps"]["Fresh"], True, False, young["slots"], young["pipes"])
        self.assertFalse(r["new"])

    def test_integration_creation_time_is_the_fallback(self):
        r = eh.evaluate_full(app(installedMs=NOW - 2 * DAY), NOW)
        self.assertTrue(r["new"])
        self.assertTrue(r["newReason"].startswith("Integration created on "))
        self.assertIsNone(eh.evaluate_full(app(installedMs=NOW - 9 * DAY), NOW)["newReason"])

    def test_invalid_values_stop_the_reduction(self):
        with self.assertRaises(subprocess.CalledProcessError):
            reduce_history([[{"metric": {"application": "A"}, "points": [{"timestamp": NOW, "value": "-1"}]}]])


class MissingComponents(unittest.TestCase):
    def test_missing_component_is_listed_but_does_not_warn(self):
        r = eh.evaluate_full(app(actions=[{"resource": "datasource", "id": "gone"}, {"resource": "datasource", "id": "src"}]), NOW)
        self.assertEqual(r["status"], "running")
        self.assertNotIn("Missing component", r["signals"])
        self.assertEqual(r["missingComponents"], [{"resource": "datasource", "id": "gone"}])

    def test_router_pipe_ids_with_hyphens_match(self):
        a = app(pipes=[{"id": "pipe-1", "name": "Pipe", "sinkIDs": []}], actions=[
            {"resource": "routerPipe", "id": "router-9-pipe-1"}, {"resource": "routerPipe", "id": "router-9-pipe-2"}, {"resource": "invitation", "id": "x"}])
        self.assertEqual(eh.evaluate_full(a, NOW)["missingComponents"], [{"resource": "routerPipe", "id": "router-9-pipe-2"}])

    def test_waiting_for_consent_is_its_own_signal(self):
        r = eh.evaluate_full(app(state="WaitingForConsent"), NOW)
        self.assertEqual(r["status"], "warning")
        self.assertEqual(r["labels"], ["Waiting for consent"])
        self.assertIn("Waiting for consent", r["signals"])


if __name__ == "__main__":
    unittest.main()
