---
name: health-status-report
version: 1.4.0
description: >-
  Produce an Installed Applications Health report for ONE Ingext/Fluency tenant as HTML, PDF and a
  per-application CSV, using the same status logic as the Fluency 9 Applications page: each
  installed application instance is Running, Error, Warning, Disabled or Other, with its
  last-24-hour traffic, last-active time and error bytes by component where the connector provides
  them. Reads the tenant's connector (list_connector_config, else list_connectors), removes
  credentials, evaluates locally and also saves health.json for other reports to reuse. USE THIS
  SKILL for "health report for tenant X", "which of our applications are in error", "is everything
  running", "applications status report". DO NOT use it for platform metrics (logins, queues,
  egress, ingestion rates) or for one incident.
---

# Installed Applications Health Report

Answers: which installed applications are running, which are in error, and which have a warning? It is
read-only and never changes the tenant. The status logic is a port of the Fluency 9 Applications page
(`ApplicationsPage.tsx`, `activity.ts`, `traffic.ts`), so the report agrees with what a customer sees in
the product.

It answers the per-application question only. It does not look at platform metrics such as logins,
queue backlog or egress.

The evaluation writes `health.json` before any report is built. Other skills reuse that file:
`ciso-monthly-report` reads it for its coverage and health section, so install this skill before using
that one. To get only the data, stop after Step 2.

**Naming:** the Fluency 9 page calls the middle status Attention; this skill calls it **Warning**. It covers
the same cases (inactive, waiting for consent) plus recent alerts, and `health.json` uses the key `warning`. A missing component is
no longer a Warning (see below).

**NEW tag:** an application added in the last 7 days shows `[NEW]` before its name. It is decided from the
first day with traffic in the history (`seenDays`: the days from its first value through today; NEW when that is
7 or fewer, trusted only when another application or pipe has the full 30 days, so a brand-new tenant is not all NEW),
not from how many days have a value, and, for an application with no history, from the
integration creation time that `scrub_config.py` keeps as `installedMs`. `newReason` says which ("First seen in
traffic on <date> (UTC)" or "Integration created on <date> (UTC)") and is the tag's tooltip. A NEW application is not judged for
inactivity (under 14 days of history) and is not flagged for having no data.

## Two modes

| Mode | Collect with | What you get |
|---|---|---|
| **full** | `list_connector_config` (only some connectors have it) | state, errors and alerts, live components, last-active times, 24-hour traffic in and out, error bytes, the disable setting |
| **state only** | `list_connectors` | each application's connector state and nothing else |

Use full when the connector offers it. Fall back to state only when it does not, and say so: the report
then cannot see a failing source, a source with no recent data or a missing component, and an
application with any of those still reads Running.

## Status rules (first match wins, full mode)

| Status | Condition |
|---|---|
| **Error** | State `Aborted`, or an error message, or an `errorStates` entry with active `errors`. An alert is not an error. |
| **Disabled** | Any source has `disable` set |
| **Warning** | Inactive (see below), or state `WaitingForConsent`, or a component that raised an alert in the last 24 hours, or no data in the whole history window (every case that used to be called Attention, including Inactive, plus alerts) |
| **Running** | Traffic in the last 24 hours, or connector state `Running` |
| **Other** | Anything else |

State-only mode maps the connector state alone: `Running` is Running, `Aborted` is Error,
`WaitingForConsent` and `Inactive` are Warning, anything else is Other. Alerts are not visible in this mode.

- **Traffic:** input is the 24-hour bytes received by the application's sources; output is the bytes
  written by its sinks **plus what its pipes pass to sinks it does not own**. A pipe whose sinks are all outside the
  application (for example the shared WindowsAudit sink, which carries no application label) shows up in none of the
  application's own sinks, so its `pass` bytes count as the application's output; a pipe that also writes to one of
  the application's own sinks is already counted there. This needs each pipe's `sinkIDs`, which `scrub_config.py` keeps. A resource source (Office 365 resource watch, Qualys, LDAP, SentinelOne API and the
  others in `NO_CONNECTION` in the script) does not count unless it is connected to a router. An
  application whose only sources are resource sources, or that has no sources, routers, pipes or sinks at all
  (for example the AI assistant), has no traffic view: In/Out, error bytes and last active show "-", and it is
  Running when its connector is, unless an error shows.
- **Inactive** is an outage signal, so it is judged against the application's own history, not the last
  24 hours (a quiet weekend or a low-volume source is not an outage). Not in error, no traffic in the last
  24 hours, and either the connector state is `Inactive` or, with `history.json`, the application has
  **stopped**: it has at least 14 days of history and at least 5 active days, and has been silent for at least
  3 whole days and longer than 1.5 times its longest normal gap in the last 30 days. With under 14 days of
  history it is not assessed.
- **No data in 30 days** is also a Warning (reason "No data in 30 days"), because the question becomes whether
  the application is needed at all: if it is, the sender was probably never set up (a coverage gap the customer
  may not know about); if not, it can be removed. It needs `history.json` and at least 14 days of history; the
  recommended action is to confirm with the customer, then fix the sender or remove the application. Without `history.json`, only the connector state `Inactive` raises
  it. Detection is on whole days, so the earliest an outage shows is about 3 days.
- **Missing component:** a pending `action` names a resource that is not a live component. Only a reinstall
  recreates it, so it is **listed, not warned**: it appears in `missingComponents` and in the report's "Missing
  components" table, and never changes the status or the signals (a pending consent is its own Warning). Resource
  types `collector`, `datalakeIndex`, `invitation`, `resourceGroup` and `routerSource` are ignored; a `routerPipe` id
  is `<router ID>-<pipe ID>` and matches a pipe whose ID is the id or its suffix after a hyphen, since either ID may
  contain a hyphen.
- **Error bytes** are shown per component but do not change the status, as on the page.
- **Resource feeds** (optional `list_resource_dumps`): each feed's age and record count. A feed is stale
  when its dump is over a day old or has no records. This is informational and never changes a status: a
  connector can read Running while its feed is weeks old.

## Data integrity (non-negotiable)

Every figure is computed by `scripts/evaluate_health.py` from the saved results and only laid out by
`scripts/build_report.py`. Never type a number into the HTML. If the connector list cannot be collected,
stop: a failed pull is not a healthy tenant. Say "status unknown" for anything that was not collected.

## Credentials (read this before collecting)

`list_connector_config` and `list_connectors` return credentials in clear text (client secrets, HEC and
integration tokens, token URLs). Never keep the raw result in `WORKDIR` or the repository, never quote it,
and never paste it into the report. Run the matching script, which keeps only what the evaluation needs,
then delete the raw file.

## Inputs

| Input | Rule |
|---|---|
| Connector | The MCP connector the user names (for example Develop). Use its tools directly. |
| Tenant | One account. Call `list_accounts` and match the user's name; stop if ambiguous. For a provider-wide view repeat per account; never merge tenants into one report. |
| Window | The 24 hours the connector reports. |

## Step 1 — Collect

| Mode | Call | Reduce |
|---|---|---|
| full | `list_connector_config(account)`; the result is large, so the harness saves it to a file | `python3 scripts/scrub_config.py --config RAW.json --out WORKDIR/apps.json`, then delete RAW |
| state only | `list_connectors(account)` | `python3 scripts/reduce_connectors.py --raw RAW.json --out WORKDIR/connectors.json`, then delete RAW |
| both, optional | `list_resource_dumps(account)` | save as `WORKDIR/dumps.json` |
| full, recommended | three `prom_query_range` calls (below), `from` `-30d`, `to` `now`, `interval` `1d` | save each result to a scratch file, then `python3 scripts/reduce_history.py --raw R1.json --raw R2.json --raw R3.json --out WORKDIR/history.json` |

The three history queries (platform metrics, read-only; the application label matches the connector's `application`):

```
sum by (application) (increase(platform_component_bytes{component="datasource", action="input"}[1d]))
sum by (application) (increase(platform_component_bytes{component="datasink", action="output"}[1d]))
sum by (id)          (increase(platform_component_bytes{component="pipe", action="pass"}[1d]))
```

The first two are per application, not per instance, so two instances of one application are summed. The third is per
pipe, by ID: `evaluate_health.py` adds the pass bytes of each application's delivering pipes (see Traffic) to its
output. `reduce_history.py` puts each point in the slot of its own day, so a series that ended weeks ago does not look
like one that started recently. If the third query fails, run the other two: the history then lacks pipe output and an
application that writes only to a shared sink can read as having no data. If the call
fails, skip it and say so: the report then raises Inactive only from the connector state.

If a result arrives inline instead of as a file, write it to a scratch file outside `WORKDIR` and run the
script on that.

## Step 2 — Evaluate

```bash
python3 scripts/evaluate_health.py --apps WORKDIR/apps.json [--dumps WORKDIR/dumps.json] [--history WORKDIR/history.json] --out WORKDIR/health.json
python3 scripts/evaluate_health.py --connectors WORKDIR/connectors.json [--dumps WORKDIR/dumps.json] --out WORKDIR/health.json
```

`--captured-at` defaults to the capture time in `apps.json`, else now (UTC). The fields of `health.json` are
listed in `references/health_json.md`.

## Step 3 — Build

```bash
python3 scripts/build_report.py --health WORKDIR/health.json --tenant acme --tenant-name "Example Corp" \
  --site Develop --out WORKDIR/report.html --csv WORKDIR/applications.csv
```

## Step 4 — Render and QA

```bash
node <fluency-report>/scripts/render_pdf.mjs --input WORKDIR/report.html --output WORKDIR/report.pdf \
  --title "Example Corp Installed Applications Health Report"
```

The renderer needs Playwright and a Chrome or Chromium binary. It looks for Chrome in the usual macOS,
Linux and Windows paths (override with `--chrome` or `CHROME_PATH`) and for Playwright in the current
folder, the input's folder and the global npm root.

QA before delivering: if `pdftoppm` exists, look at every page (footer on every page, no clipped text,
tables inside the page); otherwise check in print media that each table has `scrollWidth <= clientWidth`.
If you cannot look at the pages, say so in the hand-off.

## Reading the result

- Lead with the counts, for example "10 running / 1 warning / 2 error".
- **Error** first: name the application and quote its state or message.
- **Warning:** say which reason (waiting for consent, missing component, inactive, alert). An alert
  is a past notice from a component, not an active fault; quote its subject and message and its time.
- **Running is not proof of fresh data.** The report lists resource sources with the age of their newest
  dump, informational only.
- **Inactive** can be correct and harmless, for example a syslog listener nobody sends to.
- An application with no sources (for example the AI assistant) is Running when its connector is.
- Repeat the limits listed in `health.json`, especially when the run was state only.

## Accuracy discipline

- Only the latest alert of each error state is kept, so alert history is not shown.
- The Error and Disabled paths are verified on synthetic data built from a real result, not on a
  real failing application: no tenant tested had an error state.
- Quote counters; do not paraphrase them.

## Delivering to the customer

Delivering or posting the report is a separate step that needs the operator's approval of the HTML and PDF
first. Do not post automatically.

## Fluency report branding and PDF

**Prerequisite: the `fluency-report` skill.** All Fluency report styling lives in that skill's `scripts/` folder
(`fluency_brand.py`, `brand.css`, the IBM Plex fonts, the lock mark and `render_pdf.mjs`). This skill does not carry its own
copy: the build scripts here that style a report find the `fluency-report` skill next to this one (or at `FLUENCY_BRAND_DIR`) and
import `fluency_brand` from it, and stop with a clear message if it is not installed. Install `fluency-report` alongside this skill. In the steps below, `<fluency-report>` means
that skill's folder.

- The HTML report is one self-contained file (mark, fonts and CSS inlined). The PDF is rendered from that same HTML with the same
  CSS, so the two match: `node <fluency-report>/scripts/render_pdf.mjs --input report.html --output report.pdf`.
  US Letter, same editorial styling as the HTML (brandline, closing footer line; no paged footer). It needs Playwright
  (`npm install playwright`) and a Chromium or Chrome binary; it finds a Chrome install automatically.
- Do not convert these reports with WeasyPrint, wkhtmltopdf or a generic HTML-to-PDF step: they ignore
  the brand CSS (grid, fonts, page rules), so the PDF would not match the HTML.
- Do not hand-write report styling. The look is the Fluency editorial style (white paper, IBM Plex, black rules, one blue / red / amber, no cards or gradients). A new page is `fluency_brand.page(...)`; markup from an older script goes
  through `fluency_brand.apply_brand(html)`. Design and component reference: the `fluency-report` skill (`references/widget_recipes.md`).
