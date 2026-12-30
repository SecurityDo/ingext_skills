"""The query-log appendix: scripts/call_log.py and the appendix part of scripts/render_closure.py.

    python3 SKILLS/incident-investigation/tests/test_appendix.py
"""
import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
SCRIPTS, EXAMPLES = SKILL / "scripts", SKILL / "assets" / "examples"
WITH = EXAMPLES / "session_takeover_appendix_closure.json"
sys.path.insert(0, str(SCRIPTS))
import call_log  # noqa: E402

CALL = {"action": "Log query", "method": "kql_search", "query": "T | take 1", "why": "Why.", "result": "1 row.", "status": "ok"}


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.log = self.dir / "calls.jsonl"

    def run_script(self, script, *args, stdin=None, ok=True):
        r = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], text=True, capture_output=True,
                           input=None if stdin is None else "\n".join(json.dumps(o) for o in stdin))
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        return r

    def add(self, *calls, ok=True):
        return self.run_script("call_log.py", "add", self.log, stdin=calls, ok=ok)

    def link(self, *links, ok=True):
        return self.run_script("call_log.py", "link", self.log, stdin=links, ok=ok)

    def entries(self):
        return [json.loads(ln) for ln in self.log.read_text().splitlines()] if self.log.exists() else []

    def render(self, closure, *args, ok=True):
        src, out = self.dir / "closure.json", self.dir / "out.html"
        src.write_text(json.dumps(closure))
        out.unlink(missing_ok=True)
        r = self.run_script("render_closure.py", src, "-o", out, *args, ok=ok)
        self.assertEqual(out.exists(), ok)
        return (out.read_text() if ok else ""), r.stderr


class Logging(Base):
    def test_ids_follow_the_log_and_time_is_utc(self):
        self.add(CALL, CALL)
        self.add(CALL)
        self.assertEqual([e["id"] for e in self.entries()], ["A1", "A2", "A3"])
        for e in self.entries():
            self.assertRegex(e["time"], call_log.TIME)

    def test_connector_and_account_are_left_out(self):
        self.add({**CALL, "method": "mcp__Example_One__lake_search", "query": {"account": "contoso", "limit": 1}})
        e = self.entries()[0]
        self.assertEqual((e["method"], json.loads(e["query"])), ("lake_search", {"limit": 1}))
        self.add({**CALL, "why": "Asked mcp__Example_One__kql_search"}, ok=False)

    def test_one_bad_entry_logs_nothing(self):
        for bad in ({"status": "done"}, {"why": ""}, {"query": ""}, {"tabel": "Office365"}, {"id": "A9"}, {"replaces": "A7"},
                    {"time": "yesterday"}, {"result": "Risk score 3600."}, {"bundled": "ip_census"}):
            self.add(CALL, {**CALL, **bad}, ok=False)
            self.assertEqual(self.entries(), [], bad)

    def test_bundled_query_is_the_file_without_comments(self):
        self.add({**{k: v for k, v in CALL.items() if k != "query"}, "bundled": "ip_census", "vars": {"IPS": '"192.0.2.1"'}})
        lines = (SKILL / "assets/queries/ip_census.kql").read_text().splitlines()
        self.assertEqual(self.entries()[0]["query"],
                         "\n".join(ln for ln in lines if not ln.startswith("//")).replace("{IPS}", '"192.0.2.1"'))

    def test_every_bundled_query_expands(self):
        for path in (SKILL / "assets" / "queries").glob("*.kql"):
            code = "\n".join(ln for ln in path.read_text().splitlines() if not ln.lstrip().startswith("//"))
            names = set(re.findall(r"\{([A-Z][A-Z0-9_]*)\}", code))
            _, text = call_log.expand(path.name, {n: "x" for n in names})
            self.assertNotRegex(text, r"\{[A-Z]+\}|^\s*//", path.name)
            for wrong in ([{**{n: "x" for n in names}, "OTHER": "x"}] + ([{}] if names else [])):
                with self.assertRaises(ValueError):
                    call_log.expand(path.name, wrong)

    def test_retry_marks_the_call_it_replaces(self):
        self.add({**CALL, "status": "failed"}, {**CALL, "replaces": "A1"})
        first, second = self.entries()
        self.assertEqual(first["replaced_by"], "A2")
        self.assertNotIn("replaces", second)

    def test_backfilled_call_without_time_or_query(self):
        late = {k: v for k, v in CALL.items() if k != "query"}
        self.add({**late, "query_note": "The exact text is no longer available."}, {**CALL, "backfilled": True})
        noted, backfilled = self.entries()
        self.assertEqual((noted["query"], backfilled["time"]), ("", ""))


class Records(Base):
    def test_rows_are_copied_from_a_saved_result(self):
        self.add(CALL)
        saved = self.dir / "r.json"
        row = ["2026-09-28T08:14:05Z", "198.51.100.23", "x"]
        saved.write_text(json.dumps({"data": {"Tables": [{"Columns": [{"ColumnName": c} for c in ("Time", "IP", "Extra")],
                                                          "Rows": [["2026-09-28T08:12:41Z", "203.0.113.44", "x"], row, row]}]}}))
        self.link({"id": "A1", "led_to": "Moved.", "record_file": str(saved), "match": {"IP": row[1]}, "fields": ["Time", "IP"]})
        self.assertEqual(self.entries()[0]["record"], [{"Time": row[0], "IP": row[1]}])
        before = self.log.read_text()
        self.link({"id": "A1", "record_file": str(saved), "match": {"IP": "192.0.2.9"}}, ok=False)
        self.link({"id": "A1", "record_file": str(saved), "fields": ["Tiem"]}, ok=False)
        self.link({"id": "A2", "led_to": "Nothing."}, ok=False)
        self.assertEqual(self.log.read_text(), before)

    def test_secrets_and_risk_scores_leave_the_record(self):
        self.add(CALL)
        r = self.link({"id": "A1", "led_to": "A credential was added.", "record": {
            "riskScore": 3600, "hint": "aB3", "app": "Example", "note": '{"secretText":"abc123"}', "Methods": "Password: Correct password"}})
        self.assertIn("taken out of the record", r.stdout)
        self.assertEqual(self.entries()[0]["record"], [{"hint": "[removed]", "app": "Example", "note": '{"secretText":"[removed]"}',
                                                        "Methods": "Password: Correct password"}])

    def test_secrets_are_refused_in_text_and_queries(self):
        for bad in ({"result": "Password=Summer2026 was sent"}, {"why": "Bearer " + "a" * 30}, {"query": "T | where x == 'eyJhbGciOiJI.eyJzdWIiOiIx.abc'"}):
            self.add({**CALL, **bad}, ok=False)
        self.add({**CALL, "query": "T | summarize password = countif(Operation has 'password')"})


class Rendering(Base):
    def setUp(self):
        super().setUp()
        self.closure = json.loads(WITH.read_text())

    def test_off_leaves_no_trace(self):
        for path in EXAMPLES.glob("*.json"):
            closure = json.loads(path.read_text())
            if "appendix" not in closure:
                page, err = self.render(closure)
                self.assertNotRegex(page, r"\bax-|class=\"appendix|Appendix")
                self.assertEqual((page, err), self.render(closure, "--no-appendix"))

    def test_customer_copy_is_the_report_that_never_had_one(self):
        plain = copy.deepcopy(self.closure)
        del plain["appendix"]
        for _, row, _ in call_log.refs(plain):
            row.pop("ref", None)
        self.assertEqual(self.render(self.closure, "--no-appendix"), self.render(plain))

    def test_customer_copy_warns_when_the_text_points_at_the_log(self):
        self.closure["lede"] += " See A9."
        self.assertIn("A9", self.render(self.closure, "--no-appendix")[1])

    def test_links_land_and_order_is_evidence_appendix_footer(self):
        page, err = self.render(self.closure)
        self.assertEqual(err, "")
        targets = set(re.findall(r'href="#(appendix-a\d+)"', page))
        self.assertTrue(targets)
        self.assertLessEqual(targets, set(re.findall(r'id="(appendix-a\d+)"', page)))
        order = [page.index(x) for x in ("<h2>Evidence</h2>", '<div class="appendix">', '<div class="footer">')]
        self.assertEqual(order, sorted(order))

    def test_counts_come_from_the_entries(self):
        page, _ = self.render(self.closure)
        total = re.search(r'<tr class="total">(.*?)</tr>', page).group(1)
        entries = self.closure["appendix"]["entries"]
        self.assertEqual([int(n) for n in re.findall(r">(\d+)<", total)],
                         [len(entries), sum(e["status"] == "empty" for e in entries), sum(e["status"] == "failed" for e in entries),
                          page.count(">used in report<")])

    def test_tenant_data_is_escaped(self):
        self.closure["appendix"]["entries"][0].update(query='<script>x</script><div class="footer">', result="<b>x</b>", record=[{"<i>": "<u>"}])
        page, _ = self.render(self.closure)
        self.assertNotRegex(page, r"<script>x|<b>x</b>|<u>")
        self.assertEqual(page.count('<div class="footer">'), 1)

    def test_broken_references_stop_the_report(self):
        rows, entries = self.closure["timeline"]["rows"], self.closure["appendix"]["entries"]
        rows[0]["ref"] = ["A99"]
        self.assertIn("A99", self.render(self.closure, ok=False)[1])
        rows[0]["ref"] = ["A9"]
        entries[1]["id"] = "A1"
        self.assertIn("used twice", self.render(self.closure, ok=False)[1])
        self.closure["appendix"] = True
        self.assertIn("no entries", self.render(self.closure, ok=False)[1])
        del self.closure["appendix"]
        self.assertIn("no appendix", self.render(self.closure, ok=False)[1])

    def test_loose_ends_are_warnings(self):
        rows = self.closure["timeline"]["rows"]
        del rows[0]["ref"]
        rows[1]["ref"] = ["A6"]
        err = self.render(self.closure)[1]
        for text in ("timeline.rows[1]: no ref", "rests on A6, a call that failed", "A6: cited by timeline.rows[2] but has no led_to"):
            self.assertIn(text, err)

    def test_merge_twice_is_the_same_file(self):
        self.add(CALL)
        closure = self.dir / "c.json"
        closure.write_text(json.dumps({"appendix": {"title": "Mine"}}))
        self.run_script("call_log.py", "merge", self.log, closure)
        once = closure.read_text()
        self.run_script("call_log.py", "merge", self.log, closure)
        self.assertEqual(closure.read_text(), once)
        self.assertEqual(json.loads(once)["appendix"], {"title": "Mine", "entries": self.entries()})


if __name__ == "__main__":
    unittest.main()
