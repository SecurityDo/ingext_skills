# The query log (only when `appendix` is on)

The report's appendix lists every search and lookup of the run: why it was run, the exact
query, what came back, and what it led to. It is only right if it is written **while the
investigation runs**. Rebuilding it afterwards is slow, and by then a missing timeline row or
a sentence stronger than its evidence is already in the report.

`scripts/call_log.py` keeps the log as one JSON line per call, in the working folder, next to
where `closure.json` will be. Use one log per incident (`<entity>-<date>-calls.jsonl`). It
holds tenant data, so never put it in this skill's folder or in a source repository.

## Log each call before making the next one

Right after a call returns, or right after a parallel batch, log it. `add` reads JSON objects
from stdin, so a batch is one command and a query needs no shell quoting:

```bash
python3 scripts/call_log.py add calls.jsonl <<'EOT'
{"action": "Log query", "method": "kql_search", "table": "AzureSigninLogs",
 "bundled": "ip_census", "vars": {"IPS": "\"203.0.113.44\""},
 "why": "Is the address shared or used by one account?",
 "result": "1 user, 1 event in 30 days.", "status": "ok"}
{"action": "Subject history", "method": "behavior_summary_search",
 "query": {"mustFilters": [{"field": "key", "terms": ["adele.vance@contoso.com"]}], "limit": 1},
 "why": "Earlier tickets on this account.", "result": "0 earlier tickets.", "status": "empty"}
EOT
```

It prints the ID each call got (`A1`, `A2` ...). IDs follow the order of the log and are never
changed. If anything in the batch is wrong, nothing is logged and the message says what to fix.

| Field | Rule |
|---|---|
| `action` | What it was, in plain words: "Ticket read", "Log query", "Control query". |
| `method` | The tool's own name (`kql_search`). The `mcp__...__` prefix is removed. |
| `table` | The table or index, when there is one. |
| `bundled` + `vars` | A bundled query: its file name and placeholder values. The script fills in the text, so don't write it out. It also finds the queries of `ingext-get-profile` and `ingext-log-analytics-evidence`. |
| `query` or `query_file` | Anything else, exactly as sent: KQL as a string, a tool's arguments as an object, or a file holding either. `account` is left out for you. |
| `query_note` | Instead of a query, when there is none to show. Say why. |
| `why` | The question this call was meant to answer. |
| `result` | One line with counts. Say "partial" when it hit a row cap or was truncated. |
| `status` | `ok`; `empty` (it ran and found nothing); `failed` (error, timeout, dropped call). |
| `replaces` | The ID of an earlier call this one retries or corrects. That entry then says "Replaced by". |
| `time` | UTC. Leave it out when you log straight after the call. |

**What to log.** Every call that reads the account, from Step 0 on, including the ones a
sub-skill makes: ticket and incident reads, summaries, searches, table and index listings,
directory records, rule reads and tests. Failed, empty and superseded calls count too. The
missing-workspace answer to `azure_logs_list_tables` is `empty`, because it answers the
question. Leave out `list_accounts` and `validate_kql`: neither reads the account.

**A call that went to the wrong account is not logged.** Handle it as the hard rule says: discard
the result and tell the user in chat. The appendix must not name another customer.

## Link a finding when you write it

When a result becomes a timeline row, an entry step, a ground or a negative, do both of these
in the same step:

1. Put the IDs on the row in `closure.json`: `"ref": ["A6", "A13"]`.
2. Say on the entry what it led to, and attach the data rows behind it:

```bash
python3 scripts/call_log.py link calls.jsonl <<'EOT'
{"id": "A6", "led_to": "The session moved to a second address 84 seconds later.",
 "record_file": "a6.json", "match": {"IPAddress": "198.51.100.23"},
 "fields": ["TimeGenerated", "IPAddress", "SessionId", "CorrelationId"]}
EOT
```

- `record_file` is the saved result. `match` picks the rows and `fields` the columns, so the
  record is copied and not retyped. When the result exists only in the conversation, give
  `record` as an object or a list of objects and copy the values character for character.
- Keep the record to the rows and columns the finding rests on.
- **Read `led_to` against the record before moving on.** If the row doesn't show it, weaken the
  sentence or run the check that would. "Not used in the last 30 days" is what a 30-day query
  can show; "never used" is not.
- A zero points at two entries: the search that found nothing, and its control.

## The fields in `closure.json`

These come on top of `assets/closure_schema.md`, and only when `appendix` is on: the renderer stops
on a `ref` without an `appendix`. `assets/examples/session_takeover_appendix_closure.json` is a
worked example, a confirmed account takeover with `entry`, `timeline` and `appendix`.

| Field | Req | Shape | Rule |
|---|---|---|---|
| `ref` on `timeline.rows[]`, `entry.steps[]`, `grounds.items[]`, `negatives.items[]` | – | string[] | Only with an `appendix`: the IDs of the log entries behind the row (`["A6", "A13"]`), shown under it as "Appendix: A6, A13". An ID that isn't in the appendix stops the render. A timeline row or entry step without a `ref` is a warning. |
| `appendix` | – | `{title?, intro?, entries[]}` | The query log, on its own page after Evidence. `scripts/call_log.py merge` writes `entries` from the log, so don't write them by hand. `intro` is a string or a list of paragraphs. The renderer counts the calls per method itself. `render_closure.py --no-appendix` leaves out the block and every `ref`. |

Each entry in `entries[]` is one call, in the order they were logged:

| Field | Req | Rule |
|---|---|---|
| `id` | ✓ | `A1`, `A2` ... Never reused or renumbered. |
| `time` | ✓ | UTC, `2026-09-29T13:05:02Z`. Empty only on a `backfilled` entry whose time isn't known. |
| `action`, `method`, `why`, `result` | ✓ | Plain words; the tool's own name without a connector; the question; one line with counts. |
| `table` | – | The table or index. |
| `query` | ✓ | The exact KQL, or the tool's arguments without `account`. When there is none to show, `query_note` says why. |
| `status` | ✓ | `ok`, `empty` or `failed`. `empty` shows "no rows", `failed` shows "failed". |
| `replaced_by` | – | The ID of the call that retried or corrected this one. |
| `led_to` | – | What the call showed that the report uses. An entry with it, or one a `ref` points to, is tagged "used in report". |
| `record` | – | A list of objects: the data rows behind `led_to`, copied from the result and cut to the fields that matter. |
| `bundled`, `backfilled` | – | The bundled query's file name; `true` when the entry was written down after the run. |

## What never goes in

- **Secrets.** No password, token, key, secret value or secret hint, even when the result
  contains one: write `[removed]`. The script takes the common forms out of a record and refuses
  them in your own text, but it doesn't know every form. Read what you log.
- **Risk scores.** The report never shows them. A query that names the `riskScore` field stays as it was run.
- **The connector or the account argument.** The same rule as for the rest of the report.

## Build it

```bash
python3 scripts/call_log.py merge calls.jsonl closure.json       # checks, then writes the appendix into closure.json
python3 scripts/render_closure.py closure.json -o <name>-closure-internal.html
python3 scripts/render_closure.py closure.json --no-appendix -o <name>-closure.html
```

`merge` and the renderer stop on a repeated ID, a `ref` to an entry that doesn't exist, a
secret, a risk score or a connector name. They warn about a timeline row or entry step without
a `ref`, a finding that rests on a failed call, and a cited entry with no `led_to`. Settle each
warning or say in chat why it stands. `call_log.py check calls.jsonl closure.json` runs the
same checks without writing. After a late change to the log, run `merge` again.

**Two copies, one JSON.** The appendix can name staff, or show a finding the customer hasn't been
told about. `--no-appendix` leaves out the appendix and every pointer to it; that is the copy for
the customer. Someone has to read the copy with the appendix through before it leaves the SOC.
Say so when you hand it over.

## Asked for late

If the appendix is requested partway or after the verdict, start the log then and backfill it
from the calls in the conversation or the saved results, oldest first. Add `"backfilled": true` to each.
The report says how many entries were written down afterwards.

- Give `time` only if you can see it. Otherwise leave it out, and the entry reads "time not recorded".
- Copy the query from the call itself. If you can't recover it exactly, don't rebuild it: leave
  `query` out and say so in `query_note` ("The exact text is no longer available; it counted
  sign-ins per address for this user").
- Then link the findings already written. This is where an unsupported one shows up: fix the report.

## Without Python or a working folder

- **No writable working folder:** keep the log in a temporary folder.
- **No Python:** the report can't be rendered here either (see Step 6), and nothing checks the log.
  Keep the same fields in your notes as you go, number the entries yourself, and put them under
  the verdict in chat as a list. Say that the entries weren't checked. Apply "What never goes in" by hand.
