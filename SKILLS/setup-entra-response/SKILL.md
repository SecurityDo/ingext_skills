---
name: setup-entra-response
version: 1.0.0
description: >-
  Set up AISOC response actions on Microsoft Entra ID (the optional EntraIDResponse integration):
  the customer-owned "Ingext AISOC Response" app with fixed Graph application permissions and admin
  consent, the "AISOC Blocked Sign-in" security group and the "AISOC - Block sign-in" Conditional
  Access policy, all created by the bundled Cloud Shell script; then the Fluency Incident Response
  page (Add integration field mapping, response mode Off/Recommend/Confirm, approvers) and the
  read-only self-test (entra_response_check). Covers requirements (Entra ID P1, P2 for mark
  compromised, admin roles, notifications with card buttons), what Contain/Undo do, protected
  accounts, secret rotation, CA-as-code, and turning it off. Triggers: "set up AISOC response",
  "enable Contain on the cards", "EntraIDResponse integration", "let AISOC block compromised users",
  "response actions self-test failing".
---

# Set up EntraIDResponse (AISOC response actions)

With this integration an **approver** can press **Contain** on an AISOC Slack/Teams card and Fluency
runs, in the customer's Entra tenant: mark compromised (P2) → revoke sessions → add the user to the
block group (the customer's CA policy blocks sign-in) → turn off the attacker's inbox rule. **Undo**
reverses what can be reversed. Nothing runs without a person pressing. The user guide with
screenshots is "AISOC Response: EntraIDResponse Setup Guide".

> **What you (Claude) do and do not do.** The customer's admin runs the script and fills the Fluency
> form. You check requirements, hand over exact commands, explain the field mapping, then run
> `entra_response_check` and explain the result. **Never ask for or accept the client secret in the
> chat**; it goes from Cloud Shell straight into the Fluency form. Never suggest broader permissions
> than the set below.

## 1. Requirements (check each with the user)

| Need | Why | Without it |
|---|---|---|
| AISOC notifications to Slack/Teams with **Card buttons** on | the buttons live on the cards | run `setup-aisoc-notifications` first |
| **Entra ID P1** | Conditional Access does the blocking | revoke only; or the `directory_role` profile |
| Entra ID P2 (optional) | mark compromised | that action shows "No" in the self-test (expected) |
| Admin: Global Admin, or Privileged Role Admin + Application Admin + Conditional Access Admin | create the app, consent, create the CA policy | the script stops or prints manual CA steps |
| Fluency admin on the site | add the integration, set approvers | |
| Break-glass accounts in a **restricted management administrative unit** | Graph application permissions do not apply there | recommended, not required |

## 2. Run the script (customer, Azure Cloud Shell → Bash)

```bash
curl -fsSLO https://raw.githubusercontent.com/SecurityDo/ingext_skills/master/SKILLS/setup-entra-response/scripts/setup-entra-response.sh
chmod +x setup-entra-response.sh
./setup-entra-response.sh <name>          # e.g. contoso; confirm the tenant, answer y
jq 'del(.clientSecret)' ~/.config/entra-response/<name>.json
jq -r .clientSecret ~/.config/entra-response/<name>.json   # paste into Fluency only
```

Idempotent by display name. Options: `--no-r3b` (no mailbox / MFA permissions), `--ca-report-only`
(policy in report-only; block stays unavailable until it is turned On). The script is in this skill's
`scripts/`.

It creates:

| Object | Name | Detail |
|---|---|---|
| App + service principal | Ingext AISOC Response | single tenant; secret `aisoc-<date>`, 12 months |
| Security group | AISOC Blocked Sign-in | not role-assignable, starts empty |
| CA policy | AISOC - Block sign-in | block, all resources, all client apps, that group only, On |

Graph application permissions (admin consent): `User.Read.All`, `RoleManagement.Read.Directory`,
`Policy.Read.All` (pre-checks), `User.RevokeSessions.All`, `GroupMember.ReadWrite.All`,
`IdentityRiskyUser.ReadWrite.All`, and unless `--no-r3b`: `MailboxSettings.ReadWrite`,
`UserAuthenticationMethod.ReadWrite.All`. The app only reads CA policies; Fluency only ever writes
the one group stored in the integration.

If the CA policy fails (missing role), the script prints manual steps; after creating it in Entra
(Conditional Access → Policies → New policy, as in the table), rerun the script.

## 3. Fluency form (customer)

Configuration → **Incident Response** → **Add integration**:

| Field | From the script output |
|---|---|
| Name | any, e.g. `contoso-entra-response` |
| Entra tenant ID | `tenantID` |
| Application (client) ID | `clientId` |
| Block group object ID | `blockGroupId` |
| Conditional Access policy ID | `blockPolicyId` |
| Permission profile | **Permissions only** (User Administrator only if that role is assigned to the app) |
| Client secret value | `clientSecret` (the Value, not the Secret ID) |
| Client secret expiry (UTC) | `secretExpiry` |

Save, then `rm ~/.config/entra-response/<name>.json` in Cloud Shell.

## 4. Self-test, mode, approvers

1. Run `entra_response_check {account}` (or the user presses **Check now**). Read-only. Explain each
   action that is not available:

   | Result | Meaning | Fix |
   |---|---|---|
   | no token | wrong tenant/client ID or secret, or secret expired | re-enter the secret (Edit Secret) |
   | permission missing | consent not granted or `--no-r3b` | rerun the script |
   | block_signin unavailable | policy off, report-only, excludes the group, not all resources, or deleted | turn it On / restore it |
   | confirm_compromised unavailable, 403 not licensed | no Entra ID P2 | expected |
   | secret expires in < 30 days | rotation due | section 5 |

2. **Response mode**: Off (no actions) · Recommend (actions as text, nothing pressable) · Confirm
   (Contain/Undo buttons). Suggest Recommend for a week, then Confirm.
3. **Approvers**: emails, one per line, up to 50; empty or "Anyone verified in the channel" = any
   channel member. They also govern Close.

## 5. Operating notes

- Contain only appears on new cards for compromise verdicts in Confirm mode; not on tests, failed
  runs or closing verdicts. Before each run Fluency re-checks the block policy and refuses if it is
  broken.
- Never touched: privileged admins, role-assignable group members, restricted-management AU members.
- Revoked sessions cannot be undone; the block, risk and inbox rule can.
- **Rotate yearly**: Entra → app → Certificates & secrets → New client secret → Fluency Edit Secret
  (value + expiry) → Check now → delete the old secret. Rerunning the script also adds a new secret.
- **CA as code**: add *AISOC - Block sign-in* to their repo (rename allowed, tracked by ID); a tool
  that deletes or narrows it disables blocking until restored.
- **Off**: mode Off stops offering actions at once; delete the integration and the app to remove
  access entirely.
