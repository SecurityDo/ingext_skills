# Shared helpers for the AISOC response setup scripts (sourced, not run).
# Needs: az (signed in to the customer tenant), python3.

GRAPH=https://graph.microsoft.com/v1.0
GRAPH_APP=00000003-0000-0000-c000-000000000000      # Microsoft Graph
MDE_APP=fc780465-2017-40d4-a0c5-307022471b92        # WindowsDefenderATP
EXO_APP=00000002-0000-0ff1-ce00-000000000000        # Office 365 Exchange Online

# Directory role template ids (Entra built-in roles).
ROLE_USER_ADMIN=fe930be7-5e62-47db-91af-98c3a49a38b1
ROLE_PRIV_AUTH_ADMIN=7be44c8a-adaf-4e2a-84d6-ab2649e08a13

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

# new_secret <years>: append a client secret; sets CRED (JSON) and EXPIRY (RFC 3339).
new_secret() {
  CRED=$(az ad app credential reset --id "$APP_ID" --append --display-name "aisoc-$(date +%Y%m%d)" \
    --years "$1" --only-show-errors -o json)
  EXPIRY=$(date -u -d "+$1 year" +%Y-%m-%dT%H:%M:%SZ)
}
