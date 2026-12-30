#!/usr/bin/env python3
"""The query log behind a closure report's optional appendix: one JSON line per call.

    python3 scripts/call_log.py add   calls.jsonl < entries     log calls, prints the ID each one got
    python3 scripts/call_log.py link  calls.jsonl < links       set led_to / record / replaced_by on logged calls
    python3 scripts/call_log.py check calls.jsonl [closure.json]
    python3 scripts/call_log.py merge calls.jsonl closure.json [-o merged.json]

`add` and `link` read JSON objects from stdin, one after another or as an array, so a parallel batch is one
command and a query needs no shell quoting. Everything is checked before anything is written: one bad entry
means nothing in the batch is logged. references/query_log.md has the fields and the rules.

Standard library only.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
QUERY_DIRS = [d / "assets" / "queries" for d in
              (SKILL, SKILL.parent / "ingext-get-profile", SKILL.parent / "ingext-log-analytics-evidence")]

STATUSES = ("ok", "empty", "failed")
REQUIRED = ("id", "action", "method", "why", "result", "status")
FIELDS = REQUIRED + ("time", "table", "query", "query_note", "bundled", "replaced_by", "led_to", "record", "backfilled")
ADD_ONLY = ("vars", "query_file", "replaces")          # accepted by `add`, turned into the fields above
LINK_FIELDS = ("id", "led_to", "record", "record_file", "match", "fields", "replaced_by")
WORDS = ("action", "why", "result", "led_to", "query_note")     # the agent's own sentences

ID = re.compile(r"A[1-9]\d*")
TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d+)?)?Z")
PLACEHOLDER = re.compile(r"\{([A-Z][A-Z0-9_]*)\}")
CONNECTOR = re.compile(r"mcp__\w+", re.I)
RISK = re.compile(r"risk[\s_-]*score", re.I)
REMOVED = "[removed]"

# A backstop, not a guarantee: it knows the common shapes of a secret, so the agent still reads what it logs.
SECRETS = [
    ("a bearer token", re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]{16,}=*")),
    ("a JSON web token", re.compile(r"\beyJ[\w-]{8,}\.[\w-]{8,}(\.[\w-]*)?")),
    ("a private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----(.*?-----END [A-Z ]*PRIVATE KEY-----)?", re.S)),
    ("an access key", re.compile(r"\b(?:(?:AKIA|ASIA)[0-9A-Z]{16}|gh[pousr]_\w{20,}|xox[abprs]-[\w-]{10,})\b")),
    ("a client secret", re.compile(r"(?<![\w~.-])[\w~.-]{3}\dQ~[\w~.-]{31,34}|\bclient_secret=[^&\s\"']{6,}")),
    ("a signed URL", re.compile(r"[?&]sig=[\w%+/=-]{16,}")),
]
_KEYS = (r"secret[ _-]?(?:text|value|hint)|hint|client[ _-]?secret|secret|password|passwd|pwd|api[ _-]?key|"
         r"(?:access|refresh|session|id)[ _-]?token|authorization|private[ _-]?key")
SECRET_KEY = re.compile(rf"(?:.*\.)?(?:{_KEYS})", re.I)
# The same names inside text, as (what introduces the value)(the value): "name":"value", name=value, and name: value for
# the names that are never ordinary prose ("Password: Correct password" is how a sign-in row reads). Not run on
# queries, where `password = countif(...)` is ordinary KQL.
SECRET_PAIRS = [re.compile(p, re.I) for p in (
    rf"""(\\*["'](?:{_KEYS})\\*["']\s*:\s*\\*["'])(?!\[removed\])([^"'\\]+)""",
    rf"""((?<![A-Za-z])(?!hint)(?:{_KEYS})\s*=\s*["']?)(?!\[removed\])([^\s"'\\,;&]{{4,}})""",
    r"""(\b(?:secret[ _-]?(?:text|value|hint)|client[ _-]?secret|api[ _-]?key)\s*:\s*["']?)(?!\[removed\])((?=\S*\d)[^\s"'\\,;]{3,})""",
)]


def ref_list(ids):
    """A `ref` / `replaces` value as a list; None when it is not a list of strings (or one string)."""
    if ids in (None, "", []):
        return []
    ids = [ids] if isinstance(ids, str) else ids
    return ids if isinstance(ids, list) and all(isinstance(i, str) for i in ids) else None


def refs(closure):
    """Every row of a closure that can carry a `ref`: (where, the row, whether a missing ref is worth a warning)."""
    for block, items, wanted in (("timeline", "rows", True), ("entry", "steps", True),
                                 ("grounds", "items", False), ("negatives", "items", False)):
        for i, row in enumerate((closure.get(block) or {}).get(items) or [], 1):
            yield f"{block}.{items}[{i}]", row, wanted


def secret_in(text, is_query=False):
    for name, pat in SECRETS:
        if pat.search(text):
            return name
    if not is_query and any(p.search(text) for p in SECRET_PAIRS):
        return "a credential value"
    return None


def scrub(value, dropped):
    """A copied data row without what may not be shown: secrets become [removed], risk scores go."""
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if RISK.search(str(k)):
                dropped.add(f"{k} (risk score)")
            elif SECRET_KEY.fullmatch(str(k)) and v not in (None, "", REMOVED):
                dropped.add(f"{k} (secret)")
                out[k] = REMOVED
            else:
                out[k] = scrub(v, dropped)
        return out
    if isinstance(value, list):
        return [scrub(v, dropped) for v in value]
    if isinstance(value, str):
        text = value
        for _, pat in SECRETS:
            text = pat.sub(REMOVED, text)
        for pat in SECRET_PAIRS:
            text = pat.sub(lambda m: m.group(1) + REMOVED, text)
        if text != value:
            dropped.add("a secret inside a text value")
        return text
    return value


def problems(entries, closure=None):
    """(errors, warnings) for a log, and for the refs of the closure it backs. The renderer runs this too."""
    errors, warnings = [], []
    if not isinstance(entries, list) or not entries:
        return ["the appendix has no entries"], warnings
    seen = {}
    for n, e in enumerate(entries, 1):
        if not isinstance(e, dict):
            errors.append(f"entry {n} is not an object")
            continue
        name = str(e.get("id") or f"entry {n}")
        bad = errors.append
        for k in REQUIRED:
            if not str(e.get(k) or "").strip():
                bad(f"{name}: no {k}")
        for k in sorted(set(e) - set(FIELDS)):
            bad(f"{name}: unknown field {k!r}")
        if e.get("id"):
            if not ID.fullmatch(str(e["id"])):
                bad(f"{name}: an ID is A and a number (A1, A2 ...)")
            if e["id"] in seen:
                bad(f"{name}: the ID is used twice")
            seen[e["id"]] = e
        if e.get("status") and e["status"] not in STATUSES:
            bad(f"{name}: status must be one of {', '.join(STATUSES)}")
        if e.get("time") and not TIME.fullmatch(str(e["time"])):
            bad(f"{name}: time must be UTC, like 2026-09-22T14:03:11Z")
        if not e.get("time") and not e.get("backfilled"):
            bad(f"{name}: no time (only a backfilled call may lack one)")
        if not str(e.get("query") or "").strip() and not e.get("query_note"):
            bad(f"{name}: no query, and no query_note saying why")
        for k in WORDS + ("method", "table", "query"):
            text = str(e.get(k) or "")
            if CONNECTOR.search(text):
                bad(f"{name}: {k} names the connector ({CONNECTOR.search(text).group(0)[:12]}...); write the tool's own name")
            if secret_in(text, k == "query"):
                bad(f"{name}: {k} contains {secret_in(text, k == 'query')}; replace the value with {REMOVED}")
            if k in WORDS and RISK.search(text):
                bad(f"{name}: {k} mentions a risk score; the report never shows one")
        try:
            sent = json.loads(e.get("query") or "null")
        except (TypeError, ValueError):
            sent = None
        if isinstance(sent, dict) and "account" in sent:
            bad(f"{name}: query carries the account argument; leave it out")
        rec = e.get("record")
        if rec:
            if not isinstance(rec, list) or not all(isinstance(r, dict) for r in rec):
                bad(f"{name}: record must be a list of objects")
            else:
                dropped = set()
                scrub(rec, dropped)
                if dropped:
                    bad(f"{name}: record contains {', '.join(sorted(dropped))}")
                if CONNECTOR.search(json.dumps(rec)):
                    bad(f"{name}: record names the connector")
                if RISK.search(json.dumps(scrub(rec, set()))):
                    bad(f"{name}: a record value mentions a risk score; leave that field out")
                if len(rec) > 10:
                    warnings.append(f"{name}: record has {len(rec)} rows; keep the ones behind the finding")
    for name, e in seen.items():
        by = e.get("replaced_by")
        if by and (not isinstance(by, str) or by not in seen or by == name):
            errors.append(f"{name}: replaced_by {by} is not another entry in the log")
    numbers = {int(i[1:]) for i in seen if ID.fullmatch(str(i))}
    gaps = sorted(set(range(1, max(numbers, default=0) + 1)) - numbers)
    if gaps:
        warnings.append(f"no entry {', '.join(f'A{g}' for g in gaps)}: IDs are never removed or renumbered")

    if closure is not None:
        cited = {}
        for where, row, wanted in refs(closure):
            ids = ref_list(row.get("ref"))
            if ids is None:
                errors.append(f"{where}: ref must be a list of entry IDs")
                continue
            if not ids and wanted:
                warnings.append(f"{where}: no ref to the call behind it")
            for i in ids:
                if i not in seen:
                    errors.append(f"{where}: ref {i} is not in the appendix")
                else:
                    cited.setdefault(i, where)
        for i, where in cited.items():
            if seen[i].get("status") == "failed":
                warnings.append(f"{where}: rests on {i}, a call that failed")
            if not seen[i].get("led_to"):
                warnings.append(f"{i}: cited by {where} but has no led_to")
    return errors, warnings


def report(errors, warnings, stop="not written"):
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    if errors:
        sys.exit("\n".join(f"error: {e}" for e in errors) + f"\n{len(errors)} error(s); {stop}")


# -- reading ---------------------------------------------------------------

def read_objects(text):
    """JSON objects one after another, or arrays of them."""
    out, i, dec = [], 0, json.JSONDecoder()
    while True:
        while i < len(text) and text[i].isspace():
            i += 1
        if i >= len(text):
            break
        try:
            v, i = dec.raw_decode(text, i)
        except ValueError as exc:
            sys.exit(f"error: stdin is not JSON after {len(out)} object(s): {exc}\nnothing written")
        out.extend(v if isinstance(v, list) else [v])
    if not out or not all(isinstance(o, dict) for o in out):
        sys.exit("error: expected JSON objects on stdin; nothing written")
    return out


def load_log(path, missing_ok=False):
    if missing_ok and not os.path.exists(path):
        return []
    entries = []
    try:
        with open(path, encoding="utf-8") as fh:
            for n, line in enumerate(fh, 1):
                if line.strip():
                    entries.append(json.loads(line))
    except OSError as exc:
        sys.exit(f"error: {exc}")
    except ValueError as exc:
        sys.exit(f"error: {path} line {n} is not JSON ({exc})")
    return entries


def write_text(path, text):
    """Replace the file in one step, so an interrupted write never leaves half a log."""
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def save_log(path, entries):
    write_text(path, "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries))


def expand(name, values):
    """A bundled query as it was run: placeholders filled in, comment lines left out."""
    stem = str(name)[:-4] if str(name).endswith(".kql") else str(name)
    found = next((d / f"{stem}.kql" for d in QUERY_DIRS if re.fullmatch(r"[\w-]+", stem) and (d / f"{stem}.kql").is_file()), None)
    if not found:
        raise ValueError(f"no bundled query {name!r}")
    if not isinstance(values, dict):
        raise ValueError("vars must be an object, {\"USER\": \"...\"}")
    code = "\n".join(ln.rstrip() for ln in found.read_text(encoding="utf-8").splitlines()
                     if ln.strip() and not ln.lstrip().startswith("//"))
    names = set(PLACEHOLDER.findall(code))
    if names != set(values):
        parts = [f"missing {', '.join(sorted(names - set(values)))}"] if names - set(values) else []
        parts += [f"not in the query: {', '.join(sorted(set(values) - names))}"] if set(values) - names else []
        raise ValueError(f"{stem}.kql placeholders: {'; '.join(parts)}")
    return stem, PLACEHOLDER.sub(lambda m: str(values[m.group(1)]), code)


def query_text(q):
    """KQL as given; a tool's JSON arguments one per line, without the account."""
    if isinstance(q, str) and q.lstrip().startswith("{"):
        try:
            q = json.loads(q)
        except ValueError:
            return q
    if isinstance(q, dict):
        args = [f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in q.items() if k != "account"]
        return "{\n" + ",\n".join(args) + "\n}" if args else "{}"
    return q


def load_rows(path):
    """Rows of a saved result: a list of objects, one object, `documents`, or the datalake's Tables shape."""
    with open(path, encoding="utf-8") as fh:
        body = json.load(fh)
    if isinstance(body, dict):
        data = body.get("data") if isinstance(body.get("data"), (dict, list)) else body
        if isinstance(data, dict) and data.get("Tables"):
            t = data["Tables"][0]
            cols = [c["ColumnName"] for c in t["Columns"]]
            body = [dict(zip(cols, r)) for r in t["Rows"]]
        elif isinstance(data, dict) and isinstance(data.get("documents"), list):
            body = data["documents"]
        else:
            body = data
    rows = body if isinstance(body, list) else [body]
    out = []
    for r in rows:                       # the datalake returns the same event more than once
        if r not in out:
            out.append(r)
    return out


# -- commands --------------------------------------------------------------

def cmd_add(a):
    entries = load_log(a.log, missing_ok=True)
    number = max([int(e["id"][1:]) for e in entries] + [0])
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    errors, added, replaced = [], [], []
    for n, given in enumerate(read_objects(sys.stdin.read()), 1):
        number += 1
        e = {"id": f"A{number}", **{k: v for k, v in given.items() if k not in ADD_ONLY}}
        if "id" in given:
            errors.append(f"entry {n}: leave the ID out, the script assigns it")
        if sum(1 for k in ("query", "query_file", "bundled") if given.get(k)) > 1:
            errors.append(f"entry {n}: give one of query, query_file or bundled")
        if given.get("time") == "unknown":
            e["time"] = ""
        elif not given.get("time"):
            e["time"] = "" if given.get("backfilled") else now
        e["method"] = re.sub(r"^mcp__\w+?__", "", str(given.get("method") or ""))
        try:
            if given.get("bundled"):
                e["bundled"], e["query"] = expand(given["bundled"], given.get("vars") or {})
            elif given.get("query_file"):
                e["query"] = query_text(Path(given["query_file"]).read_text(encoding="utf-8").strip("\n"))
            else:
                e["query"] = query_text(given.get("query", ""))
        except (OSError, ValueError) as exc:
            errors.append(f"entry {n}: {exc}")
            e.setdefault("query", "-")
        added.append(e)
        replaced += [(i, e["id"]) for i in ref_list(given.get("replaces")) or []]
    log = {e["id"]: e for e in entries + added}
    for old, new in replaced:
        if old in log:
            log[old]["replaced_by"] = new
        else:
            errors.append(f"{new}: replaces {old}, which is not in the log")
    more, _ = problems(entries + added)
    report(errors + more, [])
    save_log(a.log, entries + added)
    for e in added:
        print(" ".join(x for x in (e["id"], e["status"], e["method"], e.get("table"), e.get("bundled")) if x))


def cmd_link(a):
    entries = load_log(a.log)
    log = {e["id"]: e for e in entries}
    errors, notes, done = [], [], []
    for n, given in enumerate(read_objects(sys.stdin.read()), 1):
        e = log.get(given.get("id"))
        unknown = sorted(set(given) - set(LINK_FIELDS))
        if unknown or e is None:
            errors.append(f"link {n}: " + (f"unknown field {', '.join(unknown)}" if unknown else f"{given.get('id')} is not in the log"))
            continue
        for k in ("led_to", "replaced_by"):
            if k in given:
                e[k] = given[k]
        rows = given.get("record")
        if given.get("record_file"):
            try:
                rows = load_rows(given["record_file"])
            except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
                errors.append(f"{e['id']}: cannot read {given['record_file']}: {exc}")
                continue
        if rows is not None:
            rows = rows if isinstance(rows, list) else [rows]
            if not all(isinstance(r, dict) for r in rows):
                errors.append(f"{e['id']}: record must be an object or a list of objects")
                continue
            want = given.get("match") or {}
            rows = [r for r in rows if all(str(r.get(k)) == str(v) for k, v in want.items())]
            if not rows:
                errors.append(f"{e['id']}: no row matches {want}" if want else f"{e['id']}: the result has no rows")
                continue
            if given.get("fields"):
                lost = [f for f in given["fields"] if not any(f in r for r in rows)]
                if lost:
                    errors.append(f"{e['id']}: no such field in the row: {', '.join(lost)}")
                rows = [{f: r[f] for f in given["fields"] if f in r} for r in rows]
            dropped = set()
            e["record"] = scrub(rows, dropped)
            if dropped:
                notes.append(f"{e['id']}: taken out of the record: {', '.join(sorted(dropped))}")
        done.append(e["id"])
    more, warnings = problems(entries)
    report(errors + more, [w for w in warnings if w.split(":")[0] in done])
    save_log(a.log, entries)
    print("\n".join(notes + [f"linked {', '.join(done)}"]))


def load_closure(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as exc:
        sys.exit(f"error: {path}: {exc}")


def summary(entries):
    n = {s: sum(1 for e in entries if e["status"] == s) for s in STATUSES}
    return f"{len(entries)} calls: {n['ok']} ok, {n['empty']} empty, {n['failed']} failed; {sum(1 for e in entries if e.get('led_to'))} led to a finding"


def cmd_check(a):
    entries = load_log(a.log)
    report(*problems(entries, load_closure(a.closure) if a.closure else None), stop="fix them before the report")
    print(summary(entries))


def cmd_merge(a):
    entries, closure = load_log(a.log), load_closure(a.closure)
    report(*problems(entries, closure))
    old = closure.get("appendix")        # keep a title or intro the author wrote; the entries always come from the log
    closure["appendix"] = {**(old if isinstance(old, dict) else {}), "entries": entries}
    write_text(a.out or a.closure, json.dumps(closure, indent=2, ensure_ascii=False) + "\n")
    print(f"{a.out or a.closure}: {summary(entries)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn, args in (("add", cmd_add, ()), ("link", cmd_link, ()),
                           ("check", cmd_check, ("closure?",)), ("merge", cmd_merge, ("closure", "-o"))):
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
        p.add_argument("log")
        if "closure" in args:
            p.add_argument("closure")
        if "closure?" in args:
            p.add_argument("closure", nargs="?")
        if "-o" in args:
            p.add_argument("-o", "--out")
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
