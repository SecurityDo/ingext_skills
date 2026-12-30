# Closure JSON — field reference

`scripts/render_closure.py closure.json -o closure.html` renders this into the Tier 3
closure report. Worked examples in `assets/examples/`:

- `sendas_admin_closure.json`: a multi-day admin incident. It uses `base_rate`.
- `credential_policy_closure.json`: a single-event incident. It uses `timeline`.
- `session_takeover_appendix_closure.json`: a confirmed account takeover. It uses `entry`, `timeline` and `appendix`.

Inline markup in any text field: `**bold**`, `*italic*`, `` `code` ``. Everything else
is escaped.

| Field | Req | Shape | Rule |
|---|---|---|---|
| `eyebrow` | – | string | Defaults to `Incident closure · Tier 3 review`. Shown top right in the brandline. |
| `title` | ✓ | string | **What actually happened**, in plain words. It is not the rule name and not "Incident 1234". Examples: "SendAs grants by a tenant identity administrator", "A passkey campaign switched on by Microsoft". |
| `lede` | ✓ | string | One paragraph with three parts: what escalated it, how many grounds were cited, and how many survived testing. |
| `verdict.outcome` | ✓ | `benign` \| `escalate` \| `confirmed` | Sets the card label and colour when there is no `disposition`. |
| `verdict.disposition` | – | `closed` \| `closed_suggested_action` \| `closed_per_note` \| `closed_verify` \| `escalate_confirm` \| `escalate_contain` \| `confirmed` | The decision, when the run reports one (the agent portal's fixed set): it labels and colours the card instead of the outcome, so `closed_verify` on an `escalate` outcome reads "Closed: verify". The same value goes to `report_incident_verdict`'s `disposition`. |
| `verdict.severity` | – | `info` \| `low` \| `medium` \| `high` \| `critical` | With `disposition`: shown after it ("Closed: verify · Low"). The same value as `report_incident_verdict`'s `severity`. |
| `verdict.text` | ✓ | string | Two sentences at most. Give the verdict, then the action. |
| `verdict.actionable` | – | bool | Whether the customer has to do something now, whatever the outcome (Step 5). Shown on the verdict card. Set it on every closure; leaving it out is "not said". |
| `verdict.customer_action` | – | string | When `actionable`: the one thing the customer should do, in a sentence. The same text goes to `report_incident_verdict`'s `customer_action`. |
| `verdict.impact` | – | string or `{label, text}` | The impact if the verdict is wrong or if nothing is done: what the account, mailbox or endpoint is exposed to, in one or two sentences. Shown on the left of the row under the verdict text. `label` defaults to "Impact"; use a conditional label when it depends on an answer ("Impact if travel is denied"). |
| `verdict.respond` | – | `{headline, note}` or string | The response at a glance, shown on the right of that row: `headline` is two to four words in the state colour ("No action this ticket", "Same business day"), `note` one short line under it. Without `impact` or `respond` the row is left out. |
| `meta[]` | ✓ | `{label, value, sub?}` | Always include subject, tenant and window. **No risk scores** (the report never shows them: a `riskScore` entry is dropped). `sub` is an optional muted second line under the value (a name and job title under an address). `Tenant` is the account's **display name**, as the caller gave it or as the interactive `list_accounts` confirmation returned it (e.g. `Contoso Ltd`), never the connector and never `connector : account`. Add incident days or incident time, the AI-assist verdict when one exists, and rules if useful. Keep it to 6–7 entries. |
| `grounds.items[]` | ✓ | `{claim, finding}` | `claim` is quoted **verbatim** from the AI-assist workflow. When there is no AI-assist verdict, write the grounds the summary raises. `finding` names the index each number came from and puts counts in bold. |
| `grounds.title` / `.intro` | – | string | The title defaults to "N grounds for escalation, tested". |
| `entry` | – | `{title, state, body, steps[{time, event}], why_it_worked, missing}` | **How the attacker got in**, on a confirmed or escalated account compromise only; leave it out otherwise. `title` is the finding ("A phishing proxy relayed the 06:52 sign-in and its session was replayed from a hosting network"). `state` is `established` (the rows show the entry), `likely` or `not_established`. `steps` are the raw-log rows of the entry, in order. `why_it_worked` names the control that did not stop it (no MFA, a relay that captures the session after MFA, a legacy protocol, a consent grant). `missing` says which source would settle an entry that is not established. It explains; it never sets the verdict. Rendered after the recommendation, before the grounds. |
| `timeline` | – | `{title, intro, rows[{time, actor, event, highlight}], callout}` | Use for single-event or single-transaction incidents. Rendered as a vertical timeline (time in UTC, a dot on a line, then actor and event); `highlight` rows get a red dot and a "rule fired" tag. `callout` is `{title, body}`, or a string for a body without a heading. Times come from the **raw audit log**, never from summary `from`/`to`. Set `highlight` on the rows the rule fired on. |
| `base_rate` | – | `{title, intro, caption, columns[], rows[[…]]}` | The Step 2 census **within this one account**: one row per rule, with the number of distinct entities and the highest scorer. Never another tenant's numbers. |
| `negatives.items[]` | ✓ | `{title, body}` | One item per negative from the Step 3 workflow. Each `body` gives the zero **and its control**, meaning the count of the same operation elsewhere on the tenant. |
| `negatives.callouts[]` | – | `{title, body}` | Use one callout for each red herring the ticket raised, such as an "ISP discrepancy" or "impossible travel". |
| `callouts[]` | – | `{title, body}` | Standalone callouts rendered before the Recommendation section. |
| `response` | – | `{intro?, todo_intro?, done[{when?, actor?, text, state?, icon?}]}` | The **Response** section: with the `recommendation` bullets first, under "Recommended actions", then what has already been done. Rows: `when` is a date or time, `actor` is who or what ("Helpdesk", "Analyst", "Tier 3 review", "Containment"), `text` is what happened. `state` is `done` (default), `not_done` (a control that was **not applied**; shows "Not done" in place of the date) or `not_checked` (the run could not read it; shows "Not checked"). `icon` is one of `lock`, `sun`, `check`, `help`, `search`, `mail`, `sliders`, `info`, `eye`, `alert`, `x`, `arrow`; the default follows the state. Without `response` (or with no `done` rows) the section is just "Recommendation". `todo_intro` is one line under "Still to do". |
| `recommendation` | ✓ | string, string[] or `[{text, label?, kind?, main?}]` | Shown as **icon bullets, the main text of each in bold**. Write one bullet per action, the most important first. `text` is the bullet; its first sentence is highlighted unless you mark your own with `**…**` or give `main`. `kind` picks the icon and colour: `close` (check, green), `contain` (lock, red), `confirm` (envelope, blue), `change` (sun, amber), `tune` (sliders, amber), `monitor` (eye), `info`; without it the kind is read from the wording. `label` is a short mono-caps tag above the bullet ("Close · benign", "If the answer is no · contain", "Tuning · for the rule maintainer"). Keep gaps found along the way (collection or ingestion problems) in their own bullet, separate from the verdict. |
| `ref` on `timeline.rows[]`, `entry.steps[]`, `grounds.items[]`, `negatives.items[]` | – | string[] | Only with an `appendix`: the IDs of the log entries behind the row (`["A6", "A13"]`), shown under it as "Appendix: A6, A13". An ID that isn't in the appendix stops the render. A timeline row or entry step without a `ref` is a warning. |
| `appendix` | – | `{title?, intro?, entries[]}` | The query log, on its own page after Evidence. `scripts/call_log.py merge` writes `entries` from the log, so don't write them by hand. `intro` is a string or a list of paragraphs. The renderer counts the calls per method itself. `render_closure.py --no-appendix` leaves out the block and every `ref`. |
| `footer.date` | ✓ | string | The review date. |
| `footer.evidence` | ✓ | string | Every index or API consulted, each with its row or hit count, ending with the data-boundary line "All findings: <tenant display name> only." |

## Appendix entries

One per call, in the order they were logged. `references/query_log.md` says how to log them.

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

## Section titles are findings, not labels

This rule applies to `base_rate.title`, `timeline.title` and
`grounds.title`.

- **Good:** "The score does not follow the activity", "She is not an outlier among her
  peers", "The trigger was Microsoft, not an admin".
- **Bad:** "Risk score analysis", "Peer comparison", "Timeline".

If a section's evidence does not support a one-line claim, leave the section out.
Do not fill it with a neutral label.
