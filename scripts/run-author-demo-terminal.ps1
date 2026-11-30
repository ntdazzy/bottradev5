param([Parameter(Mandatory=$true)][ValidateSet('Gold','Btc')][string]$Asset,
      [Parameter(Mandatory=$true)][ValidateSet('Probe','Smoke','Start','Audit','SourceAudit','PriceAudit','ChartAudit')][string]$Mode,
      [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_]+$')][string]$RunName,
      [Parameter(Mandatory=$true)][ValidateRange(1,9999)][int]$ConfirmedAccountLast4,
      [ValidatePattern('^[0-9a-f]{64}$')][string]$ConfirmedAccountKey='',
      [ValidatePattern('^[A-Za-z0-9_]+$')][string]$Symbol='',
      [ValidateRange(1,1000000)][double]$AuthorizedStartBalance=200,
      [switch]$Portfolio,
      [switch]$RecoveryInstance,
      [switch]$ChartIncludeJuly2026,
      [ValidatePattern('^[A-Za-z0-9_-]*$')][string]$QualificationName='',
      [ValidatePattern('^[A-Za-z0-9_]*$')][string]$FlatProbeRun='')
function Test-AuthorStartBalance {
 param([double]$CurrentBalance,[double]$InitialBalance,[bool]$Restoring)
 return -not [double]::IsNaN($CurrentBalance) -and -not [double]::IsInfinity($CurrentBalance) -and
        ($Restoring -or [Math]::Abs($CurrentBalance-$InitialBalance) -le 0.01)
}
$ErrorActionPreference='Stop'
$repo=Split-Path $PSScriptRoot -Parent
$workspace=if($Portfolio){'author-portfolio-20261011'}else{'author-demo-20261010'}
if($RecoveryInstance -and -not $Portfolio){throw 'RECOVERY_INSTANCE_REQUIRES_PORTFOLIO'}
if($Mode -in @('Audit','SourceAudit','PriceAudit','ChartAudit') -and -not $Portfolio){throw 'AUDIT_REQUIRES_PORTFOLIO'}
if($ChartIncludeJuly2026 -and $Mode -ne 'ChartAudit'){throw 'JULY_DISPLAY_SCOPE_ONLY'}
$namespace=if($Portfolio){'portfolio126'}else{'demo123'}
$compiler=if($Portfolio){'author-portfolio-20261011'}else{'author-observer-20261010'}
$profile=if($Portfolio){'AuthorPortfolio126'}else{'AuthorDemo123'}
$suffix=if($RecoveryInstance){'-recovery-terminal'}else{'-terminal'}
$terminal=Join-Path $repo ("local\$workspace\"+$Asset.ToLowerInvariant()+$suffix)
if(-not (Test-Path -LiteralPath $terminal) -or (Resolve-Path -LiteralPath $terminal).Path -ne $terminal -or (Get-Item -LiteralPath $terminal -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'DEDICATED_TERMINAL_REQUIRED'}
$exe=Join-Path $terminal 'terminal64.exe'
if(Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq $exe}){throw 'TERMINAL_BUSY_NO_RESTART'}
if($RecoveryInstance){
 $primary=Join-Path $repo ("local\$workspace\"+$Asset.ToLowerInvariant()+'-terminal\terminal64.exe')
 if(Get-Process terminal64 -ErrorAction SilentlyContinue|Where-Object {$_.Path -eq $primary}){throw 'PRIMARY_PORTFOLIO_STILL_RUNNING'}
}
$preparation=Get-Content -LiteralPath (Join-Path $terminal 'preparation.json') -Raw | ConvertFrom-Json
if($preparation.asset -ne $Asset -or $preparation.confirmed_last4 -ne $ConfirmedAccountLast4){throw 'UNCONFIRMED_ACCOUNT_ASSIGNMENT'}
if($Mode -ne 'Probe' -and ($ConfirmedAccountKey -eq '' -or $Symbol -eq '')){throw 'CONFIRMED_ACCOUNT_KEY_AND_EXACT_SYMBOL_REQUIRED'}
if($Symbol -ne '' -and (($Asset -eq 'Gold' -and -not $Symbol.StartsWith('XAUUSD')) -or ($Asset -eq 'Btc' -and -not $Symbol.StartsWith('BTCUSD')))){throw 'WRONG_ASSET_SYMBOL'}
$assetMode=if($Asset -eq 'Gold'){0}else{1}
$name=if($Mode -eq 'Probe'){if($Portfolio){'AuthorPortfolioAccountProbe'}else{'AuthorDemoAccountProbe'}}elseif($Mode -in @('Audit','PriceAudit')){'AuthorPortfolioExecutionAudit'}elseif($Mode -eq 'ChartAudit'){'AuthorPortfolioChartExport'}elseif($Mode -eq 'SourceAudit'){'AuthorPortfolioSourceAudit'}elseif($Mode -eq 'Smoke'){if($Portfolio){'AuthorPortfolioBrokerProbe'}else{'AuthorDemoBrokerProbe'}}else{if($Portfolio){'PortfolioMultiDemo'}else{'ResearchMultiDemo'}}
$kind=if($Mode -eq 'Start'){'Experts'}else{'Scripts'}
$build=Join-Path $repo ("local\$compiler\compile-terminal\MQL5\"+$kind+'\BotVang\'+$name)
if(-not (Test-Path -LiteralPath ($build+'.ex5')) -or [IO.File]::ReadAllText(($build+'.log'),[Text.Encoding]::Unicode) -notmatch 'Result: 0 errors, 0 warnings,'){throw 'CLEAN_BUILD_REQUIRED'}
if($Portfolio){& (Join-Path $PSScriptRoot 'check-author-build.ps1') -BuildBase $build}
if($Mode -eq 'Start'){
 $receiptName=if($QualificationName -eq ''){'qualification-'+$Asset.ToLowerInvariant()}else{$QualificationName}
 $qualifiedPath=Join-Path $repo ("local\$workspace\"+$receiptName+'.json')
 if(-not (Test-Path -LiteralPath $qualifiedPath)){throw 'REVIEWED_DEMO_QUALIFICATION_REQUIRED_NOT_TESTER_ONLY'}
 $q=Get-Content -LiteralPath $qualifiedPath -Raw | ConvertFrom-Json
 if($q.status -ne 'DEMO_MECHANICS_VERIFIED' -or $q.asset -ne $Asset -or $q.last4 -ne $ConfirmedAccountLast4 -or $q.account_key -ne $ConfirmedAccountKey -or $q.symbol -ne $Symbol -or $q.start_balance -ne $AuthorizedStartBalance){throw 'QUALIFICATION_IDENTITY_CHANGED'}
 if((Get-FileHash -LiteralPath ($build+'.ex5')).Hash.ToLowerInvariant() -ne $q.binary_sha256){throw 'QUALIFIED_BINARY_CHANGED'}
 foreach($file in $q.sources.PSObject.Properties){if((Get-FileHash -LiteralPath $file.Name).Hash.ToLowerInvariant() -ne $file.Value){throw 'QUALIFIED_SOURCE_CHANGED'}}
 foreach($file in $q.evidence.PSObject.Properties){if((Get-FileHash -LiteralPath $file.Name).Hash.ToLowerInvariant() -ne $file.Value){throw 'QUALIFICATION_EVIDENCE_CHANGED'}}
 if($Portfolio){
  if($FlatProbeRun -eq ''){throw 'RECENT_POST_STOP_FLAT_READBACK_REQUIRED'}
  $old=Join-Path $repo ('local\author-demo-20261010\'+$Asset.ToLowerInvariant()+'-terminal\terminal64.exe')
  if(Get-Process terminal64 -ErrorAction SilentlyContinue|Where-Object {$_.Path -eq $old}){throw 'OLD_AUTHOR_BOT_STILL_RUNNING'}
  $flatLaunch=Get-Content -LiteralPath (Join-Path $repo ("local\$workspace\$FlatProbeRun\launch.json")) -Raw|ConvertFrom-Json
  $age=([DateTime]::UtcNow-([DateTimeOffset]$flatLaunch.utc).UtcDateTime).TotalSeconds
  if($flatLaunch.mode -ne 'Probe' -or $flatLaunch.asset -ne $Asset -or $flatLaunch.confirmed_last4 -ne $ConfirmedAccountLast4 -or $age -lt 0 -or $age -gt 120){throw 'FLAT_READBACK_IDENTITY_OR_AGE_INVALID'}
  $values=@{}; foreach($row in Import-Csv -LiteralPath $flatLaunch.output){if($row.key -ne 'owned_deal_b64'){$values[$row.key]=$row.value}}
  $state=Join-Path $env:APPDATA ("MetaQuotes\Terminal\Common\Files\ResearchSignals\$namespace\accounts\"+$ConfirmedAccountKey+'\'+$Symbol+'\state.bin')
  $restoring=Test-Path -LiteralPath $state -PathType Leaf
  $balanceValid=$values.ContainsKey('balance') -and (Test-AuthorStartBalance -CurrentBalance ([double]$values.balance) -InitialBalance $AuthorizedStartBalance -Restoring $restoring)
  if($values.account_key -ne $ConfirmedAccountKey -or $values.demo -ne 'true' -or $values.connected -ne '1' -or $values.positions -ne '0' -or $values.orders -ne '0' -or -not $balanceValid){throw 'CURRENT_FLAT_DEMO_AND_BALANCE_NOT_CONFIRMED'}
 }
}
$record=Join-Path $repo ("local\$workspace\"+$RunName)
$ini=Join-Path $terminal ($RunName+'.ini'); $preset=Join-Path $terminal ('MQL5\Presets\'+$RunName+'.set')
foreach($path in @($record,$ini,$preset)){if(Test-Path -LiteralPath $path){throw 'EVIDENCE_EXISTS'}}
if($Mode -eq 'Probe'){
 $output=Join-Path $env:APPDATA ("MetaQuotes\Terminal\Common\Files\ResearchSignals\$namespace\probes\"+$RunName+'.csv')
 $settings="InpRun=$RunName`r`nInpCloseTerminal=true`r`n"; $startup="Script=BotVang\$name`r`nScriptParameters=$RunName.set`r`n"
}elseif($Mode -in @('Audit','SourceAudit','PriceAudit','ChartAudit')){
 $auditFolder=if($Mode -eq 'SourceAudit'){'source-audits'}elseif($Mode -eq 'ChartAudit'){'chart-audits'}else{'audits'}
 if($Mode -eq 'SourceAudit'){
  if($Asset -ne 'Btc' -or $Symbol -ne 'BTCUSD'){throw 'SOURCE_AUDIT_BTC_SCOPE_REQUIRED'}
  $seedRecord=Join-Path $repo ("local\$workspace\source-inputs\$RunName.json")
  $seed=Get-Content -LiteralPath $seedRecord -Raw | ConvertFrom-Json
  if((Get-FileHash -LiteralPath $seed.seed_path).Hash.ToLowerInvariant() -ne $seed.seed_sha256){throw 'SOURCE_AUDIT_SEED_CHANGED'}
  foreach($file in $seed.sources.PSObject.Properties){if((Get-FileHash -LiteralPath $file.Name).Hash.ToLowerInvariant() -ne $file.Value){throw 'SOURCE_AUDIT_SOURCE_CHANGED'}}
 }
 $output=Join-Path $env:APPDATA ("MetaQuotes\Terminal\Common\Files\ResearchSignals\$namespace\$auditFolder\"+$RunName)
 $settings="InpRun=$RunName`r`nInpSymbol=$Symbol`r`nInpAccountLast4=$ConfirmedAccountLast4`r`nInpAccountKey=$ConfirmedAccountKey`r`nInpCloseTerminal=true`r`n"
 if($Mode -eq 'PriceAudit'){$settings+="InpPricePath=true`r`n"}
 if($Mode -eq 'ChartAudit'){
  if($Asset -ne 'Btc' -or $Symbol -ne 'BTCUSD'){throw 'CHART_AUDIT_BTC_SCOPE_REQUIRED'}
  $settings+="InpIncludeJuly2026="+$ChartIncludeJuly2026.IsPresent.ToString().ToLowerInvariant()+"`r`n"
 }
 $startup="Script=BotVang\$name`r`nScriptParameters=$RunName.set`r`n"
}elseif($Mode -eq 'Smoke'){
 $output=Join-Path $env:APPDATA ("MetaQuotes\Terminal\Common\Files\ResearchSignals\$namespace\smoke\"+$RunName)
 $settings="InpRun=$RunName`r`nInpSymbol=$Symbol`r`nInpAsset=$assetMode`r`nInpAccountLast4=$ConfirmedAccountLast4`r`nInpAccountKey=$ConfirmedAccountKey`r`nInpStartBalance=$AuthorizedStartBalance`r`nInpAllowMechanicalDemoTest=true`r`nInpCloseTerminal=true`r`n"
 $startup="Script=BotVang\$name`r`nScriptParameters=$RunName.set`r`n"
}else{
 $output=Join-Path $env:APPDATA ("MetaQuotes\Terminal\Common\Files\ResearchSignals\$namespace\accounts\"+$ConfirmedAccountKey+'\'+$Symbol)
 $settings="InpAsset=$assetMode`r`nInpSymbol=$Symbol`r`nInpAccountLast4=$ConfirmedAccountLast4`r`nInpEnableDemo=true`r`nInpAccountKey=$ConfirmedAccountKey`r`nInpStartBalance=$AuthorizedStartBalance`r`nInpTesterRun=`r`n"
 $startup="Expert=BotVang\$name`r`nExpertParameters=$RunName.set`r`n"
}
if($Mode -ne 'Start' -and (Test-Path -LiteralPath $output)){throw 'OUTPUT_EXISTS'}
New-Item -ItemType Directory -Path $record | Out-Null
Copy-Item -LiteralPath ($build+'.ex5') -Destination (Join-Path $terminal ('MQL5\'+$kind+'\BotVang\'+$name+'.ex5'))
$enabled=if($Mode -in @('Probe','Audit','SourceAudit','PriceAudit','ChartAudit')){0}else{1}
# Use a new empty profile rather than deleting or restoring the operator's old charts.
$chartSymbol=if($Symbol -eq ''){'BTCUSD'}else{$Symbol}
$config="[Charts]`r`nProfileLast=$profile`r`n[Experts]`r`nEnabled=$enabled`r`nAllowLiveTrading=$enabled`r`nAllowDllImport=0`r`n[StartUp]`r`n$startup"+"Symbol=$chartSymbol`r`nPeriod=M1`r`n"
if($Mode -eq 'ChartAudit'){$config=$config.Replace("ProfileLast=$profile`r`n","ProfileLast=$profile`r`nMaxBars=600000`r`n")}
$enc=[Text.UnicodeEncoding]::new($false,$true)
[IO.File]::WriteAllText($ini,$config,$enc); [IO.File]::WriteAllText($preset,$settings,$enc)
[ordered]@{run=$RunName;mode=$Mode;asset=$Asset;confirmed_last4=$ConfirmedAccountLast4;qualification_name=$QualificationName;configuration=$config;settings=$settings;binary_sha256=(Get-FileHash -LiteralPath ($build+'.ex5')).Hash.ToLowerInvariant();output=$output;utc=[DateTime]::UtcNow.ToString('o')} | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $record 'launch.json') -Encoding utf8
$p=Start-Process -FilePath $exe -ArgumentList '/portable',('/config:"'+$ini+'"') -WorkingDirectory $terminal -WindowStyle Hidden -PassThru
[pscustomobject]@{Pid=$p.Id;Mode=$Mode;Asset=$Asset;Last4=$ConfirmedAccountLast4;Output=$output;NotStrategyProfit=($Mode -eq 'Smoke')} | ConvertTo-Json
