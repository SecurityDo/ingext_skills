<#
Create the customer-owned "Ingext AISOC Response" app in an Entra tenant, for the
Fluency EntraIDResponse integration (AISOC response actions). The PowerShell version of
setup-entra-response.sh: same objects, same names, same output file, so either script can
rerun after the other. Runs on Windows, Linux and macOS, and needs no Azure CLI and no
Azure subscription, only the Microsoft.Graph.Authentication module:

  Install-Module Microsoft.Graph.Authentication -Scope CurrentUser

Run as a Global Admin of THAT tenant (it assigns directory roles to the app):

  pwsh ./setup-entra-response.ps1 -Name contoso [-Tenant contoso.com] [-Device] [-Yes]
       [-TestUser] [-NoR3b] [-CaReportOnly] [-AppWrite] [-AdminReset]

  -Tenant      tenant ID or domain to sign in to; needed when your account is a guest there.
  -Device      sign in with a device code (a machine without a browser, e.g. over SSH).
  -AppWrite    adds Application.ReadWrite.All, AppRoleAssignment.ReadWrite.All and
               DelegatedPermissionGrant.ReadWrite.All, the permissions to disable a
               malicious app, remove its secrets and strip its grants. Not used yet:
               no card action contains an app, with or without them. Each can also be
               used to give any app more power, so leave them out.
  -AdminReset  assigns Privileged Authentication Administrator, the role that can
               disable and reset ADMIN accounts. Not used yet: the AISOC refuses every
               action on an admin account, with or without it, so leave it out. Keep
               break-glass accounts in a restricted-management administrative unit:
               no app permission reaches them.

You sign in to "Microsoft Graph Command Line Tools" and consent, for yourself, to the
delegated permissions in $scopes below. They are yours for this run; the app gets only $perms.

Creates, idempotently by display name:
  - the app "Ingext AISOC Response" (single tenant) and its service principal;
  - the application permissions below, with admin consent, and the directory role
    User Administrator (disable / enable users, reset passwords of non-admins);
  - Exchange.ManageAsApp (the Exchange part is granted by setup-aisoc-mailbox.ps1);
  - a client secret (12 months);
  - the security group "AISOC Blocked Sign-in" (not role-assignable);
  - the Conditional Access policy "AISOC - Block sign-in": block, all cloud apps,
    for that group only (enabled; -CaReportOnly for a dry run);
  - with -TestUser, a cloud test user aisoc-test1@<default domain>.

Output: ~/.config/entra-response/<Name>.json (mode 600 on Linux and macOS) holding
tenantID, clientId, blockGroupId, blockPolicyId, profile, clientSecret, secretExpiry (and
the test user's password). Nothing secret is printed. Copy the values into Fluency >
Configuration > Incident Response > Add integration, then delete the file.
#>
[CmdletBinding()]
param(
  [Parameter(Mandatory, Position = 0)] [ValidatePattern('^[A-Za-z0-9][A-Za-z0-9._-]*$')] [string] $Name,
  [string] $Tenant,
  [switch] $Device,
  [switch] $Yes,
  [switch] $TestUser,
  [switch] $NoR3b,
  [switch] $CaReportOnly,
  [switch] $AppWrite,
  [switch] $AdminReset
)
# Keep this file ASCII and free of PowerShell 7 syntax: Windows PowerShell 5.1 reads it too.
$ErrorActionPreference = 'Stop'

$appName = 'Ingext AISOC Response'
$groupName = 'AISOC Blocked Sign-in'
$policyName = 'AISOC - Block sign-in'
$graphApp = '00000003-0000-0000-c000-000000000000'      # Microsoft Graph
$exoApp = '00000002-0000-0ff1-ce00-000000000000'        # Office 365 Exchange Online
# Directory role template ids (Entra built-in roles).
$roleUserAdmin = 'fe930be7-5e62-47db-91af-98c3a49a38b1'
$rolePrivAuthAdmin = '7be44c8a-adaf-4e2a-84d6-ab2649e08a13'

# What the app gets (application permissions).
$perms = @('User.Read.All', 'RoleManagement.Read.Directory', 'Policy.Read.All',
  'User.RevokeSessions.All', 'GroupMember.ReadWrite.All', 'IdentityRiskyUser.ReadWrite.All',
  'User.EnableDisableAccount.All', 'User-PasswordProfile.ReadWrite.All',
  'UserAuthMethod-TAP.ReadWrite.All')
if (-not $NoR3b) { $perms += 'MailboxSettings.ReadWrite', 'UserAuthenticationMethod.ReadWrite.All' }
if ($AppWrite) {
  $perms += 'Application.ReadWrite.All', 'AppRoleAssignment.ReadWrite.All',
  'DelegatedPermissionGrant.ReadWrite.All'
}
$flags = @()
if ($AppWrite) { $flags += 'app_write' }
if ($AdminReset) { $flags += 'admin_reset' }

# What you sign in with (delegated permissions), for this run.
$scopes = @('Organization.Read.All', 'Application.ReadWrite.All', 'AppRoleAssignment.ReadWrite.All',
  'RoleManagement.ReadWrite.Directory', 'Group.ReadWrite.All',
  'Policy.Read.All', 'Policy.ReadWrite.ConditionalAccess')
if ($TestUser) { $scopes += 'User.ReadWrite.All' }

$outDir = Join-Path (Join-Path $HOME '.config') 'entra-response'
$out = Join-Path $outDir "$Name.json"

# --- helpers ------------------------------------------------------------------------------
$script:created = $false      # true once this run created an object other calls refer to

# Invoke-Graph <method> <path> [body]: call Graph v1.0. Returns the response with its HTTP
# status; Assert-Graph turns a failure into an error. An object created seconds ago may not
# have reached every Entra replica yet, and calls that refer to it then fail with 400 or
# 404, so those are tried again once this run has created something.
function Invoke-Graph([string] $Method, [string] $Path, $Body) {
  $req = @{
    Method = $Method; Uri = "/v1.0/$Path"; OutputType = 'PSObject'
    SkipHttpErrorCheck = $true; StatusCodeVariable = 'status'
  }
  if ($null -ne $Body) {
    $req.Body = ConvertTo-Json $Body -Depth 10 -Compress
    $req.ContentType = 'application/json'
  }
  for ($try = 1; ; $try++) {
    $status = 0
    $data = Invoke-MgGraphRequest @req
    $message = ''
    if ($status -ge 400) {
      $message = "$($data.error.message)"
      if (-not $message) { $message = 'no details' }
    }
    $lag = $script:created -and ($status -eq 404 -or
      ($status -eq 400 -and $message -notmatch 'already exist|conflicting object|security ?defaults|licen[sc]e'))
    if (-not $lag -or $try -ge 8) { break }
    if ($try -eq 1) { Write-Host '  waiting for Entra to see the new objects...' }
    Start-Sleep -Seconds ([Math]::Min(2 * $try, 10))
  }
  [pscustomobject]@{ Status = $status; Data = $data; Message = $message }
}

function Assert-Graph([string] $What, $Response) {
  if ($Response.Status -ge 400) { throw "${What}: HTTP $($Response.Status), $($Response.Message)" }
  $Response.Data
}

function Get-Filter([string] $Expression) { '$filter=' + [uri]::EscapeDataString($Expression) }

# Find-ByName <collection> <display name> [select]: the one object with that display name, or nothing.
function Find-ByName([string] $Collection, [string] $DisplayName, [string] $Select) {
  $found = @((Assert-Graph "look up '$DisplayName'" (Invoke-Graph GET (
          "$Collection`?" + (Get-Filter "displayName eq '$DisplayName'") + "&`$select=$Select"))).value)
  if ($found.Count -gt 1) {
    throw "$($found.Count) $Collection are named '$DisplayName': rename or delete the ones that are not in use, then run this again"
  }
  $found | Select-Object -First 1
}

function Find-ServicePrincipal([string] $AppId, [string] $Select) {
  @((Assert-Graph "look up the service principal of $AppId" (Invoke-Graph GET (
          'servicePrincipals?' + (Get-Filter "appId eq '$AppId'") + "&`$select=$Select"))).value) |
    Select-Object -First 1
}

# Grant-Roles <resource appId> <permission>...: list each application permission on the app
# and grant admin consent (an app role assignment). Idempotent. Fails when the resource has
# no such permission.
function Grant-Roles([string] $ResourceAppId, [string[]] $Permissions) {
  $res = Find-ServicePrincipal $ResourceAppId 'id,appRoles'
  if (-not $res) { throw "resource $ResourceAppId has no service principal in this tenant" }
  $roles = [ordered]@{}
  foreach ($p in $Permissions) {
    $role = $res.appRoles | Where-Object { $_.value -eq $p } | Select-Object -First 1
    if (-not $role) { throw "$ResourceAppId has no application permission $p" }
    $roles[$p] = $role.id
  }

  # The app's own list (API permissions in Entra): add what is missing, keep the rest.
  $access = @($script:app.requiredResourceAccess | Where-Object { $_ })
  $entry = $access | Where-Object { $_.resourceAppId -eq $ResourceAppId } | Select-Object -First 1
  $listed = @($entry.resourceAccess | Where-Object { $_ })
  $missing = @($roles.Values | Where-Object { $listed.id -notcontains $_ })
  if ($missing.Count) {
    $listed += @($missing | ForEach-Object { [pscustomobject]@{ id = $_; type = 'Role' } })
    $access = @($access | Where-Object { $_.resourceAppId -ne $ResourceAppId }) +
      [pscustomobject]@{ resourceAppId = $ResourceAppId; resourceAccess = $listed }
    $null = Assert-Graph 'list the permissions on the app' (
      Invoke-Graph PATCH "applications/$($script:app.id)" @{ requiredResourceAccess = $access })
    $script:app.requiredResourceAccess = $access
  }

  $have = @((Assert-Graph 'read the granted permissions' (
        Invoke-Graph GET "servicePrincipals/$spId/appRoleAssignments")).value |
      Where-Object { $_.resourceId -eq $res.id } | ForEach-Object { $_.appRoleId })
  foreach ($p in $roles.Keys) {
    if ($have -contains $roles[$p]) { Write-Host "  ${p}: granted"; continue }
    $r = Invoke-Graph POST "servicePrincipals/$spId/appRoleAssignments" @{
      principalId = $spId; resourceId = $res.id; appRoleId = $roles[$p]
    }
    if ($r.Message -notmatch 'already exist') { $null = Assert-Graph "grant $p" $r }
    Write-Host "  ${p}: consented"
  }
}

# Add-DirectoryRole <role template id> <label>: give the app's service principal a
# tenant-wide directory role (permanent, active). Idempotent.
function Add-DirectoryRole([string] $RoleId, [string] $Label) {
  $have = @((Assert-Graph 'read the role assignments' (Invoke-Graph GET (
          'roleManagement/directory/roleAssignments?' +
          (Get-Filter "principalId eq '$spId' and roleDefinitionId eq '$RoleId'")))).value | Where-Object { $_ })
  if ($have.Count) { Write-Host "  role ${Label}: assigned"; return }
  $r = Invoke-Graph POST 'roleManagement/directory/roleAssignments' @{
    principalId = $spId; roleDefinitionId = $RoleId; directoryScopeId = '/'
  }
  if ($r.Message -notmatch 'already exist|conflicting object') { $null = Assert-Graph "assign $Label" $r }
  Write-Host "  role ${Label}: assigned now"
}

# --- sign in --------------------------------------------------------------------------------
try { Import-Module Microsoft.Graph.Authentication -MinimumVersion 2.0.0 }
catch { throw "install the module first: Install-Module Microsoft.Graph.Authentication -Scope CurrentUser ($_)" }

# -ContextScope Process: the sign-in stays in this process and is not cached on disk.
$connect = @{ Scopes = $scopes; ContextScope = 'Process'; NoWelcome = $true }
if ($Tenant) { $connect.TenantId = $Tenant }
if ($Device) { $connect.UseDeviceCode = $true }
Connect-MgGraph @connect
try {
  $ctx = Get-MgContext
  if (-not $ctx) { throw 'the sign-in did not complete' }
  $lacking = @($scopes | Where-Object { $ctx.Scopes -notcontains $_ })
  if ($lacking.Count) {
    throw "the sign-in did not get $($lacking -join ', '): sign in as a Global Administrator and accept the permissions"
  }
  $org = @((Assert-Graph 'read the tenant' (
        Invoke-Graph GET 'organization?$select=id,displayName,verifiedDomains')).value)[0]
  $tenantId = $org.id
  $domain = ($org.verifiedDomains | Where-Object { $_.isDefault } | Select-Object -First 1).name
  Write-Host "Tenant $tenantId ($domain), signed in as $($ctx.Account)"
  if (-not $Yes) {
    $ok = Read-Host 'Create the AISOC response app in THIS tenant? [y/N]'
    if ($ok -notin @('y', 'Y')) { Write-Host 'stopped'; exit 1 }
  }

  # --- app + service principal ---------------------------------------------------------
  $script:app = Find-ByName applications $appName 'id,appId,requiredResourceAccess'
  if ($script:app) {
    Write-Host "app exists: $($script:app.appId)"
  } else {
    $script:app = Assert-Graph 'create the app' (
      Invoke-Graph POST applications @{ displayName = $appName; signInAudience = 'AzureADMyOrg' })
    $script:created = $true
    Write-Host "app created: $($script:app.appId)"
  }
  $appId = $script:app.appId
  $spId = (Find-ServicePrincipal $appId 'id').id
  if (-not $spId) {
    $spId = (Assert-Graph 'create the service principal' (
        Invoke-Graph POST servicePrincipals @{ appId = $appId })).id
    $script:created = $true
  }

  # --- permissions + admin consent, directory roles -------------------------------------
  Grant-Roles $graphApp $perms
  Grant-Roles $exoApp @('Exchange.ManageAsApp')
  Add-DirectoryRole $roleUserAdmin 'User Administrator'
  if ($AdminReset) { Add-DirectoryRole $rolePrivAuthAdmin 'Privileged Authentication Administrator' }

  # --- block group ------------------------------------------------------------------------
  $groupId = (Find-ByName groups $groupName 'id').id
  if ($groupId) {
    Write-Host "group exists: $groupId"
  } else {
    $groupId = (Assert-Graph 'create the group' (Invoke-Graph POST groups @{
          displayName = $groupName; mailNickname = 'aisoc-blocked'
          description = "Users blocked by the Ingext AISOC response app; CA policy '$policyName'"
          securityEnabled = $true; mailEnabled = $false
        })).id
    $script:created = $true
    Write-Host "group created: $groupId"
  }

  # --- Conditional Access block policy ------------------------------------------------------
  $caState = 'enabled'
  if ($CaReportOnly) { $caState = 'enabledForReportingButNotEnforced' }
  $policyId = ''
  $next = 'identity/conditionalAccess/policies?$select=id,displayName'
  do {
    $r = Invoke-Graph GET $next
    if ($r.Status -ge 400) { break }
    $policyId = "$(($r.Data.value | Where-Object { $_.displayName -eq $policyName } | Select-Object -First 1).id)"
    $next = "$($r.Data.'@odata.nextLink')" -replace '^https?://[^/]+/v1\.0/', ''
  } while ($next -and -not $policyId)
  if ($policyId) {
    Write-Host "CA policy exists: $policyId"
  } else {
    if ($r.Status -lt 400) {
      $r = Invoke-Graph POST 'identity/conditionalAccess/policies' @{
        displayName = $policyName; state = $caState
        conditions = @{
          users = @{ includeGroups = @($groupId) }
          applications = @{ includeApplications = @('All') }
          clientAppTypes = @('all')
        }
        grantControls = @{ operator = 'OR'; builtInControls = @('block') }
      }
    }
    if ($r.Status -lt 400) {
      $policyId = $r.Data.id
      Write-Host "CA policy created ($caState): $policyId"
    } else {
      Write-Warning ("Could not create the CA policy (HTTP $($r.Status), $($r.Message)). Create it in Entra > " +
        "Conditional Access > Policies: '$policyName', users: group '$groupName', target resources: " +
        'All resources, grant: Block access, On. Then rerun this script (it finds the policy by name).')
    }
  }

  # --- test user ---------------------------------------------------------------------------
  $testUserOut = $null
  if ($TestUser) {
    $upn = "aisoc-test1@$domain"
    $password = $null
    $have = @((Assert-Graph 'look up the test user' (Invoke-Graph GET (
            'users?' + (Get-Filter "userPrincipalName eq '$upn'") + '&$select=id'))).value | Where-Object { $_ })
    if ($have.Count) {
      Write-Host "test user exists: $upn (password unchanged, not in the output file)"
    } else {
      $bytes = New-Object byte[] 12
      $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
      $rng.GetBytes($bytes)
      $password = 'Aisoc-' + [BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant() + '!'
      $null = Assert-Graph 'create the test user' (Invoke-Graph POST users @{
          accountEnabled = $true; displayName = 'AISOC Test 1'; mailNickname = 'aisoc-test1'
          userPrincipalName = $upn
          passwordProfile = @{ password = $password; forceChangePasswordNextSignIn = $false }
        })
      Write-Host "test user created: $upn"
    }
    $testUserOut = [ordered]@{ upn = $upn; password = $password }
  }

  # --- secret + output file ----------------------------------------------------------------
  # The file is made ready first, so a secret is never created without a place to keep it.
  $null = New-Item -ItemType Directory -Path $outDir -Force
  $prev = $null
  if (Test-Path $out) { $prev = Get-Content $out -Raw | ConvertFrom-Json }     # keep the mailbox fields of an earlier run
  else { $null = New-Item -ItemType File -Path $out }
  if ($IsLinux -or $IsMacOS) { chmod 700 $outDir; chmod 600 $out }

  $now = [datetime]::UtcNow
  $inv = [Globalization.CultureInfo]::InvariantCulture
  $expiry = $now.AddYears(1).ToString('yyyy-MM-ddTHH:mm:ssZ', $inv)
  $r = Invoke-Graph POST "applications/$($script:app.id)/addPassword" @{
    passwordCredential = @{ displayName = "aisoc-$($now.ToString('yyyyMMdd', $inv))"; endDateTime = $expiry }
  }
  if ($r.Status -ge 400 -and -not $prev) { Remove-Item $out }     # don't leave an empty file
  $cred = Assert-Graph 'create the client secret' $r

  $cfg = [ordered]@{
    tenantID = $tenantId; domain = $domain; clientId = $appId; servicePrincipalId = $spId
    blockGroupId = $groupId; blockPolicyId = $policyId; profile = 'directory_role'
    flags = $flags; permissions = $perms; clientSecret = $cred.secretText; secretExpiry = $expiry
  }
  foreach ($k in 'mailbox', 'mailboxDisplayName') { if ($prev.$k) { $cfg[$k] = $prev.$k } }
  if ($testUserOut) { $cfg.testUser = $testUserOut }
  # UTF-8 without a byte order mark in every PowerShell version, so jq and python3 read it too.
  [IO.File]::WriteAllText($out, (ConvertTo-Json $cfg -Depth 5) + "`n", (New-Object Text.UTF8Encoding $false))
  Remove-Variable r, cred, cfg, testUserOut, password -ErrorAction SilentlyContinue

  Write-Host ''
  Write-Host "Done. Wrote $out (secret inside; expires $expiry)."
  Write-Host ''
  Write-Host 'For the Fluency form (Configuration > Incident Response > Add integration):'
  Write-Host "  tenantID       $tenantId"
  Write-Host "  clientId       $appId"
  Write-Host "  blockGroupId   $groupId"
  if ($policyId) { Write-Host "  blockPolicyId  $policyId" }
  else { Write-Host '  blockPolicyId  (none: create the policy, then rerun this script)' }
  if ($flags.Count) { Write-Host "  flags          $($flags -join ', ')" } else { Write-Host '  flags          none' }
  Write-Host "  secretExpiry   $expiry"
  Write-Host ''
  Write-Host 'Show the client secret, in PowerShell, then paste it into Fluency and delete the file:'
  Write-Host "  (Get-Content '$out' -Raw | ConvertFrom-Json).clientSecret"
  Write-Host "  Remove-Item '$out'"
  Write-Host ''
  Write-Host 'Verification mail (optional), before you delete the file:'
  Write-Host "  pwsh ./setup-aisoc-mailbox.ps1 -Name $Name -Mailbox <address> [-DisplayName <name>]"
} finally {
  $null = Disconnect-MgGraph -ErrorAction SilentlyContinue
}
