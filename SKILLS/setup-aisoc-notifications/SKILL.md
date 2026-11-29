---
name: setup-aisoc-notifications
version: 1.0.0
description: >-
  Set up AISOC (AI-investigated incident) notifications in Fluency / Ingext to Email, Slack or
  Microsoft Teams, for a provider (MSSP: Manager console → Provider Notifications, one endpoint
  covering all or some customer accounts) or a direct customer (Configuration → AI Notifications,
  one account). Covers choosing the channel and Teams mode (shared Ingext AISOC bot, own Azure bot,
  one-way webhook), the Slack app manifest (bot token, signing secret, Interactivity URL for card
  buttons), filters (classes confirmed/escalate/benign/failed, minimum severity, rules, accounts),
  create disabled → Send test → Enable, delivery history, and troubleshooting. Uses
  grid_*_incident_notification (provider) and agentportal_*_notification (account) tools. Triggers:
  "set up AISOC notifications", "send AI incidents to Slack/Teams/email", "add a Teams channel for
  AISOC alerts", "notify our SOC channel", "provider notifications for all customers".
---

# Set up AISOC notifications

AISOC posts every AI-investigated incident (verdict, severity, summary, customer action) to the
channels a team watches. This skill sets up one **endpoint** per channel. The user guide with
screenshots is "AISOC Notifications: Setup Guide"; this skill is the same runbook for a conversation.

> **What you (Claude) do and do not do.** The user does everything inside Slack, Teams or Azure
> (creating apps, adding the bot, copying links). You collect the choices, give exact steps, create
> endpoints that need **no credential** (Email, Teams shared bot) through MCP, and test, check and
> enable every endpoint. **Never ask for a bot token, signing secret, client secret or webhook URL in
> the chat.** Endpoints that need one are created by the user in the Fluency form; you pick them up
> afterwards with the list tool.

## 1. Who is setting it up

Ask first; it decides the page and the tools.

| User | Fluency page | Tools | Endpoint covers |
|---|---|---|---|
| **Provider** (MSSP with many accounts) | Account selector → **All tenants** → Manager console → gear → **Provider Notifications** | `grid_list_incident_notifications`, `grid_add_incident_notification`, `grid_update_incident_notification`, `grid_test_incident_notification`, `grid_list_incident_notification_deliveries` | All the provider's accounts, or `filter.accounts` |
| **Direct customer** (one account) | **Configuration** → **AI Notifications** | `agentportal_list_notifications`, `agentportal_add_notification`, `agentportal_update_notification`, `agentportal_test_notification`, `agentportal_list_notification_deliveries` (pass `account`) | That account only |

If unsure which accounts exist, call `list_accounts`. Provider tools need RBAC `notification:manage`.

## 2. Choose the channel

| Channel | Needs | Credential in Fluency | Card buttons |
|---|---|---|---|
| Email | recipient list | none | no |
| Slack | a Slack app owned by the user (provider's app or customer's app) | bot token + signing secret | yes, with Interactivity |
| Teams, **shared bot** (recommended) | the Ingext AISOC app added to the team | none | yes |
| Teams, **own bot** | an Azure Bot in the user's tenant | client secret | yes |
| Teams, **webhook** (account only) | a Teams Workflow URL | the URL | no; each re-run posts a new card |

Card buttons (Close, Contain, Undo) also need the account's response settings; send the user to
`setup-entra-response` for Contain/Undo. Close works without it.

## 3. Channel steps

### Email
Create it yourself (no credential):
- provider: `grid_add_incident_notification` `{name, kind:"email", enabled:false, config:{to:[...], cc?:[...]}, filter}`
- account: `agentportal_add_notification` `{account, endpoint:{kind:"email", name, enabled:false, config:{to:[...]}, filter}}`
Sender: Fluency email by default; Amazon SES only if the site already has an SES sender.

### Slack
User steps (once per workspace):
1. api.slack.com/apps → Create New App → From a manifest, with:
   ```json
   {
     "display_information": { "name": "Ingext AISOC" },
     "features": { "bot_user": { "display_name": "Ingext AISOC", "always_online": true } },
     "oauth_config": { "scopes": { "bot": ["chat:write", "files:write", "channels:read", "groups:read", "users:read", "users:read.email"] } },
     "settings": {
       "interactivity": { "is_enabled": true, "request_url": "https://<Fluency host>/api/slack/interactions" },
       "socket_mode_enabled": false
     }
   }
   ```
   `<Fluency host>` = the site that owns the endpoint (the provider site for provider endpoints).
   `files:write` only for Attach report; Interactivity only for card buttons.
2. Install App → Allow. Copy the **Bot User OAuth Token** (`xoxb-…`, OAuth & Permissions) and the
   **Signing Secret** (Basic Information → App Credentials, 32 lowercase hex).
3. In the channel: `/invite @Ingext AISOC`; channel name → About → **Channel ID** (`C…`/`G…`).
4. In the Fluency form: Kind Slack, Channel ID, Card buttons on, internal notes off for customer
   channels, Bot token + Signing secret, filter, **Enabled off**, Save. Fluency checks the token and
   that the bot is in the channel before saving.

### Teams, shared bot
1. User downloads the **Ingext AISOC app** 1.0.4 ZIP,
   <https://fluency-public.s3.us-east-1.amazonaws.com/installation/ingext-aisoc-teams-app-1_0_4.zip>
   (1.0.4+ works in standard, shared and private channels; the link in the Fluency form may still be
   1.0.3), then Teams → Apps → Manage your apps → Upload an app → Upload a custom app.
2. Adds it to the team: team ⋯ → Manage team → Apps → Get more apps → Ingext AISOC → Add.
3. Channel ⋯ → **Get link to channel**; the user pastes the link to you (it is not a secret).
4. Create it yourself:
   - provider: `grid_add_incident_notification` `{name, kind:"teams", enabled:false, config:{channel_link, shared_bot:true}, filter}`
   - account: `agentportal_add_notification` `{account, endpoint:{kind:"teams", name, enabled:false, config:{mode:"bot", shared_bot:true, channel_link}, filter}}`
No "Upload a custom app": a Teams admin allows custom apps (Teams admin center → Teams apps → Setup
policies) or uploads the ZIP for the org (then under Apps → Built for your org).

### Teams, own bot
User steps: Azure Bot (Free F0, Single Tenant, new App ID) → Configuration → Messaging endpoint
(the callback URL) = the Agent Portal for the Microsoft Entra account's region → Apply → copy App ID → Manage Password → new client secret
(copy **Value**, note expiry) → Channels → Microsoft Teams Commercial → Apply (Healthy). In Fluency:
Mode "Your own bot" (provider: "Provider's own bot"), App ID → **Download the Teams app** (generated,
no credentials) → upload and add to the team as above → Channel link, Tenant ID only if the link has
none or the bot is in another tenant, client secret Value → Save. Rotate the secret before expiry.

| Region | Messaging endpoint |
|---|---|
| United States | `https://agent-rockville.ai.ingext.io/teams/messages` |
| Canada | `https://agent-quebec.ai.ingext.io/teams/messages` |
| Europe | `https://agent-frankfurt.ai.ingext.io/teams/messages` |
| South Africa | `https://agent-joburg.ai.ingext.io/teams/messages` |

Exactly one; a wrong region sends presses and replies to a portal that does not know the account. If
the user does not know the region, have them ask their Fluency contact; do not guess.

### Teams, webhook (account only)
Channel ⋯ → Workflows → "Send webhook alerts to a channel" → name, team, channel → Add workflow →
copy the URL → Fluency form Mode "Webhook (one-way)", Webhook URL, Save. The URL is a password;
create the workflow with a service account.

## 4. Filter

`filter: {classes, min_severity?, rules? (provider), accounts? (provider)}`. Default classes:
`confirmed`, `escalate`. Failed investigations pass every minimum severity. Suggest:

| Use | Filter |
|---|---|
| SOC queue | confirmed + escalate |
| Customer-facing channel | confirmed + escalate, min severity medium, `accounts:[that account]`, show_internal off |
| Audit mailbox | all four classes |

`show_internal` adds the portal link, run time and cost: off in any channel a customer reads.

## 5. Test, then enable

1. Find the endpoint id with the list tool (endpoints the user created in the form included).
2. `grid_test_incident_notification {id}` / `agentportal_test_notification {account, id}`. It really
   posts a TEST card, even while disabled. A provider test is built from one of the covered accounts.
3. **Ask the user to confirm it arrived** in the right channel. Do not enable on a tool success alone.
4. Enable with the update tool (`enabled: true`), or the user flips the Enabled switch.
5. Later checks: the delivery-history tool, or History in the list.

## Failure modes

| Error | Cause | Fix |
|---|---|---|
| `not_in_channel`, `channel_not_found` | bot not invited / wrong ID | `/invite @Ingext AISOC`, copy the ID from About |
| `invalid_auth` | token wrong or app reinstalled | user re-enters bot token **and** signing secret |
| Slack buttons do nothing | no signing secret, Interactivity off, wrong Request URL, Socket Mode on | fix the app settings |
| `AADSTS700016` (own bot) | wrong App ID / tenant | check App ID; set Tenant ID to the bot's tenant |
| Teams posting stopped (own bot) | client secret expired | new secret Value in the form |
| Webhook stopped | workflow owner left / lost licence | recreate with a service account |
| Test works, nothing arrives | disabled, or filter excludes it | check enabled, classes, severity, accounts |
| 409 on add | duplicate name for the owner | pick another name |
