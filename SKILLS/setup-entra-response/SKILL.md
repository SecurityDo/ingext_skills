---
name: setup-entra-response
version: 1.1.2
description: >-
  Set up AISOC response actions on Microsoft Entra ID (the optional EntraIDResponse integration):
  the customer-owned "Ingext AISOC Response" app with fixed Graph application permissions, admin
  consent and the User Administrator role, the "AISOC Blocked Sign-in" security group and the
  "AISOC - Block sign-in" Conditional Access policy, all created by the bundled Cloud Shell script;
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
> chat**; it goes from Cloud Shell straight into the Fluency form. Never suggest broader permissions
> than the set below, and never add `--app-write` or `--admin-reset` unless the customer asks for
> them after reading what they grant (section 2).

## 1. Requirements (check each with the user)

| Need | Why | Without it |
|---|---|---|
| AISOC notifications to Slack/Teams with **Card buttons** on | the buttons live on the cards | run `setup-aisoc-notifications` first |
| **Entra ID P1** | Conditional Access does the blocking | revoke only |
| Entra ID P2 (optional) | mark compromised | that action shows "No" in the self-test (expected) |
| **Global Admin**, or Privileged Role Admin + Application Admin + Conditional Access Admin | create the app, consent, assign User Administrator to it, create the CA policy | the script stops or prints manual CA steps |
| Exchange admin (only for the verification mailbox) | shared mailbox + Exchange RBAC for Applications | no verification mail; everything else works |
| Fluency admin on the site | add the integration, set approvers | |
| Break-glass accounts in a **restricted management administrative unit** | Graph application permissions and directory roles do not reach them | recommended, not required |

## 2. Run the setup script (customer, Azure Cloud Shell → Bash)

```bash
base=https://raw.githubusercontent.com/SecurityDo/ingext_skills/master/SKILLS/setup-entra-response/scripts
curl -fsSLO $base/setup-entra-response.sh -O $base/setup-aisoc-mailbox.ps1
chmod +x setup-entra-response.sh
./setup-entra-response.sh <name>          # e.g. contoso; confirm the tenant, answer y
jq 'del(.clientSecret)' ~/.config/entra-response/<name>.json
```

Idempotent by display name; a rerun adds a fresh secret and
keeps the mailbox fields of an earlier run. Options:

| Option | Effect |
|---|---|
| `--no-r3b` | leaves out `MailboxSettings.ReadWrite` and `UserAuthenticationMethod.ReadWrite.All` (no inbox-rule or MFA-method actions) |
| `--ca-report-only` | creates the policy in report-only; block stays unavailable until it is turned On |
| `--app-write` | **opt-in, high power**: `Application.ReadWrite.All`, `AppRoleAssignment.ReadWrite.All`, `DelegatedPermissionGrant.ReadWrite.All`, to disable a malicious app, remove its secrets and strip its grants. Each of these can also give any app more power. Without it the card tells the customer how to contain an app by hand |
| `--admin-reset` | **opt-in, high power**: assigns Privileged Authentication Administrator, to disable and reset **admin** accounts. Without it admins are contained by revoke + the block group only |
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

## 3. Verification mailbox (optional, customer, Cloud Shell → PowerShell)

The AISOC can email a user "was this you?" from a mailbox in the customer's own domain, so the mail is
internal and a reply closes many tickets. Skip this section to run without verification mail.

```powershell
pwsh ./setup-aisoc-mailbox.ps1 -Name <name> -Mailbox fluency-soc@<domain> [-DisplayName "Fluency SOC"]
```

Run after section 2, as an Exchange admin, with the same `<name>`. Idempotent. It creates the shared
mailbox (no licence), registers the app in Exchange, and grants `Application Mail.Send` +
`Application Mail.ReadWrite` on **that mailbox only** (Exchange RBAC for Applications, a management
scope holding one mailbox). Unless `-NoExchangeActions`, it also adds the app to the role group
"AISOC Response" (Mail Recipients, Transport Rules) to remove attacker forwarding, delegates and
transport rules. It writes `mailbox` and `mailboxDisplayName` into the same JSON file. Use `-Device`
on a machine without a browser.

## 4. Fluency form (customer)

Configuration → **Incident Response** → **Add integration** (or Configuration → **Integrations** →
**Add integration**) → **Entra ID Response**:

| Field | From `~/.config/entra-response/<name>.json` |
|---|---|
| Name | any, e.g. `contoso-entra-response` |
| Entra tenant ID | `tenantID` |
| Application (client) ID | `clientId` |
| Containment > Block group object ID | `blockGroupId` |
| Containment > Conditional Access policy ID | `blockPolicyId` |
| Containment > Permission profile | **With User Administrator** (`profile: directory_role`; the script assigns that role) |
| Containment > Setup options | `flags`: pick `app_write` and/or `admin_reset`, only those the script was run with; none otherwise |
| Verification mail > Verification mailbox | `mailbox` (leave empty if section 3 was skipped) |
| Verification mail > Mailbox display name | `mailboxDisplayName` |
| Client secret expiry (UTC) | `secretExpiry` |
| Client secret value | `jq -r .clientSecret ~/.config/entra-response/<name>.json` (the Value, not the Secret ID); paste into Fluency only |

Save, then `rm ~/.config/entra-response/<name>.json` in Cloud Shell.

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
   | admin_targets unavailable | no `--admin-reset` | expected unless the customer opted in |
   | app_containment unavailable | no `--app-write` | expected unless the customer opted in |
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
- Never touched: privileged admins (unless `--admin-reset`), role-assignable group members,
  restricted-management AU members.
- Revoked sessions cannot be undone; the block, risk and inbox rule can.
- **Rotate yearly**: Entra → app → Certificates & secrets → New client secret → Fluency Edit Secret
  (value + expiry) → Check now → delete the old secret. Rerunning the script also adds a new secret.
- **CA as code**: add *AISOC - Block sign-in* to their repo (rename allowed, tracked by ID); a tool
  that deletes or narrows it disables blocking until restored.
- **Off**: delete the integration and press Check now: cards stop offering actions. Delete the app, the mailbox's
  management scope and role assignments, and the "AISOC Response" role group to remove access
  entirely.
