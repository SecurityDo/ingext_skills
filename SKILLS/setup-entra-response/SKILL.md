---
name: setup-entra-response
version: 1.2.0
description: >-
  Set up AISOC response actions on Microsoft Entra ID (the optional EntraIDResponse integration):
  the customer-owned "Ingext AISOC Response" app with Graph application permissions, admin
  consent and the User Administrator role, the "AISOC Blocked Sign-in" security group and the
  "AISOC - Block sign-in" Conditional Access policy, all created by the bundled Bash or PowerShell script;
  optionally the AISOC verification mailbox (bundled PowerShell script, Exchange RBAC scoped to one
  shared mailbox) and the opt-in setup options app_write / admin_reset; then the Fluency integration
  form, response mode copilot/after_hours, approvers, and the read-only self-test
  (entra_response_check). Covers requirements (P1, P2, admin roles, card buttons), Contain/Undo,
  protected accounts, secret rotation and turning it off. Triggers: "set up AISOC response", "install the EntraIDResponse
  integration", "enable Contain on the cards", "let AISOC block compromised users", "set up the
  verification mailbox", "response self-test failing".
---

# Set up EntraIDResponse (AISOC response actions)

With this integration an **approver** can press **Contain** on an AISOC Slack/Teams card and Fluency
runs, in the customer's Entra tenant: mark compromised (P2) → revoke sessions → add the user to the
block group (the customer's CA policy blocks sign-in) → turn off the attacker's inbox rule. **Undo**
reverses what can be reversed. Nothing runs without a person pressing. The user guide with
screenshots is "AISOC Response: EntraIDResponse Setup Guide".

> **What you (Claude) do and do not do.** The customer's admin runs the scripts and fills the
> Fluency form. You check requirements, hand over exact commands, explain the field mapping, then run
> `entra_response_check` and explain the result. **Never ask for or accept the client secret in the
> chat**; it goes from the script's output file straight into the Fluency form. Never suggest broader permissions
> than the set below, and never add `--app-write` or `--admin-reset` (`-AppWrite`, `-AdminReset`) unless the customer asks for
> them after reading what they grant (section 2).

## 1. Requirements (check each with the user)

| Need | Why | Without it |
|---|---|---|
| AISOC notifications to Slack/Teams with **Card buttons** on | the buttons live on the cards | run `setup-aisoc-notifications` first |
| **Entra ID P1** | Conditional Access does the blocking | none: the self-test fails, so cards offer no actions |
| Entra ID P2 (optional) | mark compromised | that action shows "No" in the self-test (expected) |
| **Global Admin**, or Privileged Role Admin + Application Admin + Conditional Access Admin | create the app, consent, assign User Administrator to it, create the CA policy | the script stops or prints manual CA steps |
| Exchange admin (only for the verification mailbox) | shared mailbox + Exchange RBAC for Applications | no verification mail; everything else works |
| Fluency admin on the site | add the integration, set approvers | |
| Break-glass accounts in a **restricted management administrative unit** | Graph application permissions and directory roles do not reach them | recommended, not required |

## 2. Run the setup script (customer)

Two versions create the same objects by the same names and write the same output file, so either can
rerun after the other. Use the PowerShell one when the tenant has no Azure subscription (Cloud Shell
asks for one) or the admin works on Windows; ask which they prefer otherwise.

**Azure Cloud Shell → Bash** (also Bash on Linux, macOS or WSL with `az`, `python3` and `jq`, after
`az login --tenant <domain> --allow-no-subscriptions`):

```bash
base=https://raw.githubusercontent.com/SecurityDo/ingext_skills/master/SKILLS/setup-entra-response/scripts
curl -fsSLO $base/setup-entra-response.sh -O $base/setup-aisoc-mailbox.ps1
chmod +x setup-entra-response.sh
./setup-entra-response.sh <name>          # e.g. contoso; confirm the tenant, answer y
jq 'del(.clientSecret)' ~/.config/entra-response/<name>.json
```

**PowerShell 7 on Windows, Linux or macOS** (no Azure CLI, no subscription):

```powershell
Install-Module Microsoft.Graph.Authentication -Scope CurrentUser
$base = 'https://raw.githubusercontent.com/SecurityDo/ingext_skills/master/SKILLS/setup-entra-response/scripts'
Invoke-WebRequest "$base/setup-entra-response.ps1" -OutFile setup-entra-response.ps1
Invoke-WebRequest "$base/setup-aisoc-mailbox.ps1" -OutFile setup-aisoc-mailbox.ps1
pwsh ./setup-entra-response.ps1 -Name <name>          # sign in, confirm the tenant, answer y
```

It signs in to **Microsoft Graph Command Line Tools** and asks the admin to consent to the delegated
permissions it uses for the run; "Consent on behalf of your organization" is not needed. `-Device`
signs in with a code (no browser on the machine); `-Tenant <domain>` picks the tenant when the
admin's account is a guest there. It prints the values for the form, all but the secret.

Idempotent by display name; a rerun adds a fresh secret and
keeps the mailbox fields of an earlier run. Options (PowerShell: `-NoR3b`, `-CaReportOnly`, `-AppWrite`,
`-AdminReset`, `-TestUser`):

| Option | Effect |
|---|---|
| `--no-r3b` | leaves out `MailboxSettings.ReadWrite` and `UserAuthenticationMethod.ReadWrite.All` (no inbox-rule or MFA-method actions) |
| `--ca-report-only` | creates the policy in report-only; the self-test fails and cards offer no response actions until it is turned On |
| `--app-write` | **opt-in, high power, not used yet**: `Application.ReadWrite.All`, `AppRoleAssignment.ReadWrite.All`, `DelegatedPermissionGrant.ReadWrite.All`, the permissions to disable a malicious app, remove its secrets and strip its grants. Each of these can also give any app more power, and no card action uses them: with or without the option, the customer contains an app by hand in the Entra admin center. Recommend leaving it out |
| `--admin-reset` | **opt-in, high power, not used yet**: assigns Privileged Authentication Administrator, the role that can disable and reset **admin** accounts. It does not let AISOC act on an admin: every action on an admin account is refused, with or without it. Recommend leaving it out |
| `--test-user` | creates a cloud test user `aisoc-test1@<default domain>` for a first trial |

It creates:

| Object | Name | Detail |
|---|---|---|
| App + service principal | Ingext AISOC Response | single tenant; secret `aisoc-<date>`, 12 months |
| Directory role on the app | User Administrator | disable/enable users, reset passwords of non-admins (Privileged Authentication Administrator too with `--admin-reset`) |
| Security group | AISOC Blocked Sign-in | not role-assignable, starts empty |
| CA policy | AISOC - Block sign-in | block, all resources, all client apps, that group only, On |

Graph application permissions (admin consent): `User.Read.All`, `RoleManagement.Read.Directory`,
`Policy.Read.All` (pre-checks), `User.RevokeSessions.All`, `GroupMember.ReadWrite.All`,
`IdentityRiskyUser.ReadWrite.All`, `User.EnableDisableAccount.All`,
`User-PasswordProfile.ReadWrite.All`, `UserAuthMethod-TAP.ReadWrite.All`; unless `--no-r3b`:
`MailboxSettings.ReadWrite`, `UserAuthenticationMethod.ReadWrite.All`; plus `Exchange.ManageAsApp`
(Office 365 Exchange Online). The app only reads CA policies; Fluency only ever writes the one group
stored in the integration. The app gets **no** tenant-wide `Mail.*` permission.

If the CA policy fails (missing role), the script prints manual steps; after creating it in Entra
(Conditional Access → Policies → New policy, as in the table), rerun the script.

## 3. Verification mailbox (optional, customer)

The AISOC can email a user "was this you?" from a mailbox in the customer's own domain, so the mail is
internal and a reply closes many tickets. Skip this section to run without verification mail.

```powershell
pwsh ./setup-aisoc-mailbox.ps1 -Name <name> -Mailbox fluency-soc@<domain> [-DisplayName "Fluency SOC"]
```

Run after section 2, on the same machine (it reads that script's output file), as an Exchange admin,
with the same `<name>`. Cloud Shell has what it needs; elsewhere, first
`Install-Module ExchangeOnlineManagement -Scope CurrentUser`. Idempotent. It creates the shared
mailbox (no licence), registers the app in Exchange, and grants `Application Mail.Send` +
`Application Mail.ReadWrite` on **that mailbox only** (Exchange RBAC for Applications, a management
scope holding one mailbox). Unless `-NoExchangeActions`, it also adds the app to the role group
"AISOC Response" (Mail Recipients, Transport Rules) to remove attacker forwarding, delegates and
transport rules. It writes `mailbox` and `mailboxDisplayName` into the same JSON file. Use `-Device`
on a machine without a browser.

## 4. Fluency form (customer)

Set the **Approvers** first (section 5, item 3; same page, no integration needed): until people are named,
anyone in the channel can press Contain as soon as the self-test passes.

Configuration → **Incident Response** → **Add integration** (or Configuration → **Integrations** →
**Add integration**) → **Entra ID Response**:

| Field | From `~/.config/entra-response/<name>.json` |
|---|---|
| Name | any, e.g. `contoso-entra-response` |
| Entra tenant ID | `tenantID` |
| Application (client) ID | `clientId` |
| Containment > Block group object ID | `blockGroupId` |
| Containment > Conditional Access policy ID | `blockPolicyId` |
| Containment > Permission profile | change it to **With User Administrator** (`profile: directory_role`; the script assigns that role); the form opens on Permissions only |
| Containment > Setup options | `flags`: pick `app_write` and/or `admin_reset`, only those the script was run with; none otherwise |
| Verification mail > Verification mailbox | `mailbox` (leave empty if section 3 was skipped) |
| Verification mail > Mailbox display name | `mailboxDisplayName`; type it, the gray text is only an example |
| Client secret expiry (UTC) | `secretExpiry` |
| Client secret value | `jq -r .clientSecret ~/.config/entra-response/<name>.json`, or in PowerShell `(Get-Content ~/.config/entra-response/<name>.json -Raw \| ConvertFrom-Json).clientSecret` (the Value, not the Secret ID); paste into Fluency only |

Save, then delete the output file where the script ran: `rm ~/.config/entra-response/<name>.json`
(also works in PowerShell).

## 5. Self-test, mode, approvers

1. Run `entra_response_check {account}` (or the user presses **Check now**). Read-only. Explain each
   item that is not available:

   | Result | Meaning | Fix |
   |---|---|---|
   | no token | wrong tenant/client ID or secret, or secret expired | re-enter the secret (Edit Secret) |
   | permission missing | consent not granted, or `--no-r3b` | rerun the script |
   | block_signin unavailable | policy off, report-only, excludes the group, not all resources, or deleted | turn it On / restore it |
   | confirm_compromised unavailable, 403 not licensed | no Entra ID P2 | expected |
   | verify_mail unavailable | no mailbox in the integration, mailbox not readable, or the app holds a tenant-wide `Mail.*` permission (not scoped) | run section 3; remove any `Mail.*` Graph permission from the app |
   | disable_user / reset_password / create_tap unavailable | User Administrator not assigned, or a permission missing | rerun the script |
   | admin_targets unavailable | no `--admin-reset` | expected; AISOC refuses admin accounts either way |
   | app_containment unavailable | no `--app-write` | expected; no card action contains an app either way |
   | secret expires in < 30 days | rotation due | section 6 |

   The cards run revoke sessions, block sign-in, mark compromised and turn off the inbox rule.
   The self-test also reports disable, reset password, temporary access pass, admin targets and app
   containment, so the permissions are in place before those actions reach the cards; say so if
   the customer asks why they don't see them yet.

2. **Response mode**: `copilot` (default; every step waits for an approver) or `after_hours`
   (steps sorted into Inquire / Soft / Hard tiers for outside business hours; each still waits for
   an approver). An account once set to Off, Recommend or Confirm counts as `copilot`.
3. **Approvers**: emails or Entra object IDs, one per line, up to 50; empty or "Anyone verified in
   the channel" = any channel member. They also govern Close.

## 6. Operating notes

- Contain only appears on new cards for verdicts that found a compromise or need the user's
  confirmation, while the self-test passes; not on tests, failed runs or closing verdicts. Before each run Fluency re-checks the block policy and refuses if it is
  broken.
- Never touched, whatever options the script was run with: admins (any active or eligible directory
  role), role-assignable group members, guests, restricted-management AU members. The customer
  contains an admin by hand in the Entra admin center.
- Revoked sessions cannot be undone; the block, risk and inbox rule can.
- **Rotate yearly**: Entra → app → Certificates & secrets → New client secret → Fluency Edit Secret
  (value + expiry) → Check now → delete the old secret. Rerunning the script also adds a new secret.
- **CA as code**: add *AISOC - Block sign-in* to their repo (rename allowed, tracked by ID); a tool
  that deletes or narrows it disables blocking until restored.
- **Off**: delete the integration and press Check now: cards stop offering actions. Delete the app, the mailbox's
  management scope and role assignments, and the "AISOC Response" role group to remove access
  entirely.
