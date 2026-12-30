---
name: incident-investigation
version: 1.7.0
description: >-
  Investigate an escalated Fluency/Ingext behavior incident and close it with a verdict and
  evidence. Use whenever the user hands over a behavior incident or ticket id, an AI-assist
  ticket, an alert or risk score and asks what it really is — "investigate this incident",
  "triage this ticket", "is this a true positive", "the AI assist says actionable, check it",
  "why did this user score 3600", "should we escalate this alert". Pulls the ticket and the
  AI-assist verdict, profiles the subject, measures the in-tenant base rate for the rule that
  fired, then runs the workflow for the incident type (Office365 and stolen sessions, Teams
  helpdesk attacks, Okta, SentinelOne, Google; each proves what did NOT happen)
  and re-derives every number against the timestamp, duplicate-row and GeoIP traps that
  manufacture findings, reading the customer's Log Analytics workspace
  if any. Ends in a closure (benign, escalate or confirmed) with tuning, and an HTML
  closure report on request. Queries only the incident's own tenant account.
---

# Investigate a behavior incident

An incident is a score, and a score is a hypothesis. This skill is the procedure for
testing it.

The failure mode is not missing a compromise — it is confirming one that is not there.
A high-severity rule plus a first-seen ML boost plus an unfamiliar IP reads like an
account takeover, and every one of those three can be the ordinary operation of the
tenant. The checks below are ordered so the cheapest disqualifier runs first: the
base rate has closed more tickets here than everything after it combined.

**Never write a verdict from the summary alone.** The behavior summary tells you what
fired, never whether it matters.

**One family fails the other way: fake IT helpdesk attacks.** Mail bombing, an outside
"IT" contact on Teams, a Teams link opened on a device, hands-on-keyboard activity after
such a contact. The attacker works through the employee's own computer during a call,
so the employee's sign-ins, MFA and mailbox all stay normal — the picture this skill
otherwise reads as benign. Real intrusions of this kind were closed as "False Positive —
incorrect alert logic" on clean sign-ins. For these tickets the workflow is
`references/workflows/helpdesk.md`, and its H0 sets the burden: engagement on the call
and what ran on the device decide the verdict, never the sign-in history.

## Hard rule — one incident, one account

**Every call in this investigation targets the incident's own tenant account and no
other.** An MSSP grid connector exposes many customers behind one endpoint, and every
tool takes an `account` argument. That makes a cross-tenant query one keystroke away —
and querying another customer's data to "compare" or "get a base rate" is a
data-segregation breach, however useful the comparison looks. It is never part of this
procedure.

- **Lock the account in step 0 and never change it.** Write it down as `ACCOUNT=<name>`
  and pass exactly that value to every tool call.
- **Don't list the connector's accounts when the caller already verified yours.**
  `list_accounts` returns every other customer on the connector, and the run's trace
  can end up in front of this account's own users. An automated run (the Agent Portal)
  says the account is verified and blocks the call; never try to work around that.
  Only when a person typed the name, in an interactive run, call `list_accounts`
  once to confirm it exists, and use nothing else from the list.
- **If the requested account is not found, do not investigate at all.** When
  that confirmation has no entry matching the account the user asked for, stop
  before any other call. Do not guess a close match, do not try other
  connectors or accounts to locate it, and do not run any search, query or rule call.
  Tell the user the account was not found on that connector and ask them to confirm
  the name or connector.
- **"Base rate", "census", "fleet", "campaign", "how common is this" all mean
  *within this account*.** Other entities in the same tenant, never other tenants.
- **No exceptions for research value.** Not to check whether a vendor rollout hit
  other customers, not to validate a rule, not to compare scores, not "just a count".
  If a verdict would genuinely benefit from cross-tenant context, **stop and ask the
  user** — say what you would query and why — and proceed only on an explicit yes
  naming the accounts. A request that names one account is not permission for others.
- **Other connectors count too.** If the session has several MCP connectors
  (`mcp__<Connector>__*`), use only the one the user named. Same tool name on a
  different connector is a different provider's data.
- **Before every call, check the `account` argument equals `ACCOUNT`.** If a call went
  to the wrong account, stop, discard its result entirely (do not cite it, summarise it
  or let it shape the verdict), and tell the user plainly which account was queried and
  what was run.
- **The closure states the boundary.** End the write-up with one line naming the
  connector and account every finding came from.

## Non-negotiables — everything else is guidance

This skill is guidance for an investigator, not a script. The steps, the workflows, the
bundled queries and the example calls are what settled past tickets and a sensible
order to work in; add checks or reorder them when the evidence points elsewhere. Skip a
check only when it cannot apply to this ticket, and say in the closure which and why.
Accuracy comes before speed and cost. Only these rules do not
bend:

1. **One incident, one account** — every call on `ACCOUNT` only (the hard rule above).
2. **No zero without a control** — a negative is reported next to a search that shows
   the same query can return something; otherwise it is a gap, not a pass.
3. **Raw time, never bucket labels** — event times come from the raw index, not the
   summary's `from` / `to` (step 4).
4. **Bundled queries are run, not replaced** — when the workflow for the incident's type
   names a bundled query, run it unmodified and read its whole output before writing your
   own (see "Assets"). Your own queries add coverage; they never stand in for a bundled
   one, and never with a narrower time window, a `take` / `limit`, or another table. A
   check that could not run, or came back truncated, is a gap in the closure, never a
   negative.
5. **Quote before testing** — the ticket's claims are quoted verbatim before they are
   judged, and every number in the closure is one measured in this run.
6. **No customer identifiers in skill files** — examples use placeholders (`contoso`).
7. **Every query is bounded** — at most the last **30 days** and **1,000 rows**, raw rows
   deduplicated in the query, before anything reaches you. The bundled queries already
   are; your own must be too (see "Bounded queries"). A result that hit a bound is
   partial: say so, and narrow the window rather than widen it. A query not scoped to the
   subject (tenant-wide, a prefix, a user-agent pattern) returns counts, never raw rows.

## Depends on

| Sub-skill | Used in | For |
|---|---|---|
| **`ingext-get-profile`** | step 1 | what the subject (and any target account, group or device) IS: identity system, admin flags, directory roles, MFA state, status, group type; for a host — OS, last user, join/compliance state, EDR coverage and health, threat and exposure level |
| **`ingext-log-analytics-evidence`** | step 0, then steps 3–4 — **only on an account with an AzureLogAnalytics integration** | the workspace versions of the sign-in, session, Graph, containment, endpoint-trigger, logon and Azure-change checks, with their nine `la_*` queries |

**`ingext-log-analytics-evidence` is needed only when step 0 finds a workspace**, which
few accounts have. If it is found but the sub-skill is not installed, say so, offer to
fetch `cowork/ingext-log-analytics-evidence.skill` from the `SecurityDo/ingext_skills`
repo, and carry on with the datalake — but every check the workspace would have answered
is a **gap** in the closure ("not verified — the account's Log Analytics workspace was
not read"), never a datalake negative.

Invoke `ingext-get-profile` rather than re-implementing its lookups here. **If it is not installed,
improvise the profile** with whatever the tenant offers — `list_data_tables` for the
inventories, a direct query on the entity, `get_azure_user_record` for a Microsoft 365
user, the endpoint agent's live record or `asset_search` for a device — and carry on.
Label the profile *improvised — ingext-get-profile not installed* in the closure, record
what it could not establish as gaps, and offer to fetch `cowork/ingext-get-profile.skill`
from the `SecurityDo/ingext_skills` repo. The non-negotiables still apply: an empty
inventory lookup is a gap until something shows the table is readable.

## Required inputs

| Argument | Meaning | Example |
|---|---|---|
| target | the connector **and** the single tenant account — the only account this run may touch | `Develop` / `contoso` |
| ticket **or** entity | a behavior-summary id (step 1, case 1) or the key the incident is on — username, asset or IP (case 2) | `asset_corp-ws101_20260924`, `user@corp.com` |
| window | epoch ms; default the last 30 days | `--from 1787246734000` |
| appendix (optional) | `off` (the default) or `on`: the report ends with every search and lookup of the run, its exact query, and what it led to | "with an appendix", "show your queries", "log every search" |

If the target account or connector is missing or ambiguous, ask — never pick one, and
never fan out across accounts to find where the entity lives. If neither a ticket id nor an entity is given,
ask for it. If the window is missing, use 30 days — shorter windows hide the baseline the whole procedure is measured against. Never use more than 30 days.

**Settle `appendix` before the first call.** It is on only when the user asks for it, in words like
those in the table; otherwise leave it off and don't ask. Asking for it also asks for the Step 6
report. When it is on, read `references/query_log.md` now and follow it through every step:

- **log each call right after it returns** (or right after a parallel batch) and before the next one,
  from Step 0 on, including failed and empty calls and the calls a sub-skill makes;
- **link each finding when you write it**: `ref` on the report row, `led_to` and `record` on the
  log entry.

If it is asked for partway or afterwards, that file says how to backfill. When it is off, none of
this applies.

## Step 0 — Point at the right tenant, and prove it

**Prefer the MCP tools.** The platform exposes this investigation as MCP tools on
every tenant's `/mcp` endpoint, and on the provider's grid server. They remove the
whole class of targeting bug described below, return structured JSON instead of a
parsed log, and need no binary installed.

| Need | MCP tool | Replaces |
|---|---|---|
| The incident rows | `behavior_summary_search` | `eventwatch search_summary` |
| The events behind one | `behavior_event_search` | — |
| Query the datalake | `kql_search`, `validate_kql` | `ingext kql` |
| Raw documents | `lake_search` | `ingext datalake search` |
| Which indexes exist | `lake_search_list_index`, `list_data_tables` | `datalake list-index` |
| Who the subject IS | the **`ingext-get-profile`** skill (`list_data_tables` → `kql_search` → `get_azure_user_record`) | — |
| Read a rule | `eventwatch_rule_list`, `eventwatch_rule_get` | `eventwatch rule_list/rule_get` |
| Test a rule | `eventwatch_rule_test` | `eventwatch rule_test` |
| The customer's own Log Analytics workspace | `azure_logs_list_tables`, `azure_logs_get_schema`, `azure_logs_validate`, `azure_logs_search` | — |

**Targeting is per call, so there is nothing to restore — but everything to check.**
On a tenant's own endpoint the account *is* the endpoint. On the grid server every
tool takes an `account` argument. Set `ACCOUNT` and pass that one value to every call
for the rest of the run (see "Hard rule — one incident, one account").

- **The caller verified the account** (an automated run says so, and passes the
  tenant's display name): use it as given. Do **not** call `list_accounts`.
- **A person typed the name** (interactive): call `list_accounts` once to confirm the
  exact name — if it is not in the list, stop here and run nothing (see the hard rule).
  The list shows you the other customers on the connector; it is for confirming a
  name, not a menu of tenants to query, and nothing else from it goes in the report.

### Find every source, including the customer's Log Analytics workspace

An account can carry its Microsoft data in two places: the datalake (`list_data_tables`,
`lake_search_list_index`) and, on a few accounts, the customer's own **Azure Log
Analytics** workspace, reached through an `AzureLogAnalytics` integration and the
`azure_logs_*` tools. `list_data_tables` does **not** list the workspace, so an
investigation that only reads the datalake never learns it is there. Ask once, on every
account and for every incident type:

```json
azure_logs_list_tables { "filter": "signin" }
```

- **An error saying no AzureLogAnalytics integration is configured** — the usual answer:
  the datalake is the only source. Say so once in the closure and carry on; nothing
  else in this skill changes.
- **A listing** — the workspace exists, and **where it has a table, it is the source for
  that question**; the datalake copy is partial. In the case that taught this, the
  datalake held 9 of the subject's ~20 sign-ins in the hour that mattered, and the
  session capture, the attacker's Graph requests and the on-prem password reset were in
  the workspace only. On an endpoint ticket the datalake holds the Defender *alert*, the
  workspace what the device *did*. Run **`ingext-log-analytics-evidence`** (see "Depends
  on") for every check it covers: the Office365 and generic workflows name the points
  where it takes over.

### If you must use the CLI

`ingext` takes its target from the active profile **only**. The `--cluster` and
`-n/--namespace` flags are accepted and ignored; if you rely on them you will read
another tenant and never be told.

```bash
ingext config list | grep -i <tenant>        # a provider:tenant name is not the profile name
ingext config use <cluster>:acc-<tenant>     # e.g. msp1:contoso -> useast1:acc-contoso
```

**`ingext config use` is a global mutation, not a session-local one.**
`~/.ingext/config.yaml` is shared by every session on the machine, so switching
tenants changes the target for anyone else working at the same time — and *their*
switch changes yours, mid-run, with nothing in the output to say so.

So do not prove the tenant with `config view`. Prove it **per call** and assert it:

```bash
python3 scripts/ingext_json.py kql out.json query.kql --expect <tenant>
python3 scripts/ingext_json.py run summary.json --expect <tenant> -- eventwatch …
```

Both print the site that actually answered and exit non-zero on a mismatch. This
beats reading `config view` before and after, because a flip and flip-back inside
one call passes both reads while the call itself went elsewhere.

**Spend the attribution effort where it buys something.** Datalake reads are
self-attributing: a query that lands on the wrong cluster returns *nothing* rather
than something plausible. The dangerous calls are the **server-side evaluations** —
`eventwatch rule_test`, `processor test` — which execute on whatever profile is
current and return a confident answer with nothing in it naming the cluster.

Attribute those with `-l info`, **not `-l debug`**:

```bash
ingext -l info eventwatch rule_test --content @rule.json --event ev.json 2>&1 \
  | grep -a siteURL
```

**`-l debug` dumps the `Authorization: Bearer` header** into whatever captures the
output. `siteURL` is logged at INFO, so attribution never needs debug.

Two CLI quirks that cost time: `rule_get` writes its JSON to **stderr**, so
`> rule.json` yields an empty file — capture with `2>`. And an unknown
`--gridaccount` name does not error, it silently serves the manager account.

Restore the profile when you finish, and say which tenant you left it on.

## Step 1 — Pull the summary and the AI-assist verdict

Two ways in, depending on what the user handed you. Decide which **before** the first
call — they use different search mechanisms, and mixing them up is how a ticket lookup
returns most of the tenant.

### Case 1 — a ticket id was given

A behavior-summary id is `<keyType>_<key>_<YYYYMMDD>`, e.g.
`asset_corp-ws101_20260924` or `username_adele.vance@contoso.com_20260924`. Fetch
exactly that document with a free-text `id:` query:

```json
behavior_summary_search {
  "searchStr": "id:\"username_adele.vance@contoso.com_20260924\"",
  "rangeFrom": <ms>, "rangeTo": <ms>, "limit": 1
}
```

- **Always double-quote the id.** An id with an email in it is split on `@` and `.`
  if left bare; a quoted id works for every key type, so quote it every time.
- **Expect `total: 1`.** Zero means the id is wrong or the window does not cover it —
  the window filters on `from`, so it must include the date in the id. Widen the
  window to that day before concluding the ticket does not exist.
- The document's `key` and `keyType` are the entity for the rest of the procedure;
  read them from the result, not by re-parsing the id.
- A case-1 fetch returns exactly one document and nothing about the entity's other
  tickets — run the **subject history** call below next. It is not optional.

### Case 2 — only an entity was given

`adele.vance@contoso.com`, `corp-ws101`: there is no single ticket yet, so list the
entity's tickets by **term-filtering the `key` field**, sorted newest first — the one
document returned is the **latest ticket**, and the facets carry the rest:

```json
behavior_summary_search {
  "mustFilters": [
    { "field": "key",      "terms": ["<key, lower-cased>"] },
    { "field": "incident", "terms": ["true"] }
  ],
  "rangeFrom": <ms>, "rangeTo": <ms>,
  "sortField": "to", "sortOrder": "desc", "limit": 1,
  "facets": ["id", "dayIndex", "behaviorRules", "status", "classification"],
  "facetSize": 50
}
```

- **Lower-case the key.** `key` is stored lower-case and the filter is an exact term
  match: `CORP-WS101` returns 0, `corp-ws101` returns the ticket. The raw events
  spell the same host `CORP-WS101` and the same user in mixed case, so never copy
  the case from an event.
- **Do not use `searchStr` for an entity.** It is a Lucene query over the whole summary
  document, not a key filter: one search for a single username returned 69 summaries
  across 40 user accounts.
- **Size the facets to the window.** `facetSize` defaults to 20; a 30-day window has up to
  31 daily ids, and the default silently drops the oldest. Use 50 — it covers a full
  30-day window with headroom, and a wider window needs a larger value.
- **Sort on `to`, descending.** The default sort is `riskScore`, so without it the one
  document returned is the highest-scoring ticket, not the latest — and the latest is
  the one to investigate unless the user names another.
- **Filter `incident: true`.** Summaries exist for every day the entity did anything,
  and most are not tickets: on one entity the newest summary was a zero-score sign-in
  day with `incident: false`, while its newest ticket was the day before. Without the
  filter, "latest" means latest activity, not latest ticket. Drop it only when you want
  the full daily baseline in the facets (e.g. which rules fire every day) — then pick
  the ticket from the `id` facet yourself.
- **Keep `limit` at 1.** `limit: 0` is not honoured — it returns the default 20 full
  documents, and a busy entity's 20 summaries run to ~150 KB.
- **Facet order is not time order.** Facet buckets sort by count, then by value, so the
  first `id` bucket is often the *oldest* ticket. Take "latest" from the sorted document,
  never from the top of a facet.
- The returned document is the ticket; there is no second fetch. Use case 1 only if the
  user points at a different id from the `id` facet.

### Subject history — required in both cases

The ticket is one day of the entity's record. Before judging it, list the entity's
**other tickets in the last 30 days**. Nothing else in this procedure looks backward at
the subject: the case-1 fetch returns one document, and step 2's base rate counts
*other entities* per rule. A precursor on an earlier day (a tenant-wide consent, a role
grant, a mailbox permission, an authentication-method change) is invisible from
today's ticket alone.

```json
behavior_summary_search {
  "mustFilters": [
    { "field": "key",      "terms": ["<key, lower-cased>"] },
    { "field": "incident", "terms": ["true"] }
  ],
  "mustNotFilters": [{ "field": "id", "terms": ["<this ticket's id>"] }],
  "rangeFrom": <ms − 30 days>, "rangeTo": <ms>,
  "sortField": "to", "sortOrder": "desc", "limit": 1,
  "facets": ["id", "behaviorRules", "status", "classification"],
  "facetSize": 50
}
```

- **Exclude the current ticket** with `mustNotFilters` on `id`, so the one document
  returned is the most recent *earlier* ticket rather than a second copy of this one.
- **In case 2 the entity call already carries these facets** — read them there instead
  of repeating the call; only the exclusion differs.
- **Read, don't just count.** For each earlier `id`, note its rules and how it was
  closed. Re-read (case-1 fetch) any earlier ticket whose rules are a precursor or a
  sibling of today's — consent to application, role add, mailbox permission,
  authentication-method or credential change, an app or service-principal change —
  and any that the AI assist closed on its own. What it shows goes into the closure:
  as context for today's verdict when it is related, as a side finding when it is not.
- The AI-assist comment often names earlier high-scoring ticket ids in
  `high_risk_activity_raw_json_row`. Treat that as a pointer, not as the history —
  it lists only tickets above its own score threshold.

Case 1 or case 2, one call yields the ticket. The reply carries
`total`, the matching `documents` with their stored `_source`, and facet counts over the
**whole** match set; feed documents to `summary_digest.py` for the daily history and the
AI verdict, or read them directly.

Two things about this index regardless of case:

- **The time filter runs on `from`,** and sorting defaults to `riskScore` descending.
  Sort on `to` for most-recent-first.
- **Neither `from` nor `to` is an event time** — see step 4.

What to take from it:

- the **daily history**. One spike against 26 quiet days is a different animal from a
  score that has been climbing for a week.
- the **risk decomposition**. Decompose it with the formula below rather than reading
  the number as a severity — in every incident triaged so far the ML first-seen term
  has been the dominant one, and the rule's own severity a minority share.
- the **AI-assist verdict** from `comments[]` (`username: "AI-Assistant"`, content is a
  JSON string). Read its `keyQuestions` as a to-do list, not as findings.
- the **ticket's own history**: every entry in `comments[]`, in `createdOn` order, with
  who made it (a person's address, or `AI-Assistant`) and its `actions` (status and
  classification changes). The ticket's final `status` / `classification` is only the
  last write. It can be an AI-assist overwriting a person's decision minutes earlier.
  In one ticket an analyst closed it as a true positive and the AI-assist set "False
  Positive" three minutes later, and an investigation that read only the final fields
  credited the AI with the close. Quote the sequence in the closure, and say who
  decided what.
- the **`behaviorRules` list** — the names to hand to `eventwatch_rule_get` in step 5, and the key to step 3's workflow choice.

Use `behavior_event_search` for the individual events behind a summary row; those
carry true `timestamp` values rather than bucket labels.

<details><summary>CLI equivalent</summary>

```bash
python3 scripts/ingext_json.py run summary.json -- \
    eventwatch search_summary --query '<entity>' --from <ms> --to <ms>
python3 scripts/summary_digest.py summary.json <entity> --ai
```

`eventwatch search_summary` prints only a `Key: …, RiskScore: …` line per hit to
stderr and discards the document; the body exists only in the `-l debug` log, which
is why `ingext_json.py` exists.
</details>

### How a riskScore is actually built

A score is not a severity rating. It is a **capped weighted sum times a
dimension-count multiplier** (`fsbv2/risk/risk_enum.go`, `AppendHit` / `SetScore`):

```
contribution = factorScore × scopeMultiplier × appends
    scopeMultiplier   global 4 · local 2 · no scope 1
    appends           the rule-level ALERT risk is appended once per behavior
                      event, capped at 2; ML hits append once each
    caps              exact-duplicate hits dropped; max 2 hits sharing a Name
                      per factor; only the first 8 hits of a factor add score

subtotal = Σ contributions
boost    = 1 dimension → 1 · 2 → 2 · 3 → 4 · 4 → 8      (hardcoded 2.0 per
           dimension, product halved once if > 2.1; not in risk_config.json,
           so not tunable from config)
score    = subtotal × boost
```

Factor scores, from `fsbv2/risk/risk_config.json`:

| Factor | Dimension | Score |
|---|---|---|
| `ALERT_SEVERITY_LOW` | alert | 100 |
| `ALERT_SEVERITY_MEDIUM` | alert | 200 |
| `ALERT_POLICY` | alert | **200** |
| `ALERT_SEVERITY_HIGH` | alert | 400 |
| `ALERT_SEVERITY_CRITICAL` | alert | 600 |
| `ML_NEW_ALERT` / `ML_NEW_USER` / `ML_NEW_ASSET` | machine learning | 500 |
| `VT_MALWARE` / `REPUTATION_FILE` | reputation | 1000 |
| `VT_POSITIVE` / `VT_UNKNOWN_HASH` | reputation | 500 |

**Reputation is its own dimension.** A VirusTotal hit on a file hash adds a third
dimension, which doubles the multiplier again. So two VirusTotal engines out of 71
weigh more in the score than the alert's own severity. Read the hit's ratio
(`VT lookup: positive file: (2/71)`) before reading its score as a verdict.

**`ALERT_POLICY` and `ALERT_SEVERITY_MEDIUM` are both 200**, so on the alert
dimension they are indistinguishable when you work backwards from a score alone.
Read the actual risk off the summary rather than inferring it — `ALERT_POLICY` is
the risk on many of the Office365 rules, including `O365_Remove_Service_Principal`
and `O365_Update_Application_Credential`.

Worked: a passkey enrolment day with 6 events scoring 3600 —
`ALERT_SEVERITY_HIGH` 400 × 1 × **2 appends (capped)** = 800, plus `ML_NEW_USER`
500 × 2 (local) × 1 = 1000; subtotal 1800, two dimensions → ×2 → **3600**. A
service-principal removal scoring 8400 — `ALERT_POLICY` 200 × 1, plus two
**global** ML hits at 500 × 4 each; subtotal 4200, ×2 → **8400**. An EDR detection
scoring 12800 — `ALERT_SEVERITY_MEDIUM` 200, plus `ML_NEW_ASSET` 500 × 2 (local) on two
hits (new host, new key) = 2000, plus `VT_MALWARE` 1000 on a 2/71 hash; subtotal 3200,
three dimensions → ×4 → **12800**. The first time the host was seen accounts for 62% of
the subtotal.

Three consequences that change what you recommend:

- **The `hits` array in the summary is not the append list.** The two are built by
  separate paths in the same function, and only one of them dedupes: the scoring
  path calls `AppendHitByNames` once per behavior event with no dedupe beyond the
  caps above, while the `hitMap` behind the readable array dedupes by hit name for
  rule-level risks and by value-equality for `RuleHits`. So the array you can read
  is deduplicated and the array that was scored is not. Reconstructing a score from
  `hits` alone under-counts exactly when `count > 1`, and in practice only on the
  alert dimension — ML first-seen hits fire once by construction.
- **Trimming a noisy selector does not lower anyone's score.** Past two events the
  alert term is capped, so 11 genuine events and 2 score identically. Selector work
  buys volume and truthful hit counts, not a lower number.
- **Only masking the ML risk reaches the score**, because it removes its
  contribution *and* collapses the multiplier. Masking the severity zeroes the score
  instead. Use a `RiskFilter` with `riskMask` — it reaches `RuleHits[].Risks` as well
  as the top-level risks.

### Who is the subject? Get the profile before judging the actions

Before judging what an account did, establish what it **is** — run the
**`ingext-get-profile`** skill with `ACCOUNT` and the incident's entity. It reads the
account's resource tables from `list_data_tables` to decide whether the subject is a
Google Workspace user, a Microsoft 365 user, both or neither, queries each directory
that exists, and for a Microsoft 365 user reads the live directory record with
`get_azure_user_record`. It returns a normalized profile: status, admin flags, the full
directory role list, MFA / 2-Step Verification state, aliases and recovery contacts,
plus the tables it checked and any gaps.

For an `asset_…` incident the subject is a device: pass the summary id or the host name and the profile comes back with OS, last user, IPs, join and compliance state, and each EDR agent's own health and last-seen time. Run it on the **target** too — every account, group or device the incident acted on. A
privileged actor touching another privileged account is worth more than one touching a
Member, and a bulk change to a group reads completely differently depending on whether
the group gates access (`groupType: security`) or is a mailing list
(`distribution`). Pass the group's **object id** when the event carries one
(`ModifiedPropertiesFieldsOld.Group_ObjectID`); display names are not unique.

What to carry from the profile into the rest of the procedure:

- **`privilege`** decides whether the actions the step-3 workflow finds are expected. A Global
  Administrator assigning licences is routine; an unroled Member doing it is not.
- **`found: false` or a non-empty `gaps`** is a finding in its own right, stated in the
  closure. Never replace it with a privilege inferred from the absence of
  role-assignment events — the audit index answers *what changed*, the profile answers
  *what is*.
- **Read `gaps` before `found`.** The profile only reports `found: false` for a kind when
  a table for that kind passed its readability probe. A gap such as
  `"gsuiteGroup has 98 rows but no readable key fields"` means that kind is **unknown** on
  this account: the subject may or may not be a group, and nothing downstream may treat
  it as "not a group". Carry each gap into the closure as "not verified — <reason>".
- **`recovery`** contacts and **`aliases`** feed the step-3 workflow (addresses to resolve,
  sharing and forwarding checks).

## Step 2 — The base rate (run this before anything else)

The single most valuable query in this skill. How many other entities **in this same
tenant account** fired the same rule in the same week? The base rate is always
intra-tenant: run it with `account: ACCOUNT` only. Never measure it by querying other
customers on the connector, even when the suspected cause (a Microsoft rollout, a
vendor release) would plausibly show up there too — that is a cross-tenant query and
is off-limits unless the user explicitly authorises named accounts.

**Run it once per rule on the ticket.** The ticket's `behaviorRules` list can carry
several rules, and a multi-value filter matches *any* of them — so one combined search
counts every entity that fired any of the rules and blurs them into one number. On one
app-registration ticket the combined search said 2 entities; per rule it was 0 other
entities for "Add application" and 1 for the credential update (an unrelated sync
service principal). One call per rule keeps each count about one rule:

```json
behavior_summary_search {
  "mustFilters": [{ "field": "behaviorRules", "terms": ["<one rule name>"] }],
  "mustNotFilters": [{ "field": "id", "terms": ["<this ticket's id>"] }],
  "rangeFrom": <ms − 7 days>, "rangeTo": <ms>,
  "limit": 1,
  "facets": ["key", "dayIndex", "status", "classification"],
  "facetSize": 50
}
```

What this searches: the **behavior summaries on `ACCOUNT` from the last 7 days whose
rule list contains that rule** — every entity's daily summary, ticket or not, so no
`incident` filter. Exclude the ticket itself with `mustNotFilters` on its `id`:
with `limit: 1` the one document returned is otherwise the ticket you already hold,
re-sent in full once per rule (about 15 KB each on an Office365 ticket); excluded, it
is another entity's summary, which is the useful one to read. The exclusion removes
only that one daily document — the subject's other days still count. What to read: the
`key` facet is the set of distinct entities that fired the rule — the base rate is its
length, not counting the subject if its key appears from another day — `dayIndex` shows whether they cluster on
one day, and `status` / `classification` show how earlier copies were closed. **Name
the keys in the closure, not just their number**, so a miscount can be seen: one run
reported "2 other assets" when the facet held 3. Skip
`O365_AzureAD_UserLoggedIn`-style background rules that fire for everyone every day;
their base rate is the whole tenant and says nothing.

<details><summary>CLI equivalent</summary>

```bash
python3 scripts/ingext_json.py run wave.json -- \
    eventwatch search_summary --query '<BehaviorRuleName>' --from <ms-7d> --to <ms>
python3 scripts/summary_digest.py wave.json --rule <BehaviorRuleName>
```
</details>

Then widen it to the underlying directory activity with
`assets/queries/campaign_census.kql` (`campaign_census_o365.kql` on a tenant without
`AzureAuditLogs`; `references/workflows/office365.md` says what that fallback cannot see).

More than a handful of distinct entities means the incident is one instance of a
campaign — a rollout, an admin push, a policy change, a vendor release — and the
verdict is about the campaign, not the user. In the worked case: 33 distinct users
fired the rule in seven days, **12 of them raised incidents with the byte-identical
risk signature**, and 55+ users in the tenant registered passkeys across five days. The ticket
was the twelfth copy of one IT project. Nothing downstream could have overturned that,
and everything downstream was cheaper to interpret once it was known.

A base rate of one does not prove an attack. It only means you keep going. When the
entity is a single tenant-wide actor (a service principal, a Microsoft first-party
service), the useful in-tenant base rate is that actor's own 30-day history and the
directory audit around the event — look for a Microsoft-managed initiator such as
`Microsoft Managed Policy Manager` at the same instant — not other tenants.

**Know which side of the emission boundary your number came from.** The dedup that
collapses concurrent events runs at behavior-event *emission*, before the event is
buffered, so a blocked event never reaches a summary at all. The raw index sits
upstream and is untouched by it. Therefore a base rate counted from **summaries can
be collapsed**, and one counted from **raw rows cannot**. You do not need to
cross-check every count — you need to know which kind you are holding. A raw-side
census (the directory audit for an activity class, an object's full history) is
already immune; a `search_summary` count is not.

## Step 3 — Run the workflow for the incident type

Steps 1, 2 and 4 are the same for every incident. What you check in between depends on
**what kind of incident it is**, so step 3 is a workflow chosen by type. Read the type
off the ticket's `behaviorRules` (already in hand from step 1) and open the matching
workflow file:

| `behaviorRules` prefix | Incident type | Workflow |
|---|---|---|
| `O365_`, `AzureAD_`, `Fluency_O365_`, `Duo_` on a Microsoft 365 user, and Defender alerts on a user (stolen session, token, Graph reconnaissance) | Office365 / Entra ID | `references/workflows/office365.md` — 3a resolve every address (the tenant's own subnet inventory first, Duo's phone side too), 3a′ trace the session, 3b the approving device (auth incidents only; Duo: was it just enrolled), 3c prove what did not happen, including whether it is contained and, on a hybrid account, who changed the password on-prem, 3d what actually sent the mail (outbound-spam and sending-limit alerts), 3e a DLP match's sender, recipients and rule mode (`dlp_message.kql`), 3f file movement: the app or agent (Copilot) behind it, sharing links and their scope, and where the files went, including Insider Risk exfiltration alerts and files leaving a managed device (`file_movement.kql`) |
| `MSDefender:` mail bombing, Teams impersonation or Teams phishing titles, `O365_Teams_OnMicrosoft_Tenant_Chat`, `O365_Endpoint_Download_From_Azure_CloudApp`, or a Defender hands-on-keyboard / human-operated / emerging-threat alert on a user with an outside Teams contact the same day (full list in the workflow's H0) | Teams helpdesk impersonation | `references/workflows/helpdesk.md` — H0 clean sign-ins clear nothing, H1 the Teams contact and whether the employee engaged (answered, accepted, replied), H2 mail bombing before it, H3 what ran on the device during and after the call (endpoint downloads, Defender alert evidence, Windows installer and PowerShell events, EDR), H4 containment already done, H5 the same sender's other contacts, H6 the verdict table. Run the Office365 workflow too and keep the findings apart |
| `okta_` | Okta sign-in / account | `references/workflows/okta.md` — K1 which path every sign-in took, K2 what succeeded and what each session reached (its apps, its factor, Okta's own new-behavior verdict; the same client or address on other accounts tenant-wide), K3 the same signature on other accounts (real accounts apart from usernames that do not exist), K4 what changed on the account, K5 what the real sign-ins look like, K6 prove what did not happen up to where the data reaches |
| `SentinelOne:`, `Fluency_SentinelOne_` | SentinelOne EDR alert | `references/workflows/sentinelone.md` — S1 pull each alert whole, S2 running or at rest, S3 agent time and ownership, S4 hash prevalence, origin and earlier verdicts on the same file across hashes, S5 prove what did not run, S6 reconcile counts, S7 score, tuning and side findings |
| `GoogleWorkspace_` | Google Workspace sign-in / account | `references/workflows/google.md` — W0 which Google reports the account collects, W1 who the subject is (`gsuiteUser`), W2 is the address really new (logins vs token traffic), W3 which device and factor approved it, W4 what the session did next (OAuth grants), W5 prove what did not happen, W6 score and base rate |
| anything else | no dedicated workflow yet | `references/workflows/generic.md` — G1 read the raw events, G2 how common the artifact is, G3 resolve every indicator, G4 raw timeline, G5 prove what did not happen, G6 side findings |

- **A ticket can carry more than one type.** Run every matching workflow and keep their
  findings apart in the closure.
- **An Office365 sign-in ticket on a tenant that signs in to Microsoft 365 through Okta
  also runs the Okta workflow.** Its failed passwords are checked by Okta, so they are
  in the `Okta` table and not in `Office365`: an empty `login_failures.kql` there says
  nothing about attempts.
- **When the prefix is ambiguous**, look the rule up with `eventwatch_rule_list`
  (`nameContains`) and use its `group` (`Office365`, `AzureAD`, `SentinelOne`,
  `GSuites`, …).
- **When no dedicated workflow exists, run the generic one.** Say so at the top of the
  closure and label each of its checks *generic workflow — improvised* with the index it
  came from. Do not borrow another type's queries: Office365 negatives prove nothing
  about an endpoint alert — the generic workflow says which kind of negative fits.
- **"Their network" needs their inventory.** Whatever the type, before an address is
  written up as the organisation's own, look it up in the tenant's `lookupType: CIDR`
  entity tables with `assets/queries/subnet_lookup.kql`. A user count alone makes an
  address *shared*, never *owned*; `office365.md` 3a has the grades and the wording.
- **Every workflow ends in negatives with controls.** Whatever the type, the workflow's
  last part is "prove what did not happen", and each zero it reports is paired with a
  count showing the same search can return something (step 4's first trap).

## Step 4 — Re-derive every number the ticket asserts

Summaries round, merge and mislabel. The traps:

**A zero against a large scan is a predicate bug until proven otherwise.** The result
count and the scan total sit next to each other in every response, and only one of
them answers the question. `total: 24377719` with no result rows does not mean the
index is empty — it means 24M rows were read and the filter matched none of them,
which is far more often a wrong column than an absent fact.

The usual cause is **the time column, which differs per index family**. `Office365`
and the `behavior` index use `timestamp`; `AzureSigninLogs` and `AzureAuditLogs` use
`TimeGenerated`; the static-Parquet FortiGate indexes `NetworkFortigateEvent` and
`NetworkFortigateTraffic` also use `TimeGenerated` and do **not** populate
`timestamp`. Carry a column across families and every query returns a confident zero.
Read the time column from the schema doc for each table — never from the last table
you queried. For FortiGate, `hostname` exists only on `NetworkFortigateEvent`, and
session counts and bytes need `references/fortigate.md` before they mean anything.

**The other usual cause: `has` matches whole terms.** A term breaks only at characters
that are not letters, digits or `_`, so a guest account `JBrown_contoso.com#EXT#@…`
holds the term `JBrown_contoso`, and `has "contoso"` (or `has "contoso.com"`) misses it.
One run scanned 30 days of `AzureAuditLogs` this way, about 80 s, for a confident zero.
A 2-hour query with `contains` then found the invites. Match a guest's domain, a part
of a UPN or a file name with `contains`; keep `has` for whole words and full addresses.

**The same trap in a projection: a column that does not exist returns null.** A
`project` over a name the schema lacks yields `null` for every row, indistinguishable
from a field that is genuinely empty — and unlike the zero case the result set is
*populated*, so nothing looks wrong at all. On the FortiGate lockout event, a
projection of `srcip, user, method, logdesc` returned four nulls; two were real and two
were artifacts of `method` and `logdesc` not being promoted columns in that Parquet
schema. The field that actually held the source address, `ui`, was never projected
because nobody thought to ask for it.

Two defences. Read the schema before projecting, or query the nested container
(`_fields`, `@fortigate`) and see the whole object rather than a list of names you
chose in advance. And when a field you expect is null, check whether the column exists
before concluding the data is missing.

**Behavior rules read the event stream, not the lake.** Column promotion is a
lake-schema property, so a field absent from the Parquet index may be perfectly
available to a rule. Validate rule field paths against the raw `default` index, never
against the schema'd one.

Before reporting any absence, prove the query can return something: drop the filter
and count, or run it against a window you know holds data. An absence is a claim, and
it is the one kind of result that looks identical whether it is true or broken.

**An empty snapshot lookup is not an empty directory.** Resource tables (`office365User`,
`office365Group`, `gsuiteUser`, `gsuiteGroup`, the device inventories) have no time
column to get wrong, so their failure is different: the table's shape on an account can
differ from the schema, every field except `_key` comes back null, and a lookup by
address or id returns **zero rows** — which reads exactly like "not in the directory".
One tenant's `gsuiteGroup` held 98 groups with nothing readable in any of them. The
control is `ingext-get-profile`'s readability probe (`assets/queries/readability_probe.kql`
in that skill): count the rows and how many carry a non-empty key column. `readable > 0`
makes the absence real; anything else is a gap, and the closure says "not verified".

**`Columns: []` is just zero rows.** The engine returns it for any empty result: no match
and a misspelled `where` column look the same. It is not evidence that a table is
unreadable. After an empty resource-table lookup, use `ingext-get-profile`'s query for the
table (by object id when the event has one), then run the readability probe once. Do not
retry with name variants, `take N` (resource tables show only `timestamp` without
`project`) or `getschema` (unsupported). Never save "<table> is unreadable" as a note
without the probe.

**A summary's `count` can be lower than the number of real events.** The engine
dedupes behavior events on a key built from `Key`, `KeyType`, `BehaviorRule` **and
every attribute value joined together**; a second event with the same key inside the
interval is blocked. So when a rule's attributes cannot tell two concurrent events
apart, one is silently dropped — not hidden in the summary, never emitted.

The check is cheap because the boundary is sharp: this runs at emission, so **every
count in a summary is suspect and every count from the raw index is not**. Compare
the two for the same window whenever a count carries weight.

This is how one tenant's credential-rule gap was found: the lake held **two**
`Certificates and secrets management` events on 2026-09-05, one per application,
while the summary said `count: 1`. The sibling rule on the same day counted 3 of 3,
because it carried the target as an attribute and the credential rule did not. The
score confirms it independently — 8400 only closes with one append; two would give
8800. Which leads to the rule in step 5: **attributes are not cosmetic.**

Two corollaries. A **base rate of 1 may be a collapse rather than a lone event**, so
verify it against raw counts before concluding anything from it. And a correctness
fix here **raises** scores — restoring the second event adds an alert append, taking
that day from 8400 to 8800. That is a previously hidden event surfacing, not an
escalation, and it will read as a regression to anyone watching score trends.

**Neither summary timestamp is the event time.** `from`/`to` are **2-minute bucket
labels**, not event times: the eventwatch engine buffers on a 2-minute window, and the
document carries the start of the bucket the event fell into. Every `from`/`to` value is
an exact multiple of 120,000 ms — zero seconds, even minute, no exceptions across 210
values checked. So the stamp runs **early** by up to two minutes (03:06:00 for
an event at 03:06:16; 06:54:00 for one at 06:55:15), while `incidentDetectionTime` runs
**late** by minutes (07:05:00 for that same 06:55:15 event), and the AI-assist summary
quotes the late one. Two consequences:

- A correlation window anchored on the summary time can miss the very event the incident
  is about. Widen to the bucket plus a margin, or anchor on the raw index.
- A timeline built from summary times can come out in the **wrong order**. On the
  service-principal removal the event would have been placed at 06:54, ahead of role
  removals that actually preceded it at 06:55:14 — inverting a four-step transaction
  whose sequence was the entire argument.

Rule: use the summary to find *which* events to pull, never to say *when* they happened.

**Pull the ticket's own events from a window around the ticket, never from 30 days.** The
ticket says when its events happened: the day in its id, the summary's `from`/`to`
buckets and `incidentDetectionTime`. Search from `from` − 1h to the later of `to` and
`incidentDetectionTime`, + 1h. A lake or KQL scan reads every row in its window, whatever
the filter matches, so on a big table the window decides the cost. On one account a
30-day `lake_search` of `Office365` for the trigger's `ObjectId` ran 210 s and was
dropped. The same search over one day returned the events in 32 s.

- **Nothing in that window?** Widen to the ticket's day ±24h. Only then go further back,
  and never straight to 30 days.
- **This applies only to finding the ticket's own events.** Checks that look back on
  purpose keep the window their bundled query sets: the subject history, the sign-in
  baseline, the persistence sweep and the first-seen lookups. Narrowing those loses
  coverage.

**On a forwarded Windows feed, the raw `timestamp` can be late too.** `WindowsAudit`
stamps `timestamp` when a record reaches the platform. A live agent agrees with Windows
within seconds, but a backlog (an agent catching up after a reboot, a restored or cloned
VM replaying its log) arrives stacked in one second: one log clear read as 80 minutes
later than it happened, ahead of events it actually followed. The same record delivered
twice gets two timestamps. The event's own time is `EventTime` — the host's **local**
clock with no zone, so convert it before setting it next to a UTC column. An apparent
"clock skew" between the two is the zone plus delivery delay, not a drifting clock;
don't report it as a finding. Select the window on `timestamp`, order the timeline on
`EventTime` and `RecordNumber`.

**A hostname is not a machine.** An `asset_…` ticket is keyed on the `Hostname` string,
and a cloned or restored VM keeps reporting the original's name until it is renamed. Two
machines' events then interleave under one key, and everything this procedure reads
about "the host" — its history, its first-seen boost, its timeline — is a mix of both.
In the case that taught this, a clone was sysprepped (logs cleared, domain groups
removed, restart) under the production server's name, and the ticket asked for the
production server to be contained. The production server was serving its users
throughout. Before judging any `asset_…` ticket, count the host's senders:

```json
lake_search {
  "index": "<the Windows index from lake_search_list_index, e.g. managed-WindowsAudit>",
  "searchStr": "@fields.Hostname:\"<host as the events spell it>\"",
  "rangeFrom": <ms − 24h>, "rangeTo": <ms + 24h>,
  "limit": 1, "facets": ["@sender"]
}
```

The facet is the cheap way in (seconds). `assets/queries/host_senders.kql` gives the same
split with each sender's `EventTime` and `RecordNumber` ranges, which is what proves a
clone — but on a busy host it scans for over a minute, past the point where an MCP call
can come back empty. Run it once the facet shows more than one sender, or when the index
is not on `lake_search_list_index`; if it returns nothing, that is a timeout until a
narrower window says otherwise.

- **One sender** is the normal case; carry on.
- **Two or more senders** means two or more machines. Attribute every event the ticket
  cites to its sender before judging it, and say in the closure which machine did what.
  A clone shows as a second sender whose `RecordNumber` range starts inside the
  original's and stops below it, and whose last event is often the restart that renamed
  it. Look for the renamed machine's own ticket the same day — it is the same box.
- **Name the machine behind each address** with `assets/queries/host_ip_owner.kql`: the
  domain controllers' logons (4624/4768/4769/4776) map `IpAddress` to computer account
  (`NAME$`) from inside the events. This also works where `@sender` is empty. A machine
  that never authenticates to the domain (a clone before its join) does not appear, so
  an absence there is not proof.
- **The emitting `ProcessID` is a hint, not proof.** It is fixed per boot (lsass on
  4624, services.exe on 7036), so two machines usually differ — but it changes on every
  reboot and can coincide. Use it to suspect a split, never to prove one.

`@sender` must be bracket-quoted in KQL (`tostring(['@sender'])`); a bare `@sender`
returns null like every other `@` name (see "Bounded queries").

**Error codes are not interchangeable.** Decompose any "N failed logins" with
`assets/queries/login_failures.kql` before calling it a brute force.

| Code | Meaning | Weight |
|---|---|---|
| `50126` | Invalid username or password | The only credential failure |
| `50074` | Strong authentication required | An MFA interrupt inside a normal flow |
| `70044` | Session expired or invalid | A mobile client re-authenticating |
| `502xx` | Interrupts in the strong-auth (SAS) flow | Confirm the specific code; not a guess at a password |

**An MFA prompt's outcome is in the rows after it.** A `50074` or `50076` row records the
prompt, not the answer: it is an MFA-required interrupt, not a block. Read the subject's
rows on the same address for the next 10 minutes, by `RequestType`:
- **`SAS:BeginAuth` and `SAS:EndAuth` never mean approved.** Office365 logs the push being
  sent (`BeginAuth`) and the client polling for the answer (`EndAuth`, about once a
  second) as `UserLoggedIn` with ErrorNumber 0 whether or not anyone approves. Never
  write "MFA completed" from their time.
- **Approved:** an Office365 `UserLoggedIn` with ErrorNumber 0 of any other request type
  (`SAS:ProcessAuth`, `OAuth2:*`, `Login:*`), or a `0` (or "MFA successfully completed"
  in `AuthenticationDetails`) on the prompt's own sign-in `Id` in the sign-in logs.
- **Denied or failed:** a later `UserLoginFailed` (`500121` denied or failed, `50089` the
  flow expired, `50158` an external challenge).
- **Undetermined:** only `BeginAuth`/`EndAuth` rows. Office365 does not log every
  completion: a prompt answered on a phone whose app then signs in non-interactively can
  leave nothing else there. Settle it from the sign-in logs (the prompt's `Id`, and a
  ResultType `0` non-interactive sign-in from the same address); neither present, say the
  outcome is not established.
Do not write "the push was never completed" from the `50074` row alone either: in one run
that phrase stood on a `50074` that the same sign-in completed seconds later.

Then check *where* they came from. Five `50126` on the user's own Entra-joined,
compliant, managed laptop from the corporate egress, each followed by success seven
seconds later, is a typo — and it was reported as "6 failed logins followed by a
successful sign-in", which reads like a password spray.

**The user-agent beats the OS label.** Azure's `DeviceDetail.operatingSystem` and the
real `UserAgent` disagree — a device labelled `Ios 26.6.2` whose UA says
`iPhone OS 18_7`. Trust the label and you invent a "new device" that is the user's own
phone. `signin_detail.kql` projects both.

**Rows are duplicated.** The same event comes back several times with identical
values: one 30-day sign-in pull deduped 224 rows to 175, and one 30-day directory-audit
pull 981 rows to 35. The bundled raw-row queries dedupe in the query and report each
row's copy count in `dups`; count events, not `dups`. A `summarize count()` over raw rows
anywhere else is still inflated. On the CLI path `kql_rows.py` dedupes and reports how
many it dropped.

**A tenant-wide convention is not an account anomaly.** "UPN/email domain mismatch"
sounds like an indicator until `domain_census.kql` shows 808 of the tenant's users
share it. Any finding phrased as "unusual for this account" gets one census query.

## Step 5 — Write the verdict

Three outcomes, and say which:

- **Benign** — closed, with the disqualifying evidence named.
- **Escalate** — a specific unanswered question, and what would answer it. Never
  "medium likelihood" with no next step.
- **Confirmed** — containment first, write-up second.

**And, separately, is it actionable?** The outcome says whether the account was
compromised. Actionable says whether **the customer has to do something now**, and it is
the first thing a reader needs. It is actionable when they have to:
- contain an account;
- undo or redo a change that did not hold (a disable that sync reverted);
- confirm one specific fact only they can (a new hire's MFA enrolment);
- fix the setting that made this possible (a Global Admin service account that SSPR can
  reset).

A benign verdict can be actionable, and "routine, nothing to do" is not actionable. A
share or invite to an outside party **the tenant already works with** is not actionable
unless the content is sensitive (personal data, credentials, a bid). Signs of a known
partner: earlier guests from the same domain, invites by several colleagues on different
days, mail folders or projects named after them. Name that evidence instead of asking the
customer to confirm the relationship. Decide
it on **the risk the rule is about**: data leaving, access granted, a containment holding,
an account taken over. A clean session alone doesn't settle that: a person can share
company files with a free-mail address from their own session. Once that question comes
back "nothing to do", stop; further detail is optional and is where cost goes. Put the
answer in `verdict.actionable` and `verdict.customer_action` (`assets/closure_schema.md`),
and pass the same to `report_incident_verdict`.

The closure carries five things:

1. **The verdict in one sentence**, first, before any evidence.
2. **The incident record** — document id, uuid, window, score, rules, risks.
3. **Flagged → found → source**, one row per thing the ticket raised. Every row cites
   the index or API it came from; a finding with no source is an opinion.
4. **The timeline**, re-derived from the audit log, not from the summary's detection
   time.
5. **Disposition and tuning.** If step 2 found a campaign, the ticket is not closed
   until the rule is tuned — otherwise the same verdict gets written eleven more
   times. But a tuning proposal is a claim like any other, and it gets tested before
   it is handed over. Three questions, in order:

   - **Can the engine express it?** Behavior filters see only the rule's own
     attributes plus `key`/`keyType`/`behavior`. They cannot compare two fields to
     each other, reach a different source, or correlate across events in a window.
     A condition that needs any of those is not a tuning proposal.
   - **Does it discriminate?** Facet the condition over the rule's **own selector**
     before proposing it. A condition that matches every hit is not a filter.
   - **Is the rule over-matching instead?** Count hits per entity per real-world
     action. Several hits per action means the selector is catching the stages of
     one ceremony, and trimming it beats any suppression.

   Worked example of getting this wrong. For the passkey rollout I proposed
   suppressing when the change is self-initiated **and** MFA was satisfied on an
   already-registered device **and** no method was deleted. Measured against the
   tenant, **all 212 hits over 7 days were self-initiated** — zero discriminating
   power, and suppressing on it would have disabled the rule outright. The other two
   clauses were not expressible at all. The real defect was the selector: it matched
   three events per enrolment — "User started security info registration", "User
   registered security info", "User registered all required security info" — so 75%
   of hits were not additions. Excluding the two non-add activities took 212 hits to
   54 with no detection loss. Measure first; a plausible-sounding condition is not
   evidence.

   **Know which lever you are pulling.** Selector work and risk masking do different
   things, and conflating them oversells the fix. Trimming a selector cuts volume and
   makes the hit counts truthful; it does **not** lower anyone's score, because the
   alert term is capped at two appends (see "How a riskScore is actually built").
   Masking the **ML** risk is the only lever that reaches the score — it removes the
   contribution and collapses the dimension multiplier. Masking the severity zeroes
   the score instead. Say which one you are proposing and what it actually buys: on
   the passkey rollout the selector fix cut 212 hits to 54 while every genuine
   enroller kept scoring 3600.

   **Attributes are not cosmetic.** On this engine the dedup key is built from the
   rule's attribute *values*, so an attribute set that cannot distinguish two
   concurrent events causes one of them to be silently dropped. "The summary omits
   the target" and "the rule only fired once" are therefore often the *same defect*,
   and the fix for the first is the fix for the second. When you find a rule whose
   attributes do not identify what it acted on, say so as a detection gap and not as
   a readability complaint — that framing is what gets it prioritised correctly.

   One handover detail: the `ruleID` in a behavior summary is a tenant-side UUID.
   The Scripts repo keys rules on **integer ids**, and those are what its release
   registries and history track. Quote both, or the maintainer cannot find the rule.

   **A relayed claim inherits none of the original's confidence.** When you hand a
   finding to someone who will act on it — a rule maintainer, another team, another
   session — the relay is where an unverified number gets laundered into a fact.
   Attribution is not verification: "the other side measured X" reads as established
   while being exactly as good as X was. Either check it with your own access, or
   label it plainly as unverified and say what would confirm it. Leading with the
   consequence ("something of yours is broken") puts weight on a number nobody has
   re-read, and that weight is what carries it to a person who then acts.

   This happened today in both directions on one finding: an absence reported from a
   mistyped time column, relayed to another team as silent breakage, escalated to a
   human — and caught only when a third party questioned the premise. The fix is
   cheap and it is procedural: verify, or label.

   **Know where a finding stops being yours.** Triage produces two kinds of output:
   things about this rule or this tenant, which belong in the ticket and in a note to
   whoever maintains the rule; and things about how the platform behaves for every
   rule in every tenant — when first-seen boosts, how the dimension multiplier works,
   what the engine buffers. The second kind is a much larger blast radius than any
   ticket, it is a different repo, and nobody asked for it. Write it down, name it as
   an observation, and put it in front of a person. Two agents agreeing that a change
   is a good idea is not authorisation, and the failure mode where each one treats the
   other's agreement as a mandate is how a triage ticket turns into a platform change
   nobody approved.

**Tuning evidence is intra-tenant too.** Facet a proposed filter over this account's
hits only. A claim like "this fires the same way for other customers" is not something
this skill measures; if it matters, say it is unverified and name who could check it.

**Close with the data boundary.** The last line of the closure names the connector and
the single account every finding came from, e.g. "All findings: Develop / contoso
only."

State plainly where you disagree with the AI-assist verdict and why. That workflow
skipped exactly three checks — the base rate, the IP resolution and the approving
device — and each one is a single query.

**Some verdicts are not available for the helpdesk family.** On a ticket routed to
`references/workflows/helpdesk.md`, "False Positive — incorrect alert logic" is never the
verdict, and neither "Benign" nor a closure may rest on sign-in, MFA or mailbox evidence
alone. Benign needs that workflow's H6 conditions: no call answered after the four-hour
call-record lag, the chat not accepted or replied to, and a clean device window with
controls. Anything short of that is Escalate; anything that ran on the device is
Confirmed.

### Proving a tuning change before you propose it

A verdict that ends "suppress this rule" is a claim about a rule you have probably
not read. Three calls, no CLI:

```
eventwatch_rule_list {"nameContains": "Add_Authentication"}   -> id, group, enabled
eventwatch_rule_get  {"name": "<exact name>"}                 -> the whole selector
eventwatch_rule_test {"rule": <that rule>, "event": <a real event>}
```

Take the event from `lake_search` and pass its `source` verbatim. `hit` tells you
whether the selector matches; for a behavior rule that hits, `behaviorEvent` is the
rendered row.

Three things this catches that reading the rule does not:

- **The rule may not watch the index you think.** `AzureAD_User_Add_Authentication_Method`
  selects on `@azureDirectoryAudit.*` and matches nothing in `Office365` — feeding it
  Office365 documents returns a perfectly correct `hit: false` that looks like a
  broken rule. Check which envelope the `mustFilters` name before choosing events.
- **`mustNotFilters` do most of the work.** In one window six `operationType: Add`
  events reached that rule and four were excluded by name; only the remaining two fired.
  A "noisy rule" is often a rule whose exclusion list is one value short.
- **A rule with no `name` panics the endpoint** rather than reporting an error. The
  MCP tool refuses it before the wire; the CLI does not.

Testing a rule does not deploy it, and the engine forces `disabled: false` for the
test — so a rule disabled on the tenant still evaluates. Write the suppression itself
with the **`eventwatch-rule`** skill.


## Step 6 — The closure report (only when asked)

The investigation **stops at the verdict**: the step-7 closure in chat is the default
deliverable. End it with a one-line offer to render the HTML closure report. Build the
report only when the user or the customer asks for one — "write it up", "send the
customer a report", "give me the HTML".

**How it is built.** The report is rendered from a JSON file by
`scripts/render_closure.py`; never hand-write it as free-form HTML. Fields are
documented in `assets/closure_schema.md`. Start from the example that matches the
incident's shape (both are anonymised):

- `assets/examples/sendas_admin_closure.json` — a multi-day incident with a peer
  census (`base_rate`).
- `assets/examples/credential_policy_closure.json` — a single event or transaction
  (`timeline`).

**Only when `appendix` is on**, also read `assets/examples/session_takeover_appendix_closure.json`,
a confirmed account takeover with the query log. Otherwise don't open or copy it, whatever the
incident: most of it is the log.

```bash
python3 scripts/render_closure.py closure.json \
    -o <account>-<entity>-<YYYY-MM-DD>-closure.html
```

The script refuses JSON missing a required section (`title`, `lede`, `verdict`, `meta`,
`grounds`, `negatives`, `recommendation`, `footer`) or with a `verdict.outcome` other than
`benign`, `escalate` or `confirmed`. The report uses the Fluency report brand (the editorial
monochrome look: white paper, IBM Plex, a brandline with the lock mark over a black rule, a black
title, §-numbered sections, flat mono tables, one blue / red / amber), applied on every run
— never post-process the HTML. The brand kit is `fluency-report`'s; a copy is bundled in `scripts/brand/` so the renderer works in a run that mounts only this skill and its companions. When the brand changes in `fluency-report`, refresh that folder (`fluency_brand.py`, `brand.css`, `fluency_mark.png`, the `plex-*.woff2` files). `FLUENCY_BRAND_DIR` overrides it. Always put `Subject` and `Tenant` in `meta`; the
`Confidential · <Tenant> · Incident Closure` line and the footer are built from them.
The page follows the viewer's light or dark setting (`prefers-color-scheme`); `<html data-theme="dark">` or `"light"` forces one, and print and PDF are always light. On screen the page is full width (the brand kit's 816px Letter column applies only to print and PDF); the verdict and the ticket metadata each have their own full-width row, and from 1100px wide the grounds and checks run in two columns.
The brand is fixed: there is no replaceable or customer logo (`--logo` and a `"logo"` key are
ignored with a note). For a PDF, render the same HTML with the `fluency-report` skill's
`scripts/render_pdf.mjs` (see "Fluency report branding and PDF" below).
If `scripts/render_closure.py` is not present (an install that carries only SKILL.md),
say so and offer to fetch the skill package from `cowork/incident-investigation.skill`
in the `SecurityDo/ingext_skills` repo; do not hand-write a substitute report.

**Section order**, fixed by the renderer, each mapped to a step above: title + lede →
verdict box (step 5: icon and headline, text, action, impact and respond) → metadata grid (step 1) → response (the recommended actions, then what has been done; step 5) or just the recommendation bullets (icons, main text in bold) → "N grounds for escalation, tested"
(steps 1, 3, 4) → a vertical timeline for a single event (step 4) → base-rate table when the base rate is above one
(step 2) → what did not happen (the step-3 workflow's negatives) → callouts → evidence → the query-log appendix, on a new page, when `appendix` is on → footer.

**Fill rules.**

- **No risk scores in the report.** Not in `meta`, the title, the lede or the text; the renderer
  drops a `riskScore` meta entry and has no score table. Say what happened and why it is or is
  not a problem, not how the rule scored it (the score is a property of the rule, which is a
  tuning matter and belongs in a tuning bullet if anywhere).
- **Fill the verdict's `impact` and `respond`.** `impact` is what the account is exposed to if
  nothing is done (or if the verdict is wrong), in one or two sentences; `respond` is a two to
  four word headline ("No action this ticket", "Same business day", "Contain now") and one
  short note. They give the reader the answer without opening the sections.
- **Fill `response.done` from what the run read, never from what it assumes.** Rows come from
  three places: the ticket's own history (`comments[]`: who closed it, who re-posted the AI-assist,
  with the time), the audit and sign-in rows before the ticket (a helpdesk reset, an MFA change,
  a provisioning step), and your own review. A containment row says **Not done** only when you
  read the account's state (enabled, sessions, device) and it was not applied; if you did not
  read it, use `state: "not_checked"` and say what was missing. One row per action, oldest first;
  a control that was not needed still gets its row ("None was required").
- **Write the recommendation as bullets, most important first,** each one action with a `kind`
  (`close`, `contain`, `confirm`, `change`, `tune`, `monitor`, `info`) and a short mono-caps
  `label`. The first sentence of each bullet is its main point and is shown in bold, so make
  it stand on its own.
- **Every number is one you measured in this run, on `ACCOUNT` only.** The base-rate
  table, the peer cohort and every control count are intra-tenant. A report is the
  place a cross-tenant number would do the most damage, so the hard rule applies with
  extra force: if a figure did not come from this account, it does not appear.
- **Name the tenant by its display name, and never name the connector.** The report
  goes to the customer; the MCP connector is internal plumbing. Use the tenant's display
  name — as the caller gave it, or as the interactive `list_accounts` confirmation
  returned it for `ACCOUNT` (e.g. `Contoso Ltd`, not `contoso`, and
  never `<connector> : contoso`) for `Tenant` in `meta` — which also feeds the meta line and footer —
  and wherever the tenant is named in the title, lede, captions and findings. Fall back
  to the account name only when no display name exists.
- **Section titles state findings.** "The score does not follow the activity", not
  "Risk score analysis". If the evidence does not support a one-line claim, leave the
  section out.
- **Quote the ticket, then test it.** Each ground's `claim` is the AI-assist text
  verbatim, including any number it got wrong; the `finding` names the index each
  number came from.
- **No zero without a control.** Each negative states its zero next to the count of the
  same operation elsewhere on the tenant. A check that could not be run is written as
  a gap ("not verified — no Gmail logs ingested"), never as a pass. Every entry in the
  step-1 profile's `gaps` becomes one of these (e.g. "not verified — the Google group
  table on this tenant has no readable fields"), and a directory lookup's zero cites its
  readability probe as the control ("0 matches in `office365Group`; 1,204 of 1,204 rows
  readable").
- Timeline times come from the raw index (step 4), never from summary buckets.
- `footer.evidence` lists every index or API consulted with its row or hit count and
  ends with the data-boundary line using the display name: "All findings: `<display
  name>` only." (The chat closure in step 5 still names connector and account; the
  report does not.)

- **With `appendix` on, the log builds the appendix.** Run `scripts/call_log.py merge`, never write
  the block by hand, and settle its warnings. The rules above hold there too: this account only, no
  connector name, no risk scores. Render two copies: one with the appendix for the SOC, and one with
  `--no-appendix` for the customer. The appendix can name staff or show a finding the customer
  hasn't been told about, so say that a person must review that copy before it leaves the SOC
  (`references/query_log.md`).

**Deliver it.** Render into the working directory, open it once (or take a screenshot)
to check the layout, then send the file with the session's file tool; when a folder of
the user's is connected, save it there. The page loads Google Fonts when online and
falls back to system fonts offline, so it still works when emailed. Keep the chat reply
to the verdict and the one action — do not paste the report back into chat.

## Assets

| Path | What it does |
|---|---|
| `scripts/ingext_json.py` | Runs an `ingext` command and recovers the JSON body from the debug log; prints the resolved `siteURL` |
| `scripts/summary_digest.py` | Daily history for one entity, the AI-assist verdict, and the `--rule` base-rate census |
| `scripts/kql_rows.py` | Reads `ingext kql --output` JSON, dedupes, `--count` a column |
| `scripts/render_closure.py` | Step 6: renders a closure JSON into the Fluency-branded HTML report; validates required sections |
| `scripts/call_log.py` | With `appendix` on: logs each call, links findings to calls, checks the log and merges it into the closure JSON |
| `references/query_log.md` | With `appendix` on: what to log and when, linking, the extra closure fields, what never goes in, backfilling, runs without Python |
| `assets/closure_schema.md` | Step 6: field reference for the closure JSON |
| `assets/examples/*.json` | Step 6: anonymised worked closures (multi-day admin, single event; `session_takeover_appendix_closure.json` only with `appendix` on) |

The first three scripts exist for the CLI path. On the MCP path `behavior_summary_search`
returns the documents directly, so only `summary_digest.py` still earns its place —
feed it the `documents` array. `ingext_json.py` is unnecessary there: it exists solely
to recover a JSON body from a debug log, and MCP returns one.
| `assets/queries/*.kql` | The queries the workflows and steps name, placeholder-substituted and parse-validated |
| `references/workflows/*.md` | Step 3: `office365.md` for Office365 / Entra ID incidents, `helpdesk.md` for Teams helpdesk impersonation and mail bombing, `okta.md` for Okta incidents, `sentinelone.md` for SentinelOne alerts, `google.md` for Google Workspace incidents, `generic.md` for every other type |
| `references/fortigate.md` | Any workflow's firewall question about one host: which table holds names vs sessions, the duplicate-device and cumulative-byte traps, and the `fw_*` trigger / aftermath / control queries |

**Don't modify a bundled query or trim its output.** Run it unmodified — do not wrap it
in a `summarize`, drop columns or filter out rows to make the output shorter — and write
your own queries freely alongside it, labelled as your own in the closure. Rows that look like noise are often the
evidence another check needs — the Azure MFA service's "Update user" rows in
`bec_sweep` are the authenticator diffs 3b reads — and a summarised directory audit
loses what was changed (`TargetResources`), the result, and the `CorrelationId` that ties
one action's events together. The bundled queries are already bounded and deduped
(below), which keeps every column; that is the only reduction they need.

### Bounded queries

Every query — bundled or your own — returns at most the last **30 days** and at most
**1,000 rows**, with raw rows deduplicated in the query. A tool result is truncated at
about 25,000 tokens (`[OUTPUT TRUNCATED - exceeded 25000 token limit]`), and several
large results in one turn overflow the conversation for good ("Prompt is too long").
It is not saved to a file. An unbounded 30-day directory audit for one admin returned
981 rows, about 2 MB.

- **Time.** `where <time> > ago(30d)`, or `between ({FROM} .. {TO})` with a window no
  wider than 30 days. Anchor a narrower window on the incident when you can.
- **Rows.** End raw-row queries with `| top 1000 by <time> desc` — the newest 1,000 —
  then `| order by <time> asc` if you want them in time order. `take 1000` after an
  ascending sort keeps the *oldest* 1,000. Aggregates end with `| take 1000`.
- **Dedup raw rows, keeping every column.** Turn every non-time column into a string,
  then group by all of them:

  ```
  | project TimeGenerated, ActivityDisplayName, Result, TargetResources, CorrelationId
  | extend ActivityDisplayName = tostring(ActivityDisplayName), Result = tostring(Result),
      TargetResources = tostring(TargetResources), CorrelationId = tostring(CorrelationId)
  | summarize dups = count() by TimeGenerated, ActivityDisplayName, Result,
      TargetResources, CorrelationId
  | top 1000 by TimeGenerated desc
  ```

  This engine rejects `distinct *` and `take_any(*)`, and **`arg_max(TimeGenerated, *)`
  silently drops every column except the group keys and the time**. It parses, it
  returns rows, and `TargetResources` is gone. Don't use it to dedupe.
- **No rows after a dedup is `"data": null`**, not an empty table. It is still a zero,
  and still needs its control.
- **Hit a bound?** 1,000 rows back, or the truncation notice, means the result is
  partial. Say so in the closure and narrow the window around the incident, or
  `summarize` to the question, and run it again. Never widen the window or the cap.
- **Summarize first, then list the part that answers the question.** A wide audit is
  three steps: counts per activity (small whatever the volume), the rows the check is
  about in slim columns, and one operation in full on demand. The directory-audit check
  works this way (`dir_changes_summary` → `dir_changes_targeting` → `dir_changes_detail`):
  on one IT admin the single raw query was ~790k tokens, the three together ~20k, and the
  role and group changes made *to* the admin all survived. Slim columns keep what changed
  (property, old, new) and drop bulk (`AdditionalDetails`, object ids); the detail query
  brings the bulk back for one operation.
- **A query not scoped to the subject returns counts, never raw rows.** Tenant-wide, an IP
  prefix, a user-agent pattern, a campaign: `summarize` by the fields that answer the
  question (users, IPs, first/last seen). A sweep of every iPhone sign-in in a tenant
  returned 1,000 raw rows (~76k tokens, capped, so also incomplete) where the question
  needed a count of users per prefix. Raw rows are for the subject, or one address, in
  a narrow window.
- **Time literals are quoted.** `TimeGenerated between (datetime("2026-09-28T12:40:00Z") ..
  datetime("..."))` — this engine rejects an unquoted `datetime(2026-...)`. `timestamp`
  is epoch ms on `Office365` but empty on `AzureSigninLogs`; use `TimeGenerated` there.
  `IsInteractive` is a string (`"true"`).
- **Two time mistakes return a wrong answer with no error.** Filtering on the wrong time
  column: on `Office365` a `TimeGenerated` filter found about 1% of the period's rows. And
  a query without a plain lower bound: several `between` windows joined with `or` search
  only the last 24 hours, so put `| where TimeGenerated > datetime("...")`, earlier than
  all of them, first. Both are in `ingext-kql`, "Default time range".
- **Read a password outcome from the unpacked step, with `==`.** `contains` ignores case
  and matches inside words, so `AuthenticationDetails contains "Correct password"` also
  matches "Incorrect password". On one tenant fewer than a third of the sign-ins it found
  had a correct password. A closure built on it reports a stolen password that was never
  stolen. Use `password_outcomes.kql` for a list of addresses and `signin_detail.kql` for
  one user. In your own query, `mv-expand` the JSON and test
  `tostring(step.authenticationStepResultDetail) == "Correct password"`.
- **Never cut a list column short.** `substring()` on a column that holds a list
  (`Folders`, `AffectedItems`, `TargetResources`, `AuthenticationDetails`) drops the
  entries past the cut and leaves no sign that any were there. One `MailItemsAccessed`
  row listed three messages; cut to 400 characters it showed one, and the closure said
  the attacker opened one message. Expand the list (`mv-expand`) and project the fields
  you need from each entry, or keep the column whole.
- **Don't fan out wide queries.** Raw-row queries that return nested columns
  (`TargetResources`, `ModifiedProperties`, `AuthenticationDetails`) can reach the
  truncation limit on their own. Run them one or two at a time, not all together.
- **Run scans of big tables one at a time.** A query reads every row of its table in its
  time window, whatever the `where` clause selects: `total` and `totalBytes` in the reply
  are the size of that scan, and a `take 5` costs the same as a full summary. On a large
  tenant a 30-day `Office365` scan has read over 600 GB in more than 5 minutes, and an
  `AzureAuditLogs` one 10 GB in about 2 minutes. Several such scans started together
  share the account's lake search capacity. One run's batch has exhausted it ("cannot
  scale pool … beyond max pods"): calls then wait minutes before they start, drop with
  "transport dropped mid-call", or fail outright, and the run ran out of time. So:
  - Treat a table as big when an earlier reply showed a scan over a few GB or over a
    minute, or when the account memory lists its size. Run each 30-day scan of a big
    table on its own, and only then the next. Small tables and narrow windows can still
    go in parallel.
  - Where both exist, directory changes come from `AzureAuditLogs`, not `Office365`
    (`references/workflows/office365.md`). It is the smaller table as well as the fuller one.
- **Never repeat a query that already returned.** Read the earlier reply again; a second
  identical scan costs the full time again and adds nothing.
- **A query that failed under load gets one retry, alone.** A capacity error or a dropped
  call after minutes usually means it was competing with other scans. Retry a bundled
  query once, with nothing else running, and unmodified (non-negotiable 4). If it fails
  again, it is a gap in the closure. For your own queries, retry with a narrower window
  (the incident time ±24h, or 7 days) rather than the same one. Either way, never let a
  failed scan become a negative.

Queries use `{USER}` (lower-cased UPN), `{TARGET}` (the UPN as `ObjectId` spells it),
`{APPID}` (lower-cased application id), `{SPID}` (lower-cased service-principal object id), `{IPS}` (a quoted, comma-separated list of addresses), `{PREFIX}`, `{UA}`, `{FROM}`/`{TO}` (epoch ms), `{WFROM}`/`{WTO}` (the incident time ±24h as ISO-8601 UTC, e.g. `2026-09-28T12:40:00Z`, for tables whose time column is `TimeGenerated`, and for `Okta`; `{WTO}` is never later than the time of the run), `{CID}` (one operation's `CorrelationId`; in the `_o365` fallbacks its `InterSystemsId`, the same value), `{HOST}` (the ticket's host name as the events spell it; matched case-insensitively; lower-cased in the `s1_*` inventory queries and `file_download_origin`), `{APP}` (a lower-cased product-name fragment for `s1_app_census`), `{SHA256}` (a file's SHA256, lower-case hex), `{FILE}` (a file name without its `(n)` suffix or extension, lower-cased), `{SRCIP}` (the host's address at the time of the event, as the firewall logs it), `{T0}` (one raw event time as ISO-8601 UTC, for the `fw_*` FortiGate queries, which build their own narrow windows around it), `{SAM}` (the subject's on-prem account name as the domain controllers log `TargetUserName`, lower-cased, for the `onprem_*` queries). The workspace queries and their placeholders are in `ingext-log-analytics-evidence`. Run
`ingext kql validate @<file>` after substituting — it parses in under a second and
catches a wrong column name before a 20-second scan does.

**A KQL field reference that starts with `@` silently returns null.** This is the
single most dangerous syntax trap here, because it never errors:

```
| where @fields.Operation == "Send"      // count 0      <- WRONG, and silent
| where Operation == "Send"              // count 8806
```

Null compared to anything is false, so every row is filtered out and the query
"succeeds" with a confident zero. A `summarize ... by op=@fields.Operation` collapses
the whole result into one bucket keyed `null`.

The rule is about the leading `@`, not about dots — `Item.Subject`, `_ip.country` and
`AppAccessContext.AADSessionId` all resolve unquoted. Bracket-quoting fixes it
(`['@fields.Operation']`, `['@timestamp']`, `['@source']` all resolve), but the
documented interface is the **flat schema name**, so use that:

| Tool | Field spelling | Why |
|---|---|---|
| `kql_search` | `Operation`, `UserId`, `_ip.country` | the datalake projects `@fields.*` up to top-level KQL columns |
| `lake_search` `searchStr` | `@fields.Operation:Send` | Lucene over the raw `_source`, which has no such projection |

The column list is not in any MCP tool — `list_data_tables` returns names and
descriptions only. It lives in the **`ingext-kql` skill**, at
`references/schemas/<Table>/info.yaml`: 66 documented columns for `Office365`, none
of them `@`-prefixed, plus ten canned queries. Note `Item.Subject` works but is not
documented there.

**Two matching traps on Office365 `Operation` values.** The credential operation is
spelled `Update application – Certificates and secrets management ` — with an **en
dash**, not a hyphen, **and a trailing space**. An exact-equality match fails on
either, and the CLI's `--must` filter does not round-trip the en dash at all (0 hits
while the facet shows the event exists). Through `ingext kql` all of these work:

```
| where Operation contains "Certificates and secrets"     // cleanest, avoids the dash
| where Operation has "Update application"                // also catches "Update application."
| where Operation startswith "Update application"
| where Operation endswith "secrets management "          // note the trailing space
```

Tables each workflow reads are listed at the top of its file in `references/workflows/`.

## Related skills

- **`ingext-get-profile`** — the step-1 dependency: who the subject and every target IS.
- **`office-user-investigation`** — a full mailbox investigation with a GeoIP map, for
  when the subject is the mailbox rather than one incident.
- **`azure-user-signin-investigation`** — sign-in and directory-change history via the
  three FPL reports, where they are deployed.
- **`eventwatch-rule`** — once step 2 says the rule is noisy, this is how the
  suppression is written, tested against real history and released.
- **`ingext-kql`** — any query beyond the bundled ones; never hand-write KQL from
  memory against an unverified schema.

## Fluency report branding and PDF

**The `fluency-report` skill owns the brand.** All Fluency report styling lives in that skill's `scripts/` folder
(`fluency_brand.py`, `brand.css`, the IBM Plex fonts, the lock mark and `render_pdf.mjs`). The closure renderer here uses the bundled copy in `scripts/brand/`
(see Step 6); `render_pdf.mjs` is not bundled, so a PDF needs `fluency-report` installed. In the steps below, `<fluency-report>` means
that skill's folder.

- The HTML report is one self-contained file (mark, fonts and CSS inlined). The PDF is rendered from that same HTML with the same
  CSS, so the two match: `node <fluency-report>/scripts/render_pdf.mjs --input report.html --output report.pdf`.
  US Letter, same editorial styling as the HTML (brandline, closing footer line; no paged footer). It needs Playwright
  (`npm install playwright`) and a Chromium or Chrome binary; it finds a Chrome install automatically.
- Do not convert these reports with WeasyPrint, wkhtmltopdf or a generic HTML-to-PDF step: they ignore
  the brand CSS (grid, fonts, page rules), so the PDF would not match the HTML.
- Do not hand-write report styling. The look is the Fluency editorial style (white paper, IBM Plex, black rules, one blue / red / amber, no cards or gradients). A new page is `fluency_brand.page(...)`; markup from an older script goes
  through `fluency_brand.apply_brand(html)`. Design and component reference: the `fluency-report` skill (`references/widget_recipes.md`).
