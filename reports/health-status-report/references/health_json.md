# health.json

Written by `scripts/evaluate_health.py`.

| Field | Meaning |
|---|---|
| `mode` | `full` or `state_only` |
| `capturedAtMs` | when the connector data was captured, epoch ms |
| `counts` | applications per status: `running`, `error`, `warning`, `disabled`, `other` |
| `totals` | `inputBytes`, `outputBytes` over all applications, 24 h (null in state-only mode) |
| `limits` | plain-language limits of this run; repeat them wherever the result is used |
| `resourceFeeds` | null if `--dumps` was not given, else one entry per dump: `resource`, `customer`, `createdOnMs`, `ageDays`, `count`, `empty`, `stale` |
| `applications[]` | one per installed application instance, worst status first |

Each application:

| Field | Meaning |
|---|---|
| `application`, `instance`, `displayName`, `instanceName` | identity |
| `state` | the connector state (`Running`, `Aborted`, `WaitingForConsent`, ...) |
| `status` | `error`, `warning`, `disabled`, `other` or `running` |
| `labels` | the reasons shown on the page, for example `Waiting for consent`, `Inactive`, `Alert`, `No data in 30 days` |
| `new` | true when the application was added in the last 7 days (see SKILL.md, NEW tag) |
| `newReason` | why it is NEW: `First seen in traffic on <date> (UTC)` or `Integration created on <date> (UTC)`; null when not NEW |
| `firstSeenMs` | the first day with a value in the traffic history, epoch ms; null without history |
| `missingComponents` | `resource` and `id` of each install action that names a component that no longer exists. Informational: never changes `status` or `signals` |
| `history` | traffic history verdict, null without `--history` or for applications with no traffic view: `status` (`active`, `quiet`, `stopped`, `sparse`, `never`, `insufficient`), `days` (days with a value), `activeDays`, `silentDays`, `longestGapDays`, `seenDays` (days from the first value through the latest day) |
| `signals` | which of Error, Waiting for consent, Disabled source, Inactive, Alert, No data were raised |
| `inputBytes`, `outputBytes`, `errorBytes` | 24 h totals (null when not applicable or in state-only mode). `outputBytes` includes what the application's pipes pass to sinks it does not own |
| `errorRows` | components with error bytes: `id`, `component` (type), `name`, `bytes` |
| `errorMessages` | `kind` (`error` for an active error, `alert` for a past alert), `component` (id), `type`, `name`, `message`, `at` (epoch ms, alerts only) |
| `lastActiveMs` | newest component activity, epoch ms (null if none or state-only) |
| `resourceOnly` | true when all sources are resource sources, so there is no traffic view |
| `noTraffic` | true when the application has no traffic view: resource-only, or no sources, routers, pipes or sinks at all. Its bytes and last-active time are null and the report shows "-" |
| `resourceSources` | `name` and `newestDumpMs` of each resource source |
