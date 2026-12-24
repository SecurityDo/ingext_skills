#!/usr/bin/env bash
# Create the customer-owned "Ingext AISOC Response" app in an Entra tenant, for the
# Fluency EntraIDResponse integration (AISOC response actions). Run it in Azure Cloud Shell (Bash),
# or in Bash on Linux, macOS or WSL. Self-contained: needs az (signed in to the customer
# tenant) and python3. setup-entra-response.ps1 does the same from PowerShell, without az.
#
# Run as a Global Admin of THAT tenant (it assigns directory roles to the app), signed
# in with:
#   az login --tenant <tenant id or domain> --allow-no-subscriptions
# Azure Cloud Shell works and also has pwsh for the second step,
# setup-aisoc-mailbox.ps1 (the verification mailbox and Exchange permissions).
#
#   ./setup-entra-response.sh <name> [--yes] [--test-user] [--no-r3b] [--ca-report-only]
#                                    [--app-write] [--admin-reset]
#
#   --app-write    adds Application.ReadWrite.All, AppRoleAssignment.ReadWrite.All and
#                  DelegatedPermissionGrant.ReadWrite.All, the permissions to disable a
#                  malicious app, remove its secrets and strip its grants. Not used yet:
#                  no card action contains an app, with or without them. Each can also be
#                  used to give any app more power, so leave them out.
#   --admin-reset  assigns Privileged Authentication Administrator, the role that can
#                  disable and reset ADMIN accounts. Not used yet: the AISOC refuses every
#                  action on an admin account, with or without it, so leave it out. Keep
#                  break-glass accounts in a restricted-management administrative unit:
#                  no app permission reaches them.
#
# Creates, idempotently by display name:
#   - the app "Ingext AISOC Response" (single tenant) and its service principal;
#   - the application permissions below, with admin consent, and the directory role
#     User Administrator (disable / enable users, reset passwords of non-admins);
#   - Exchange.ManageAsApp (the Exchange part is granted by setup-aisoc-mailbox.ps1);
#   - a client secret (12 months);
#   - the security group "AISOC Blocked Sign-in" (not role-assignable);
#   - the Conditional Access policy "AISOC - Block sign-in": block, all cloud apps,
#     for that group only (enabled; --ca-report-only for a dry run);
#   - with --test-user, a cloud test user aisoc-test1@<default domain>.
#
# Output: ~/.config/entra-response/<name>.json (mode 600) holding tenantID, clientId,
# blockGroupId, blockPolicyId, profile, clientSecret, secretExpiry (and the test user's
# password). Nothing secret is printed. Copy the values into Fluency → Configuration →
# Integrations → Add integration → Entra ID Response, then delete the file.
# Keep it running on macOS: Bash 3.2 (an empty array is "unbound" under set -u) and BSD tools
# (date has no -d).
set -euo pipefail

NAME="${1:?usage: $0 <name> [--yes] [--test-user] [--no-r3b] [--ca-report-only] [--app-write] [--admin-reset]}"; shift
TEST_USER=0; R3B=1; CA_STATE=enabled; YES=0; APP_WRITE=0; ADMIN_RESET=0
for a in "$@"; do
  case "$a" in
    --yes) YES=1 ;;
    --test-user) TEST_USER=1 ;;
    --no-r3b) R3B=0 ;;
    --ca-report-only) CA_STATE=enabledForReportingButNotEnforced ;;
    --app-write) APP_WRITE=1 ;;
    --admin-reset) ADMIN_RESET=1 ;;
    *) echo "unknown option $a" >&2; exit 2 ;;
  esac
done

# --- helpers ------------------------------------------------------------------------------
GRAPH=https://graph.microsoft.com/v1.0
GRAPH_APP=00000003-0000-0000-c000-000000000000      # Microsoft Graph
MDE_APP=fc780465-2017-40d4-a0c5-307022471b92        # WindowsDefenderATP
EXO_APP=00000002-0000-0ff1-ce00-000000000000        # Office 365 Exchange Online

# Directory role template ids (Entra built-in roles).
ROLE_USER_ADMIN=fe930be7-5e62-47db-91af-98c3a49a38b1
ROLE_PRIV_AUTH_ADMIN=7be44c8a-adaf-4e2a-84d6-ab2649e08a13

# Checked before anything is created. python3 is run, not just looked up: on macOS the
# command exists without the developer tools behind it.
command -v az >/dev/null || { echo "az (Azure CLI) is not installed" >&2; exit 1; }
python3 -I -c '' 2>/dev/null || { echo "python3 is not installed" >&2; exit 1; }

# confirm_tenant <what>: show the tenant and ask, unless YES=1.
confirm_tenant() {
  TENANT=$(az account show --query tenantId -o tsv)
  DOMAIN=$(az rest --method get --url "$GRAPH/domains" --query "value[?isDefault].id | [0]" -o tsv)
  echo "Tenant $TENANT ($DOMAIN), signed in as $(az account show --query user.name -o tsv)"
  if [ "${YES:-0}" != 1 ]; then
    read -r -p "$1 in THIS tenant? [y/N] " ok
    [ "$ok" = y ] || [ "$ok" = Y ] || { echo "stopped"; exit 1; }
  fi
}

# ensure_app <display name>: sets APP_ID and SP_ID, creating the single-tenant app
# and its service principal when missing.
ensure_app() {
  APP_ID=$(az ad app list --display-name "$1" --query "[0].appId" -o tsv)
  if [ -z "$APP_ID" ]; then
    APP_ID=$(az ad app create --display-name "$1" --sign-in-audience AzureADMyOrg --query appId -o tsv)
    echo "app created: $APP_ID"
  else
    echo "app exists: $APP_ID"
  fi
  SP_ID=$(az ad sp list --filter "appId eq '$APP_ID'" --query "[0].id" -o tsv)
  [ -n "$SP_ID" ] || SP_ID=$(az ad sp create --id "$APP_ID" --query id -o tsv)
}

# grant_roles <resource appId> <permission>...: add each application permission to
# the app and grant admin consent (an app role assignment). Idempotent. Fails when
# the resource has no such permission.
grant_roles() {
  local res_app=$1; shift
  local res_sp have p rid
  res_sp=$(az ad sp list --filter "appId eq '$res_app'" --query "[0].id" -o tsv)
  [ -n "$res_sp" ] || { echo "resource $res_app has no service principal in this tenant" >&2; exit 1; }
  have=$(az rest --method get --url "$GRAPH/servicePrincipals/$SP_ID/appRoleAssignments" \
    --query "value[?resourceId=='$res_sp'].appRoleId" -o tsv)
  for p in "$@"; do
    rid=$(az ad sp show --id "$res_app" --query "appRoles[?value=='$p'].id | [0]" -o tsv)
    [ -n "$rid" ] || { echo "$res_app has no application permission $p" >&2; exit 1; }
    az ad app permission add --id "$APP_ID" --api "$res_app" --api-permissions "$rid=Role" \
      --only-show-errors >/dev/null 2>&1 || true
    if grep -qx "$rid" <<<"$have"; then
      echo "  $p: granted"
    else
      az rest --method post --url "$GRAPH/servicePrincipals/$SP_ID/appRoleAssignments" \
        --headers Content-Type=application/json \
        --body "{\"principalId\":\"$SP_ID\",\"resourceId\":\"$res_sp\",\"appRoleId\":\"$rid\"}" -o none
      echo "  $p: consented"
    fi
  done
}

# assign_dir_role <role template id> <label>: give the app's service principal a
# tenant-wide directory role (permanent, active). Idempotent.
assign_dir_role() {
  local n
  n=$(az rest --method get \
    --url "$GRAPH/roleManagement/directory/roleAssignments?\$filter=principalId eq '$SP_ID' and roleDefinitionId eq '$1'" \
    --query "length(value)" -o tsv)
  if [ "${n:-0}" -gt 0 ]; then
    echo "  role $2: assigned"
  else
    az rest --method post --url "$GRAPH/roleManagement/directory/roleAssignments" \
      --headers Content-Type=application/json \
      --body "{\"principalId\":\"$SP_ID\",\"roleDefinitionId\":\"$1\",\"directoryScopeId\":\"/\"}" -o none
    echo "  role $2: assigned now"
  fi
}

# years_from_now <years>: that date, RFC 3339 UTC. In python3, as date differs between systems.
years_from_now() {
  python3 -I -c '
import datetime, sys
now = datetime.datetime.now(datetime.timezone.utc)
year = now.year + int(sys.argv[1])
try:
    end = now.replace(year=year)
except ValueError:  # 29 February
    end = now.replace(year=year, day=28)
print(end.strftime("%Y-%m-%dT%H:%M:%SZ"))' "$1"
}

# new_secret <years>: append a client secret; sets CRED (JSON) and EXPIRY (RFC 3339). The
# expiry comes first: a failure after the reset would leave a secret nobody has.
new_secret() {
  EXPIRY=$(years_from_now "$1")
  CRED=$(az ad app credential reset --id "$APP_ID" --append --display-name "aisoc-$(date +%Y%m%d)" \
    --years "$1" --only-show-errors -o json)
}

APP_NAME="Ingext AISOC Response"
GROUP_NAME="AISOC Blocked Sign-in"
POLICY_NAME="AISOC - Block sign-in"
OUT_DIR="$HOME/.config/entra-response"
OUT="$OUT_DIR/$NAME.json"

PERMS=(User.Read.All RoleManagement.Read.Directory Policy.Read.All
       User.RevokeSessions.All GroupMember.ReadWrite.All IdentityRiskyUser.ReadWrite.All
       User.EnableDisableAccount.All User-PasswordProfile.ReadWrite.All
       UserAuthMethod-TAP.ReadWrite.All)
[ "$R3B" = 1 ] && PERMS+=(MailboxSettings.ReadWrite UserAuthenticationMethod.ReadWrite.All)
[ "$APP_WRITE" = 1 ] && PERMS+=(Application.ReadWrite.All AppRoleAssignment.ReadWrite.All
                               DelegatedPermissionGrant.ReadWrite.All)
FLAGS=(); [ "$APP_WRITE" = 1 ] && FLAGS+=(app_write); [ "$ADMIN_RESET" = 1 ] && FLAGS+=(admin_reset)

confirm_tenant "Create the AISOC response app"

# --- app + service principal ---------------------------------------------------------
ensure_app "$APP_NAME"

# --- permissions + admin consent, directory roles -------------------------------------
grant_roles "$GRAPH_APP" "${PERMS[@]}"
grant_roles "$EXO_APP" Exchange.ManageAsApp
assign_dir_role "$ROLE_USER_ADMIN" "User Administrator"
[ "$ADMIN_RESET" = 1 ] && assign_dir_role "$ROLE_PRIV_AUTH_ADMIN" "Privileged Authentication Administrator"

# --- block group ------------------------------------------------------------------------
GROUP_ID=$(az ad group list --display-name "$GROUP_NAME" --query "[0].id" -o tsv)
if [ -z "$GROUP_ID" ]; then
  GROUP_ID=$(az ad group create --display-name "$GROUP_NAME" --mail-nickname aisoc-blocked \
    --description "Users blocked by the Ingext AISOC response app; CA policy '$POLICY_NAME'" \
    --query id -o tsv)
  echo "group created: $GROUP_ID"
else
  echo "group exists: $GROUP_ID"
fi

# --- Conditional Access block policy ------------------------------------------------------
POLICY_ID=$(az rest --method get --url "$GRAPH/identity/conditionalAccess/policies" \
  --query "value[?displayName=='$POLICY_NAME'].id | [0]" -o tsv 2>/dev/null || true)
if [ -z "$POLICY_ID" ]; then
  BODY=$(cat <<EOF
{"displayName":"$POLICY_NAME","state":"$CA_STATE",
 "conditions":{"users":{"includeGroups":["$GROUP_ID"]},
               "applications":{"includeApplications":["All"]},
               "clientAppTypes":["all"]},
 "grantControls":{"operator":"OR","builtInControls":["block"]}}
EOF
)
  if POLICY_ID=$(az rest --method post --url "$GRAPH/identity/conditionalAccess/policies" \
        --headers Content-Type=application/json --body "$BODY" --query id -o tsv 2>/tmp/ca.err.$$); then
    echo "CA policy created ($CA_STATE): $POLICY_ID"
  else
    POLICY_ID=""
    echo "Could not create the CA policy ($(head -c 200 /tmp/ca.err.$$))." >&2
    echo "Create it in Entra → Protection → Conditional Access: '$POLICY_NAME', users: group" >&2
    echo "'$GROUP_NAME', target resources: All cloud apps, grant: Block access, On. Then" >&2
    echo "rerun this script (it finds the policy by name)." >&2
  fi
  rm -f /tmp/ca.err.$$
else
  echo "CA policy exists: $POLICY_ID"
fi

# --- test user ---------------------------------------------------------------------------
TU_UPN=""; TU_PW=""
if [ "$TEST_USER" = 1 ]; then
  TU_UPN="aisoc-test1@$DOMAIN"
  if ! az ad user show --id "$TU_UPN" -o none 2>/dev/null; then
    TU_PW="Aisoc-$(openssl rand -hex 12)!"
    az ad user create --display-name "AISOC Test 1" --user-principal-name "$TU_UPN" \
      --password "$TU_PW" --force-change-password-next-sign-in false -o none
    echo "test user created: $TU_UPN"
  else
    echo "test user exists: $TU_UPN (password unchanged, not in the output file)"
  fi
fi

# --- secret + output file ----------------------------------------------------------------
mkdir -p "$OUT_DIR"; chmod 700 "$OUT_DIR"
umask 077
new_secret 1
CRED="$CRED" TENANT="$TENANT" DOMAIN="$DOMAIN" APP_ID="$APP_ID" SP_ID="$SP_ID" \
GROUP_ID="$GROUP_ID" POLICY_ID="$POLICY_ID" PERMS="${PERMS[*]}" EXPIRY="$EXPIRY" FLAGS="${FLAGS[*]-}" \
TU_UPN="$TU_UPN" TU_PW="$TU_PW" python3 -I - "$OUT" <<'PY'
import json, os, sys
e = os.environ
prev = {}
if os.path.exists(sys.argv[1]):
    prev = json.load(open(sys.argv[1]))       # keep the mailbox fields of an earlier run
out = {"tenantID": e["TENANT"], "domain": e["DOMAIN"], "clientId": e["APP_ID"],
       "servicePrincipalId": e["SP_ID"], "blockGroupId": e["GROUP_ID"],
       "blockPolicyId": e["POLICY_ID"], "profile": "directory_role",
       "flags": e["FLAGS"].split(),
       "permissions": e["PERMS"].split(), "clientSecret": json.loads(e["CRED"])["password"],
       "secretExpiry": e["EXPIRY"]}
for k in ("mailbox", "mailboxDisplayName"):
    if prev.get(k):
        out[k] = prev[k]
if e["TU_UPN"]:
    out["testUser"] = {"upn": e["TU_UPN"], "password": e["TU_PW"] or None}
open(sys.argv[1], "w").write(json.dumps(out, indent=2) + "\n")
PY
unset CRED TU_PW
chmod 600 "$OUT"
echo
echo "Done. Wrote $OUT (secret inside; expires $EXPIRY)."
echo "Next (optional, verification mail): pwsh ./setup-aisoc-mailbox.ps1 -Name $NAME -Mailbox <address>"
echo "[-DisplayName <name>]. Then copy the values into the Fluency Entra ID Response"
echo "integration (jq 'del(.clientSecret)' $OUT shows them) and delete the file."
