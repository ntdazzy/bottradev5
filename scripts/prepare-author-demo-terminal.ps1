param([Parameter(Mandatory=$true)][ValidateSet('Gold','Btc')][string]$Asset,
      [Parameter(Mandatory=$true)][ValidateSet('live','live2')][string]$SourceProfile,
      [Parameter(Mandatory=$true)][ValidateRange(1,9999)][int]$ConfirmedAccountLast4,
      [switch]$Portfolio,
      [switch]$RecoveryInstance)
$ErrorActionPreference='Stop'
$repo=Split-Path $PSScriptRoot -Parent
$source=Join-Path $repo ('local\grid-stop-20261008\'+$SourceProfile)
$workspace=if($Portfolio){'author-portfolio-20261011'}else{'author-demo-20261010'}
if($RecoveryInstance -and -not $Portfolio){throw 'RECOVERY_INSTANCE_REQUIRES_PORTFOLIO'}
$profile=if($Portfolio){'AuthorPortfolio126'}else{'AuthorDemo123'}
$suffix=if($RecoveryInstance){'-recovery-terminal'}else{'-terminal'}
$target=Join-Path $repo ("local\$workspace\"+$Asset.ToLowerInvariant()+$suffix)
if((Resolve-Path -LiteralPath $source).Path -ne $source -or (Get-Item -LiteralPath $source -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'UNEXPECTED_SOURCE_PROFILE'}
if(Test-Path -LiteralPath $target){throw 'DEDICATED_TERMINAL_ALREADY_EXISTS'}
if(Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq (Join-Path $source 'terminal64.exe')}){throw 'SOURCE_PROFILE_BUSY'}
foreach($path in @('terminal64.exe','config\accounts.dat','config\common.ini')){if(-not (Test-Path -LiteralPath (Join-Path $source $path))){throw 'SAVED_LOCAL_LOGIN_REQUIRED'}}
New-Item -ItemType Directory -Path $target | Out-Null
Copy-Item -LiteralPath (Join-Path $source 'terminal64.exe') -Destination (Join-Path $target 'terminal64.exe')
# The terminal's own encrypted login stays local. Never parse, display or put it in source control.
Copy-Item -LiteralPath (Join-Path $source 'config') -Destination (Join-Path $target 'config') -Recurse
foreach($sub in @('MQL5\Experts\BotVang','MQL5\Scripts\BotVang','MQL5\Presets',"MQL5\Profiles\Charts\$profile")){
 New-Item -ItemType Directory -Path (Join-Path $target $sub) | Out-Null
}
[ordered]@{asset=$Asset;source_profile=$SourceProfile;confirmed_last4=$ConfirmedAccountLast4;local_saved_login_copied_without_reading=$true;old_charts_experts_and_price_archives_not_copied=$true;orders_enabled=$false;utc=[DateTime]::UtcNow.ToString('o')} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $target 'preparation.json') -Encoding utf8
Write-Output "Prepared isolated $Asset terminal; not started, no orders enabled. Confirm the account again with the read-only probe before any test."
