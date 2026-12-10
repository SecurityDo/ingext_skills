---
name: endpoint-os-currency
version: 1.1.0
description: >-
  Produce an endpoint operating-system currency report for ONE Ingext/Fluency tenant: which OSes
  are running, which hosts are on an unsupported (end-of-support) Windows release, which are about
  to be, and which are on an older build than the rest of the fleet. Reads the endpoint inventory
  through the tenant's MCP connector (Microsoft Defender msDefenderMachine or SentinelOne
  sentinelOneAgent first, else CrowdStrike falconAgent, else Entra office365Device), evaluates it
  locally, and renders a self-contained HTML, a PDF and a per-host CSV. USE THIS SKILL for "what OS versions do we have", "which machines are on an old Windows
  build", "are our endpoints up to date", "any end-of-life or unsupported OS", "old Windows 7 or
  Server 2012 boxes", "OS currency report". DO NOT use it for endpoint protection coverage gaps
  or for a single host (ingext-get-profile).
---

# Endpoint OS Currency & End-of-Support Report

Answers: what OSes are the endpoints on, which are past or near the end of vendor support, and
which lag the rest of the fleet on build. It is read-only and never changes the tenant.

Two separate axes, never merged:

1. **Support status.** The OS release's vendor support end date, from the curated Windows table in
   `scripts/build_report.py` (dated `TABLE_AS_OF`). The fix is an OS upgrade or replacement, not
   a patch. A fleet where every host runs Windows 7 shows as current on the second axis, so this
   axis must not be skipped.
2. **Build currency.** Behind the newest build seen in this fleet for the same OS line. The fix is
   to patch. "Newest" is the fleet maximum, not the vendor's latest.

## Data integrity (non-negotiable)

Every figure comes from the downloaded dump, computed by `scripts/build_report.py`. Never type a
number into the HTML. If the dump cannot be read or is empty, the script stops; do not report an
empty fleet as healthy. Hosts with no build number or an unlisted build show as "Unknown build",
never as supported.

## Inputs

| Input | Rule |
|---|---|
| Connector | The MCP connector the user names (for example Develop). Use its tools directly. |
| Tenant | One account. Call `list_accounts` and match the user's name; stop if ambiguous. |
| Source | One of the four below. Do not combine sources: a host in two inventories would be counted twice. |

## Step 1 — Pick the source

Call `list_data_tables` for the tenant, then `list_resource_dumps` (a resource that is not
listed is absent). Use the first tier that has a resource present:

| Tier | Resource | `--source` | What it carries |
|---|---|---|---|
| 1 | `msDefenderMachine` | `defender` | Platform (client vs server named), build number, named release (`25H2`, `1909`), last seen, onboarding status. No edition. Lists discovered devices as well as onboarded ones. |
| 1 | `sentinelOneAgent` | `sentinelone` | OS name and build number, no patch revision |
| 2 | `falconAgent` | `falcon` | OS name, edition, full build and patch revision, server vs workstation, last seen |
| 3 | `office365Device` | `office365` | OS and version only: no edition, no server/client, and it lists stale and personal devices; the weakest source |

Defender and SentinelOne are the preferred sources. A tenant normally has only one of them. If a
tenant has both, run the report once for each and deliver two reports; never merge them, because
a host in both would be counted twice. Tier 3 is a fallback only: use it for a tenant with no EDR,
or when the user asks for mobile and personal devices that EDR does not see (then say so and run it
as its own report).

If none is present, stop and say the tenant has no endpoint inventory to assess. Say which source
you used and why in the hand-off.

## Step 2 — Download the dump

`get_resource_dump_url` with `resource`, the `customer` from `list_resource_dumps`, and the
default `jsonl` format. Download the URL straight to disk with `curl -o WORKDIR/dump.jsonl.gz`
(it expires in 15 minutes; never read it into the conversation). Check that the file's line count
equals the `count` that `list_resource_dumps` reported; a mismatch is a truncated download.

A resource can have one dump per customer (for example two SentinelOne instances). Download every
dump of the chosen resource, each to its own file, and pass them all to the build with a repeated
`--dump`. A device that appears in more than one dump is counted once. Note each dump's age
(`createdOn`) and say so in the hand-off: the dumps of different resources are written at
different times.

## Step 3 — Build

```bash
python3 scripts/build_report.py --source defender --dump WORKDIR/dump.jsonl.gz \
  --tenant acme --tenant-name "Example Corp" --site Develop \
  --out WORKDIR/report.html --csv WORKDIR/hosts.csv
```

Repeat `--dump` for each dump of the resource. `--as-of` defaults to today. `--stale-days` defaults to 30 for
the EDR sources (Defender, SentinelOne, Falcon) and 90 for Entra.

## Step 4 — Render and QA

```bash
node <fluency-report>/scripts/render_pdf.mjs --input WORKDIR/report.html --output WORKDIR/report.pdf \
  --title "Example Corp Endpoint OS Currency Report"
```

The renderer needs Playwright and a Chrome or Chromium binary. It looks for Chrome in the usual
macOS, Linux and Windows paths (override with `--chrome` or `CHROME_PATH`) and for Playwright in
the current folder, the input's folder and the global npm root.

QA before delivering: if `pdftoppm` exists, look at every page (footer on every page, no clipped
text, tables inside the page); otherwise check in print media that each table has
`scrollWidth <= clientWidth`. If you cannot look at the pages, say so in the hand-off.

## Reading the result

- **End of support:** the release no longer gets security updates. Act first; upgrade or replace.
- **Ending soon:** support ends within 180 days. Plan the upgrade.
- **Verify SKU/edition:** the build is shared by a client and a server release (14393, 17763,
  26100) and the source cannot tell which. Confirm before calling it unsupported.
- **Unknown build:** no build number, or a build not in the table. Not a pass.
- **Not assessed:** macOS at or above 14, Linux and mobile get inventory only. macOS below 14
  is flagged end of support.
- A host that was not seen recently may simply have missed updates; the report counts these as
  stale and the CSV marks them. The headline says how many of the unsupported hosts are stale: an
  old inventory (Defender keeps machines for months) can hold many dead machines, so read the
  unsupported count together with that figure.

## Accuracy discipline

- Support dates are curated and dated. Verify them against Microsoft's lifecycle pages before
  quoting one to a customer. Extended Security Updates (ESU) and LTSC channels are not visible in
  this data; an LTSC host shows as "verify".
- Enterprise, Education and LTSC editions use the Enterprise/Education date; everything else uses
  the Home/Pro date. Windows 11 Pro on 24H2 reached the end of its updates on 13 Oct 2026, while
  Enterprise on the same build runs to 12 Oct 2027.
- A build newer than the table (for example a pre-release build) is treated as supported and as
  current, and is labelled as newer than the table, so it cannot set the fleet's "newest".
- Builds are compared only within one OS line.
- **Defender specifics.** The platform name separates client from server, which resolves the builds
  that are ambiguous elsewhere (14393, 17763, 26100). The build field is empty on roughly one
  Windows machine in ten; a named release (for example `WindowsServer2012R2`) then supplies the
  build, and a record that only says `Windows` or `Windows10` stays "Unknown build". Defender has
  no edition, so a build whose Home/Pro support has ended but whose Enterprise/Education support
  has not (Windows 11 24H2 in the last months of 2026) shows as "Verify SKU/edition", never as
  end of support. Records that are not Onboarded (discovered, insufficient information, unsupported)
  are counted and marked in the CSV; they are real machines but not necessarily managed ones.
- Only hosts in the chosen inventory appear. Machines without the sensor are not covered; absence
  is not coverage.

## Updating the table

When Microsoft publishes new dates or a new feature release, edit `CLIENT` and `SERVER` in
`scripts/build_report.py`, set `TABLE_AS_OF`, and rebuild `cowork/endpoint-os-currency.skill`.

## Delivering to the customer

Delivering or posting the report is a separate step that needs the operator's approval of the
HTML and PDF first. Do not post automatically. The CSV lists every host by name; share it only
where that is appropriate.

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
