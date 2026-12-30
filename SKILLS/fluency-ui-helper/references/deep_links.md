# Deep links

For Fluency UI 0.6.3. Put these after the site address (and `/v2` if the user's address has it).
Provider users: add `gridaccount=ACCOUNT` to every link here except `/manager` ones. URL-encode values.
Use only the parameters listed here. For a page with no entry, give the page link and
tell the user what to select.

## Tickets and investigation

| Open | Address |
| --- | --- |
| One ticket | `/incident-tickets?id=INCIDENT_ID` (the incident id, such as `username_alice@example.com_20261120`, or the portal's ticket UUID; not the `SOC-123` number, which goes in `q`) |
| Ticket queue, filtered | `/incident-tickets?view=open&priority=high&window=7&sort=newest&q=TEXT` |
| One behavior summary | `/behavior-summary?id="KEY"&dayIndex=YYYYMMDD` (the entity key in double quotes, encoded as `%22KEY%22`; the day is UTC) |
| Notable events, filtered | `/notable-events?q=TEXT&range=7D` |
| One CVE on the threat board | `/threats?cve=CVE-2026-12345` (only a CVE on the board opens) |
| Threat tabs | `/threats?tab=campaigns`, `/threats?tab=products`, `/threats?tab=exposure` |
| Exposed assets for one CVE | `/threats?tab=exposure&exposed=CVE-2026-12345` |
| Exposed assets views | `/threats?tab=exposure&view=devices` (or `cves`, `uncovered`) |

Ticket queue values:

- `view`: `open`, `closed`, `all` (default)
- `priority`: `critical`, `high`, `medium`, `low`, `info`
- `window`, in days: `1` (default), `3`, `7`, `30`, `90`, `0` for all time
- `sort`: `queue` (priority, default), `newest`, `activity`, `oldest`

The same queue values work on `/manager/tickets`. To open one ticket from there, use the account's own
`/incident-tickets?id=...&gridaccount=ACCOUNT`.

`/overview-summary` and `/metric-alerts` take no filters in the address.

## Search

**Datalake Search**: `/events?q=TEXT&range=24h&index=managed-NAME`

- `range`: `15m`, `30m`, `1h` (default), `6h`, `24h`. For anything else use `from` and `to`, both in
  epoch **milliseconds**.
- `must` / `not`: JSON of field to values, encoded. `{"@eventType":["fortigate"]}`
- `profile`: a saved search facet's name. `sort=oldest` for oldest first.
- `id`: a past investigation's number.

The link only fills in the controls: the search runs when the user presses **Search**.

**Notable Events**: `/notable-events` takes `q`, `must`, `not`, `range` (`1D` default, `3D`, `7D`, `30D`,
`90D`, `ALL`), or `from` and `to` as `YYYY-MM-DD` (UTC days). **Cases Search** (`/admin/cases-search`,
`/manager/cases-search`) takes the same; its default is `7D` and its longest preset is `30D`.

**KQL Search**: `/kql-search` cannot be opened with a query in the link. Give the user the query to paste.
One saved result: `/kql-search/history?id=ID`.

## Data and applications

| Open | Address |
| --- | --- |
| One application | `/applications/detail?application=NAME&instance=INSTANCE` |
| Install form for one application | `/applications/install?template=NAME` |
| One resource table | `/resources/VENDOR/TYPE`, such as `/resources/office365/User` |

Resource vendors (case matters): `acronis`, `AD`, `bitwarden`, `blackkite`, `cortex`, `darktrace`, `falcon`,
`freshdesk`, `gsuite`, `Guardduty`, `horizon3`, `huntress`, `msDefender`, `Netskope`, `office365`, `pdq`,
`qualys`, `sentinelOne`, `tenable`, `other`. The type is the rest of the table's name:
`msDefenderMachine` is `/resources/msDefender/Machine`. An account has only the tables its products fill, so
use `list_data_tables` if you have it, or send the user to `/resources` to pick.

## Reports

| Open | Address |
| --- | --- |
| Dashboard report | `/reports?kind=dashboard&name=NAME` (names are in the page map) |
| Product report folder | `/reports?folder=products&product=PRODUCT` (slugs are in the page map) |
| Posted reports, filtered | `/reports?kind=posted&q=TEXT&tag=TAG` |
| One posted report | `/reports?kind=posted&id=ID` |
| One FPL report | `/reports?kind=fpl&name=REPORT_NAME` |
| New FPL report | `/reports?kind=fpl&action=add` |

- Most dashboard reports take `from` and `to` as `YYYY-MM-DD`. Health covers a fixed last 24 hours.
- `tab` on: `compliance` (`controls`, `findings`, `evidence`, `gaps`), `health` (`overview`, `applications`,
  `ingress`), `tickets` (`overview`, `open-tickets`), and the product resource reports.
- `compliance` also takes `framework`.

## Configuration and Admin

| Open | Address |
| --- | --- |
| One behavior rule | `/configuration/behavior-rules?rule=RULE_NAME` |
| One entity table | `/configuration/entity-tables?entity=TABLE_NAME` |
| Processors of one type | `/configuration/processors?type=fpl_processor` (or `fpl_receiver`, `fpl_packer`, `fpl_action`, `fpl_rule`) |
| One processor | `/configuration/processors/edit?name=NAME&type=fpl_processor` |
| New processor | `/configuration/processors/new?type=fpl_processor` |
| One collector | `/configuration/collectors/ID` |
| One report's archive | `/admin/archived-reports?name=REPORT_NAME` |
