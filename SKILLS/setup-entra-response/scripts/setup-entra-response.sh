#!/usr/bin/env bash
# Create the customer-owned "Ingext AISOC Response" app in an Entra tenant, for the
# Fluency EntraIDResponse integration (AISOC response actions). Run it in Azure Cloud Shell (Bash).
#
# Run as an admin of THAT tenant (Global Admin, or Privileged Role Admin + Application
# Admin + Conditional Access Admin), signed in with:
#   az login --tenant <tenant id or domain> --allow-no-subscriptions
#
#   ./setup-entra-response.sh <name> [--yes] [--test-user] [--no-r3b] [--ca-report-only]
#
# Creates, idempotently by display name:
#   - the app "Ingext AISOC Response" (single tenant) and its service principal;
#   - the basic application permissions below, with admin consent;
#   - a client secret (12 months);
#   - the security group "AISOC Blocked Sign-in" (not role-assignable);
#   - the Conditional Access policy "AISOC - Block sign-in": block, all cloud apps,
#     for that group only (enabled; --ca-report-only for a dry run);
#   - with --test-user, a cloud test user aisoc-test1@<default domain>.
#
# Output: ~/.config/entra-response/<name>.json (mode 600) holding tenantID, clientId,
# blockGroupId, blockPolicyId, profile, clientSecret, secretExpiry (and the test user's
# password). Nothing secret is printed. Copy the values into Fluency → Configuration →
# Incident Response → Add integration, then delete the file.
set -euo pipefail

NAME="${1:?usage: $0 <name> [--test-user] [--no-r3b] [--ca-report-only]}"; shift
TEST_USER=0; R3B=1; CA_STATE=enabled; YES=0
for a in "$@"; do
  case "$a" in
    --yes) YES=1 ;;
    --test-user) TEST_USER=1 ;;
    --no-r3b) R3B=0 ;;
    --ca-report-only) CA_STATE=enabledForReportingButNotEnforced ;;
    *) echo "unknown option $a" >&2; exit 2 ;;
  esac
done

APP_NAME="Ingext AISOC Response"
GROUP_NAME="AISOC Blocked Sign-in"
POLICY_NAME="AISOC - Block sign-in"
GRAPH_APP=00000003-0000-0000-c000-000000000000
GRAPH=https://graph.microsoft.com/v1.0
OUT_DIR="$HOME/.config/entra-response"
OUT="$OUT_DIR/$NAME.json"

PERMS=(User.Read.All RoleManagement.Read.Directory Policy.Read.All
       User.RevokeSessions.All GroupMember.ReadWrite.All IdentityRiskyUser.ReadWrite.All)
[ "$R3B" = 1 ] && PERMS+=(MailboxSettings.ReadWrite UserAuthenticationMethod.ReadWrite.All)

TENANT=$(az account show --query tenantId -o tsv)
DOMAIN=$(az rest --method get --url "$GRAPH/domains" --query "value[?isDefault].id | [0]" -o tsv)
echo "Tenant $TENANT ($DOMAIN), signed in as $(az account show --query user.name -o tsv)"
if [ "$YES" != 1 ]; then
  read -r -p "Create the AISOC response app in THIS tenant? [y/N] " ok
  [ "$ok" = y ] || [ "$ok" = Y ] || { echo "stopped"; exit 1; }
fi

# --- app + service principal ---------------------------------------------------------
APP_ID=$(az ad app list --display-name "$APP_NAME" --query "[0].appId" -o tsv)
if [ -z "$APP_ID" ]; then
  APP_ID=$(az ad app create --display-name "$APP_NAME" --sign-in-audience AzureADMyOrg \
    --query appId -o tsv)
  echo "app created: $APP_ID"
else
  echo "app exists: $APP_ID"
fi
SP_ID=$(az ad sp list --filter "appId eq '$APP_ID'" --query "[0].id" -o tsv)
[ -n "$SP_ID" ] || SP_ID=$(az ad sp create --id "$APP_ID" --query id -o tsv)
GRAPH_SP=$(az ad sp list --filter "appId eq '$GRAPH_APP'" --query "[0].id" -o tsv)

# --- permissions + admin consent (app role assignments) --------------------------------
HAVE=$(az rest --method get --url "$GRAPH/servicePrincipals/$SP_ID/appRoleAssignments" \
  --query "value[].appRoleId" -o tsv)
for p in "${PERMS[@]}"; do
  RID=$(az ad sp show --id "$GRAPH_APP" --query "appRoles[?value=='$p'].id | [0]" -o tsv)
  [ -n "$RID" ] || { echo "Graph has no application permission $p" >&2; exit 1; }
  az ad app permission add --id "$APP_ID" --api "$GRAPH_APP" --api-permissions "$RID=Role" \
    --only-show-errors >/dev/null 2>&1 || true
  if grep -qx "$RID" <<<"$HAVE"; then
    echo "  $p: granted"
  else
    az rest --method post --url "$GRAPH/servicePrincipals/$SP_ID/appRoleAssignments" \
      --headers Content-Type=application/json \
      --body "{\"principalId\":\"$SP_ID\",\"resourceId\":\"$GRAPH_SP\",\"appRoleId\":\"$RID\"}" \
      -o none
    echo "  $p: consented"
  fi
done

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
CRED=$(az ad app credential reset --id "$APP_ID" --append --display-name "aisoc-$(date +%Y%m%d)" \
  --years 1 --only-show-errors -o json)
EXPIRY=$(date -u -d '+1 year' +%Y-%m-%dT%H:%M:%SZ)
CRED="$CRED" TENANT="$TENANT" DOMAIN="$DOMAIN" APP_ID="$APP_ID" SP_ID="$SP_ID" \
GROUP_ID="$GROUP_ID" POLICY_ID="$POLICY_ID" PERMS="${PERMS[*]}" EXPIRY="$EXPIRY" \
TU_UPN="$TU_UPN" TU_PW="$TU_PW" python3 -I - "$OUT" <<'PY'
import json, os, sys
e = os.environ
out = {"tenantID": e["TENANT"], "domain": e["DOMAIN"], "clientId": e["APP_ID"],
       "servicePrincipalId": e["SP_ID"], "blockGroupId": e["GROUP_ID"],
       "blockPolicyId": e["POLICY_ID"], "profile": "permission_only",
       "permissions": e["PERMS"].split(), "clientSecret": json.loads(e["CRED"])["password"],
       "secretExpiry": e["EXPIRY"]}
if e["TU_UPN"]:
    out["testUser"] = {"upn": e["TU_UPN"], "password": e["TU_PW"] or None}
open(sys.argv[1], "w").write(json.dumps(out, indent=2) + "\n")
PY
unset CRED TU_PW
chmod 600 "$OUT"
echo
echo "Done. Wrote $OUT (secret inside; expires $EXPIRY)."
echo "IDs:    jq 'del(.clientSecret)' $OUT"
echo "Secret: jq -r .clientSecret $OUT   (paste into Fluency, then: rm $OUT)"
