<#
Step 2 of the EntraIDResponse setup (optional): the AISOC
verification mailbox and the app's Exchange permissions. Run after
setup-entra-response.sh or .ps1, on the same machine, as an Exchange admin of the same
tenant, in pwsh with the ExchangeOnlineManagement module (Azure Cloud Shell has both):

  pwsh ./setup-aisoc-mailbox.ps1 -Name contoso -Mailbox fluency-soc@contoso.com `
       [-DisplayName "Fluency SOC"] [-NoExchangeActions] [-Device]

Idempotent. It
  - creates the shared mailbox (no licence needed) or updates its display name. The
    address and display name are the sender staff see, so pick them per customer;
  - registers the app in Exchange (New-ServicePrincipal) and gives it
    "Application Mail.Send" and "Application Mail.ReadWrite" on THIS mailbox only,
    through Exchange RBAC for Applications (a management scope holding the one mailbox).
    The app gets no tenant-wide Mail.* permission in Entra: grants are a union, so one
    would open every mailbox. Fluency's self-test checks for that;
  - unless -NoExchangeActions, puts the app in the role group "AISOC Response"
    (Mail Recipients, Transport Rules): remove forwarding, mailbox delegates and transport
    rules an attacker set (each run approved like every other action);
  - writes mailbox and mailboxDisplayName into ~/.config/entra-response/<Name>.json,
    which setup-entra-response.sh or .ps1 created.
#>
param(
  [Parameter(Mandatory)] [string] $Name,
  [Parameter(Mandatory)] [string] $Mailbox,
  [string] $DisplayName = "Fluency SOC",
  [switch] $NoExchangeActions,
  # Sign in with a device code (a machine without a browser, e.g. over SSH).
  [switch] $Device
)
$ErrorActionPreference = 'Stop'

$file = Join-Path $HOME ".config/entra-response/$Name.json"
if (-not (Test-Path $file)) { throw "missing ${file}: run setup-entra-response.sh or .ps1 for $Name first" }
$cfg = Get-Content $file -Raw | ConvertFrom-Json
$appId = $cfg.clientId; $spId = $cfg.servicePrincipalId
if (-not $appId -or -not $spId) { throw "${file} has no clientId / servicePrincipalId" }
$domain = ($Mailbox -split '@')[1]
if (-not $domain) { throw "-Mailbox must be an address" }

if (-not (Get-Command Connect-ExchangeOnline -ErrorAction SilentlyContinue)) {
  throw "install the module first: Install-Module ExchangeOnlineManagement -Scope CurrentUser"
}
if ($Device) { Connect-ExchangeOnline -ShowBanner:$false -Device } else { Connect-ExchangeOnline -ShowBanner:$false }
$org = (Get-OrganizationConfig).Identity
if (-not (Get-AcceptedDomain | Where-Object { $_.DomainName -eq $domain })) {
  throw "$domain is not an accepted domain of $org"
}
$ok = Read-Host "Set up the AISOC mailbox $Mailbox in $org (app $appId)? [y/N]"
if ($ok -notin @('y', 'Y')) { Write-Host "stopped"; exit 1 }

# --- the shared mailbox ------------------------------------------------------------------
$mbx = Get-Mailbox -Identity $Mailbox -ErrorAction SilentlyContinue
if (-not $mbx) {
  $alias = ($Mailbox -split '@')[0]
  $mbx = New-Mailbox -Shared -Name $DisplayName -DisplayName $DisplayName -Alias $alias `
    -PrimarySmtpAddress $Mailbox
  Write-Host "shared mailbox created: $Mailbox ($DisplayName)"
} else {
  if ($mbx.RecipientTypeDetails -ne 'SharedMailbox') {
    throw "$Mailbox exists and is a $($mbx.RecipientTypeDetails), not a shared mailbox; pick another address"
  }
  if ($mbx.DisplayName -ne $DisplayName) {
    Set-Mailbox -Identity $Mailbox -DisplayName $DisplayName
    Write-Host "shared mailbox exists: display name set to $DisplayName"
  } else {
    Write-Host "shared mailbox exists: $Mailbox ($DisplayName)"
  }
}

# --- the app in Exchange -------------------------------------------------------------------
if (-not (Get-ServicePrincipal -Identity $appId -ErrorAction SilentlyContinue)) {
  New-ServicePrincipal -AppId $appId -ObjectId $spId -DisplayName "Ingext AISOC Response" | Out-Null
  Write-Host "Exchange service principal created"
}

# --- RBAC for Applications: Mail.Send + Mail.ReadWrite on this mailbox only ------------------
$scopeName = "AISOC Mailbox"
$filter = "PrimarySmtpAddress -eq '$Mailbox'"
$scope = Get-ManagementScope -Identity $scopeName -ErrorAction SilentlyContinue
if (-not $scope) {
  New-ManagementScope -Name $scopeName -RecipientRestrictionFilter $filter | Out-Null
  Write-Host "management scope created: $scopeName"
} elseif ($scope.RecipientFilter -notmatch [regex]::Escape($Mailbox)) {
  Set-ManagementScope -Identity $scopeName -RecipientRestrictionFilter $filter
  Write-Host "management scope moved to $Mailbox"
}
foreach ($role in 'Application Mail.Send', 'Application Mail.ReadWrite') {
  $n = "AISOC $($role -replace '^Application ', '')"
  if (Get-ManagementRoleAssignment -Identity $n -ErrorAction SilentlyContinue) {
    Write-Host "  ${role}: assigned"
  } else {
    New-ManagementRoleAssignment -Name $n -App $appId -Role $role -CustomResourceScope $scopeName | Out-Null
    Write-Host "  ${role}: assigned now"
  }
}

# --- role group for Exchange response actions ------------------------------------------------
if (-not $NoExchangeActions) {
  $rg = Get-RoleGroup -Identity "AISOC Response" -ErrorAction SilentlyContinue
  if (-not $rg) {
    New-RoleGroup -Name "AISOC Response" -Roles "Mail Recipients", "Transport Rules" `
      -Description "Ingext AISOC response app: remove attacker forwarding, delegates, transport rules" | Out-Null
    Write-Host "role group created: AISOC Response"
  }
  $members = Get-RoleGroupMember -Identity "AISOC Response" | ForEach-Object { $_.ExternalDirectoryObjectId }
  if ($members -notcontains $spId) {
    Add-RoleGroupMember -Identity "AISOC Response" -Member $spId
    Write-Host "  app added to AISOC Response"
  } else {
    Write-Host "  app is in AISOC Response"
  }
}

# --- check: mail roles apply to the mailbox --------------------------------------------------
Write-Host ""
Test-ServicePrincipalAuthorization -Identity $appId -Resource $Mailbox |
  Format-Table RoleName, GrantedPermissions, InScope -AutoSize

$cfg | Add-Member -NotePropertyName mailbox -NotePropertyValue $Mailbox -Force
$cfg | Add-Member -NotePropertyName mailboxDisplayName -NotePropertyValue $DisplayName -Force
$cfg | Add-Member -NotePropertyName exchangeActions -NotePropertyValue (-not $NoExchangeActions) -Force
$cfg | ConvertTo-Json -Depth 5 | Set-Content -Path $file -NoNewline
if ($IsLinux -or $IsMacOS) { chmod 600 $file }
Write-Host "Done. Updated $file (mailbox $Mailbox)."
Disconnect-ExchangeOnline -Confirm:$false | Out-Null
