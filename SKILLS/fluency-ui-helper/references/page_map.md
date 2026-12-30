# Page map

For Fluency UI 0.6.3.
Names in **bold** are what the user sees on screen. For links to one record or a filtered view, see
[deep_links.md](deep_links.md).

- [User wants to...](#user-wants-to)
- [Portal](#portal-left-menu)
- [Configuration](#configuration)
- [Reports](#reports)
- [Admin console](#admin-console)
- [Manager console](#manager-console)
- [Phones](#phones)

## User wants to...

| Goal | Go to |
| --- | --- |
| Get a quick overall status | Home |
| Work, acknowledge or close a ticket | Incident Tickets |
| Contain a compromised account, or undo it | Incident Tickets → open the ticket → **Response** |
| See why a user or host scored high | Behavior Summary → open the entity |
| See the individual detections that fired | Notable Events |
| See which vulnerabilities matter to us | Threats → **Vulnerabilities** |
| See which of our devices are exposed to a CVE | Threats → **Exposed assets** |
| See which products Fluency found | Threats → **Products found** |
| Search raw logs | Data Explorer → **Datalake Search** |
| Write or rerun a KQL query | Data Explorer → **KQL Search** |
| Export search results | Datalake Search → **Export JSON**; KQL Search → **Export CSV** |
| Search older data as a background job | Datalake Search opens **Investigation Search** when a search needs it; past ones are in Admin console → Investigation History |
| Look up a user, device or finding from a connected product | Resources |
| See which devices send us logs | Assets |
| Add a data source | Applications → **Install Application** |
| Check that a data source still works | Applications, or Reports → Health Report |
| Get the NXLog config for Windows | Applications → open the application → **Configure NXLog** |
| Save an API key or connection | Configuration → Integrations → **Create Integration** |
| Receive syslog in the cloud | Configuration → Syslog Ports |
| Receive syslog on site | Configuration → Collectors |
| Send incidents to Slack, Teams, email or a ticket system | Configuration → AI Notifications |
| Send all tenants' incidents to one place (provider) | Manager console → Administration → Provider Notifications |
| Turn on or off Contain buttons, or choose approvers | Configuration → Incident Response |
| Create or edit a detection rule | Configuration → Behavior Rules |
| Silence a false positive | Behavior Summary → open the entity → rule → **Add Suppression**, or Configuration → Behavior Filters |
| Keep a watchlist, whitelist or lookup table | Configuration → Entity Tables |
| Change parsing or routing | Platform (the graph), Configuration → Processors (the code) |
| Read a report | Reports |
| Schedule a report or keep daily copies | Configuration → Report Scheduler |
| Read an old daily run, or fill in missing days | Admin console → Archived Reports → open the report (**Backfill** for missing days) |
| See data volume and usage | Home → **Usage** → **Show details**, or Reports → Usage Report |
| See compliance evidence | Reports → Compliance Evidence Report |
| Add a user, reset a password, disable a sign-in | Admin console → Users |
| Create an API token | Admin console → API Tokens |
| Change what someone may do or see | Admin console → Roles, API Policies, Data Policies |
| See who did what | Admin console → Audit Logs |
| Change own password, theme, text size or timezone | Profile |
| Find the UI version | Profile, at the bottom |
| Switch customer (provider) | **Account** picker at the top |
| See tickets for all customers (provider) | Manager console → Tickets |
| Ask the built-in assistant | **Ask Fluency** at the top, or the ask bar on Home |
| Browse or download skills | Configuration → Skills |
| Read the manual or the release news | **Documentation** or **What's new**, near the bottom of the left menu |

## Portal (left menu)

In menu order.

| Page | Address | What it shows and offers |
| --- | --- | --- |
| **Home** | `/home` | Overall status, recent tickets, top threats, application health, main reports, usage. New accounts' administrators may see an onboarding assistant for Microsoft 365. |
| **Incident Tickets** | `/incident-tickets` | The ticket queue from Agent Portal. Views Open / Closed / All, priority, category, time window (1D default), sort, search. A ticket has **AI Report**, **Activity** and **Ticket Info**, and the response actions **Acknowledge**, **Close ticket**, **Contain**, **Undo…**, **Ask the user**. Which show depends on the ticket and the account's setup. |
| **Threats** | `/threats` | Known-exploited vulnerabilities and campaigns that match the account's products. Tabs **Vulnerabilities**, **Campaigns**, **Products found**, **Exposed assets**. Needs the AgentPortal integration. Exposed assets needs Defender, Qualys, Tenable or PDQ vulnerability data. |
| **Behavior Summary** | `/overview-summary` | Scored entity-days with AI verdicts: severity, status, sort, search. 1D default. Opening one leads to its detail page, below. |
| **Metric Alerts** | `/metric-alerts` | Alerts raised from metrics, with severity, status, chart and timeline. 1D default. |
| **Notable Events** | `/notable-events` | Faceted search of behavior events. 1D default. Event detail has **Test Suppressions**. |
| **Resources** | `/resources` | Records read from connected products, listed by product and then type. Each type is a searchable, filterable table. |
| **Assets** | `/assets` | Devices that send data, with ingress metrics. **Add Asset**, **Download Assets**. |
| **Applications** | `/applications` | Installed data sources with status, traffic and errors, as **Table** or **Board**. **Install Application**, **Export health CSV**. Open one for its pipeline, daily traffic, component errors and **Uninstall**. |
| **Platform** | `/platform` | Graph of sources, routers, pipes and sinks. Select a node for its settings, status, metrics and logs. |
| **Reports** | `/reports` | See [Reports](#reports). |
| **Data Explorer** | `/data-explorer` | Two cards: **Datalake Search** and **KQL Search**. |
| **Configuration** | `/configuration` | See [Configuration](#configuration). |

Pages reached from those:

| Page | Address | From | What it shows and offers |
| --- | --- | --- | --- |
| **Datalake Search** | `/events` | Data Explorer | Search collected events with facets. 1h default. **Search**, **Save Facet**, **Export JSON**. |
| **KQL Search** | `/kql-search` | Data Explorer | Index list, query editor, **Run Query**, table or chart, **Export CSV**. |
| **KQL Search History** | `/kql-search/history` | KQL Search → **Search History** | Past queries and saved results. |
| **Behavior Summary** (one entity) | `/behavior-summary` | A Behavior Summary row | **AI Report**, **AI Analysis**, **Info**, **Comments**, **JSON**, the triggered rules, and month history. Rule actions: **Datalake Search**, **View Rule**, **Add Suppression**, **Test Suppressions**. |
| **Application Catalog** | `/applications/install` | Applications → **Install Application** | Search or pick a category, then fill in the form. **Dry run** checks the settings without installing. |
| Application details | `/applications/detail` | An Applications row | See Applications above. |
| **Profile** | `/profile` | Name at the bottom of the left menu | Name, password, theme, text size, timezone, menu layout, UI version. |
| Assistant | `/assistant` | **Ask Fluency** | Full-screen assistant with past conversations. Needs the `chat` API policy. Not in the Admin or Manager console. |

## Configuration

Left menu → **Configuration**, then the card. Section names are the headings on that page.

| Section | Page | Address | What it is for |
| --- | --- | --- | --- |
| Sources | **Integrations** | `/configuration/integrations` | Connections and credentials for cloud, identity, endpoint and notification services. **Create Integration**. Open one to edit its settings or secret, or test it. |
| Sources | **AWS Roles** | `/configuration/aws-roles` | IAM roles Fluency can assume in customer AWS accounts. **Setup Role** (guided, with CloudFormation), **Add Role** (existing role). |
| Sources | **Collectors** | `/configuration/collectors` | On-premises collectors and their connection status. **Configure** opens syslog ports and network settings. |
| Sources | **Syslog Ports** | `/configuration/syslog-ports` | Cloud syslog domain, port range, protocols, and **Download CA (ca.crt)**. |
| Sources | **Application Templates** | `/configuration/application-templates` | YAML templates behind the application catalog. |
| Response | **AI Notifications** | `/configuration/ai-notifications` | Where investigated incidents are sent: Slack, Teams, email, FreshDesk, ServiceNow and others. Filters, delivery **History**, send a test. |
| Response | **Incident Response** | `/configuration/incident-response` | Whether tickets propose or offer Entra response actions, who the approvers are, and the self-test. |
| Response | **Notifications (Legacy)** | `/configuration/notifications` | Email and Slack rules and endpoints for platform jobs and reports. |
| Detection | **Behavior Rules** | `/configuration/behavior-rules` | Detection rules. **Create Rule**, import, clone, test, enable or disable. Repository rules are read-only: clone one to change it. |
| Detection | **Behavior Filters** | `/configuration/behavior-filters` | Exceptions (suppressions) for behavior rules. **Add Filter**, **Add Wildcard Filter**. |
| Search and reports | **Search Facets** | `/configuration/search-facets` | Saved field sets and queries for Datalake Search. **Create Facet**, **Import**. |
| Search and reports | **Report Scheduler** | `/configuration/report-scheduler` | Schedules, daily archive, export destinations and prior runs of FPL reports. |
| Pipeline and storage | **Processors** | `/configuration/processors` | Code for processors, receivers, packers, actions and rules. **Validate**, **Run Test**, **Clone**. |
| Pipeline and storage | **Data Lakes** | `/configuration/data-lakes` | Data lakes, indexes, ingest health and KQL virtual tables. |
| Pipeline and storage | **Schemas** | `/configuration/schemas` | Table schemas used by indexes and KQL. |
| Pipeline and storage | **Entity Tables** | `/configuration/entity-tables` | Lookup tables and their entries. **New Entity**, **New Entry**, CSV upload and **Download As CSV**. |
| Content | **Resource Sync** | `/configuration/resource-sync` | Which git resource groups sync into this account. |
| Content | **Skills** | `/configuration/skills` | Skills catalog: read about a skill and download it. |

## Reports

Left menu → **Reports**. Three tabs at the top:

- **Dashboard** (`/reports`): the main reports, plus a **Product Reports** folder.
- **Posted reports** (`/reports?kind=posted`): finished HTML reports posted to the account. Search, tags, download.
- **FPL reports** (`/reports?kind=fpl`): report processors. Open one to edit, **Validate** and **Run**. **Add Report**.

Main dashboard reports open at `/reports?kind=dashboard&name=NAME`:

| Report | `NAME` | Covers |
| --- | --- | --- |
| **Compliance Evidence Report** | `compliance` | Control groups (NIST SP 800-53 and related frameworks) with observed evidence and gaps |
| **Health Report** | `health` | Application status, errors, traffic and event ingress, last 24 hours |
| **Hygiene Report** | `hygiene` | Identity, application and device hygiene checks |
| **Ticket Analysis Report** | `tickets` | AI decisions, severity, top entities and rules, open tickets |
| **Usage Report** | `usage` | Datalake ingest, search and realtime usage |

Product reports: Reports → **Product Reports** → the product. A product shows only when its application is
installed. A report shows only after its scheduled report has run and been archived, so if one is missing, send the user to Report Scheduler to schedule it with **Daily archive** on.

| Product | Folder slug | Report | `NAME` |
| --- | --- | --- | --- |
| **Acronis** | `acronis` | Acronis Protection Report | `acronis-protection` |
| **AWS** | `aws` | AWS CloudTrail Activity Report | `cloudtrail-activity` |
| **AWS** | `aws` | AWS GuardDuty Resource Report | `guardduty-resource` |
| **CrowdStrike Falcon** | `crowdstrike-falcon` | CrowdStrike Falcon Resource Report | `falcon-resource` |
| **FortiGate** | `fortigate` | FortiGate Security Activity Report | `fortigate-security-activity` |
| **FortiGate** | `fortigate` | FortiGate Traffic Activity Report | `fortigate-traffic-activity` |
| **Google Workspace** | `google-workspace` | Google Workspace Resource Report | `googleworkspace-resource` |
| **Microsoft 365 and Entra** | `microsoft-365` | Microsoft 365 and Entra Activity Report | `entra-activity` |
| **Microsoft 365 and Entra** | `microsoft-365` | Microsoft 365 Resource Inventory | `m365-resource-inventory` |
| **Microsoft 365 and Entra** | `microsoft-365` | Office365 Hygiene Report | `m365-hygiene` |
| **Microsoft 365 and Entra** | `microsoft-365` | DLP Activity Report | `dlp-activity` |
| **Microsoft Defender** | `microsoft-defender` | Microsoft Defender Resource Report | `defender-resource` |
| **SentinelOne** | `sentinelone` | SentinelOne Resource Report | `sentinelone-resource` |
| **Windows Server** | `windows-server` | Windows Server Activity Report | `windows-server-activity` |

## Admin console

Needs the admin role. Everyone else is sent to Home. Opens on Users. For one account.

| Group | Page | Address | What it is for |
| --- | --- | --- | --- |
| Users & tokens | **Users** | `/admin/users` | People who can sign in and their roles. **Add User**, **Reset Password**, enable or disable. |
| Users & tokens | **API Tokens** | `/admin/api-tokens` | Tokens for integrations. The secret is shown once. |
| RBAC | **Roles** | `/admin/roles` | Bundles of API and data policies. |
| RBAC | **API Policies** | `/admin/api-policies` | Which APIs a role or token may call. |
| RBAC | **Data Policies** | `/admin/data-policies` | Which fields a role sees in search results. |
| Activity | **Audit Logs** | `/admin/audit` | User activity, with search, time range and download. |
| Activity | **Lake Tasks** | `/admin/lake-tasks` | Background jobs on the data lake. |
| Activity | **Report Tasks** | `/admin/report-tasks` | Report run history. |
| Activity | **Archived Reports** | `/admin/archived-reports` | Daily report archives, missing days, **Backfill**. |
| Activity | **Cases Search** | `/admin/cases-search` | Faceted search across case summaries. 7D default. |
| Activity | **Investigation History** | `/admin/investigations` | Past Investigation Search jobs, their query and cost. |

## Manager console

Provider logins only. Covers all accounts. Everyone else is sent to Home.

| Page | Address | What it shows and offers |
| --- | --- | --- |
| **Home** | `/manager` | Recent tickets and tenant health across accounts. |
| **Tickets** | `/manager/tickets` | Tickets from every registered Agent Portal. A ticket opens in its own account. |
| **Overview Summary** | `/manager/overview-summary` | Behavior summaries across accounts. |
| **Metric Alerts** | `/manager/metric-alerts` | Metric alerts across accounts. View only: change status in the account. |
| **Cases Search** | `/manager/cases-search` | Search case summaries across accounts. |
| **Administration** | `/manager/configuration` | Cards for the pages below. |
| Profile | `/manager/profile` | The provider user's own profile, and the UI version. |

Under **Administration**:

| Section | Page | Address | What it is for |
| --- | --- | --- | --- |
| Tenants | **Accounts** | `/manager/accounts` | Every account and its own site address. |
| Tenants | **Clusters** | `/manager/clusters` | Where accounts are hosted. Open a cluster to edit its accounts. |
| Users & tokens | **Users** | `/manager/users` | People who can sign in to the provider site, with roles and site access. |
| Users & tokens | **API Tokens** | `/manager/api-tokens` | Provider API tokens. |
| RBAC | **Roles** | `/manager/rbac/roles` | Provider roles. |
| RBAC | **API Policies** | `/manager/rbac/api-policies` | Which APIs a role or token may call. |
| RBAC | **Data Policies** | `/manager/rbac/data-policies` | Which fields a role sees. |
| RBAC | **Site Policies** | `/manager/rbac/site-policies` | Which accounts a user or token may access. |
| Activity | **Audit Logs** | `/manager/configuration/audit-logs` | Sign-ins and user activity in the provider account. |
| Activity | **API Audit** | `/manager/configuration/api-audit` | API calls across all accounts. |
| Notifications | **Provider Notifications** | `/manager/configuration/provider-notifications` | Where incidents from all accounts are sent. |
| Tickets | **Agent Portals** | `/manager/configuration/agent-portals` | The Agent Portals whose tickets the Tickets page lists. |

## Phones

On screens up to 820 px wide there is no left menu. A bottom bar has Apps, Tickets, Home, Threats and
Reports. The account button at the top has the account switcher, Profile, Admin console, What's new,
Documentation and sign out. Other pages are not in the phone menu, so give a link.
