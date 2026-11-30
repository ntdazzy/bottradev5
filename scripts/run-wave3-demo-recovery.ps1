# Controlled checks in the isolated terminal. Main MT5 is not stopped here.
param(
    [ValidateSet('PREFLIGHT','PLAN','OPEN','HIT1','PARTIAL','TRAIL','SNAPSHOT','OFFLINE','RECONNECT','MISMATCH_LOCAL','MISMATCH_VOLUME','MISMATCH_SL','MISMATCH_CLOSED','CLOSE')][string]$Action='PREFLIGHT',
    [ValidateSet('XAUUSDm','BTCUSDm')][string]$Symbol='BTCUSDm',
    [ValidateSet('BUY','SELL')][string]$TestSide='BUY',
    [string]$Root='Wave3\demo_live_tests\btc56_v1',
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Label='preflight',
    [string]$CandidateManifest='local\wave3-demo-55\candidate-build.json',
    [string]$TestToolsManifest='local\wave3-demo-56\test-tools-build.json',
    [switch]$ControlledOrders
)
$ErrorActionPreference='Stop'
$repo=Split-Path $PSScriptRoot -Parent
$candidatePath=Join-Path $repo $CandidateManifest
$candidate=Get-Content -LiteralPath $candidatePath -Raw | ConvertFrom-Json
$workspace=Join-Path (Split-Path $candidatePath -Parent) 'workspace'
$terminal=Join-Path $repo 'local\wave3-demo-55\terminal'
$binary=Join-Path $terminal 'terminal64.exe'
$tools=Get-Content -LiteralPath (Join-Path $repo $TestToolsManifest) -Raw | ConvertFrom-Json
if($tools.candidate_source_hash -ne $candidate.source_hash){throw 'Controlled tools were built for a different candidate'}
foreach($p in $candidate.source_files.PSObject.Properties){
    if((Get-FileHash -LiteralPath (Join-Path $workspace $p.Name) -Algorithm SHA256).Hash.ToLower() -ne $p.Value){throw "Candidate changed: $($p.Name)"}
}
foreach($p in $tools.binary_files.PSObject.Properties){
    if((Get-FileHash -LiteralPath (Join-Path $terminal ('MQL5\'+$p.Name)) -Algorithm SHA256).Hash.ToLower() -ne $p.Value){throw 'Controlled test binary changed'}
}
if(-not $Root.StartsWith('Wave3\demo_live_tests\') -or $Root.Contains('..')){throw 'Invalid evidence folder'}
if(Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq $binary}){throw 'Isolated terminal is still running'}
$common=Join-Path $env:APPDATA 'MetaQuotes\Terminal\Common\Files'
$folder=Join-Path $common $Root
$mutation=$Action -in @('OPEN','HIT1','PARTIAL','TRAIL','CLOSE')
if($mutation -and -not $ControlledOrders){throw 'ControlledOrders is required for position changes'}
$expected=(Get-Content -LiteralPath (Join-Path $repo 'lab\wave3_demo_auto_v2.json') -Raw | ConvertFrom-Json).config.account_key
$output=Join-Path $folder ($Label+'.json')
if(Test-Path -LiteralPath $output){throw 'Evidence exists; use a new label'}
$began=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
if($Action -eq 'PREFLIGHT'){
    $script='Wave3DemoLiveProbe'
    $settings="InpOutput=$Root\$Label.json`r`nInpSymbol=$Symbol`r`nInpSourceHash=$($candidate.source_hash)`r`nInpCloseTerminal=true`r`n"
}else{
    $proof=Get-Content -LiteralPath (Join-Path $folder 'preflight.json') -Raw | ConvertFrom-Json
    if($proof.tester -ne 0 -or $proof.account_demo -ne 1 -or $proof.account_key -ne $expected -or $proof.other_experts -ne 0 -or $proof.symbol -ne $Symbol -or $proof.connected -ne 1 -or $proof.snapshot_ok -ne 1){throw 'Demo account snapshot is not verified'}
    if($began-[long]$proof.utc_ms -gt 1800000){throw 'Preflight is older than 30 minutes'}
    if($Action -eq 'OPEN' -and ($proof.all_positions -ne 0 -or $proof.xau_orders -ne 0 -or $proof.market_open -ne 1)){throw 'Account is not flat or market is closed'}
    $script='Wave3DemoLiveCase'
    $side=if($TestSide -eq 'BUY'){1}else{-1}
    $settings="InpRoot=$Root`r`nInpSymbol=$Symbol`r`nInpAction=$Action`r`nInpLabel=$Label`r`nInpSourceHash=$($candidate.source_hash)`r`nInpTestSide=$side`r`nInpPermitControlledOrders=$($ControlledOrders.IsPresent.ToString().ToLower())`r`nInpCloseTerminal=true`r`n"
}
$encoding=[Text.UnicodeEncoding]::new($false,$true)
$presetName='wave3_recovery56.set'
$preset=Join-Path $terminal ('MQL5\Presets\'+$presetName)
[IO.File]::WriteAllText($preset,$settings,$encoding)
$enable=[int]$mutation
$proxy=if($Action -eq 'OFFLINE'){"ProxyEnable=1`r`nProxyType=2`r`nProxyAddress=127.0.0.1:1"}else{'ProxyEnable=0'}
$config="[Common]`r`n$proxy`r`n[Experts]`r`nEnabled=$enable`r`nAllowLiveTrading=$enable`r`nAllowDllImport=0`r`nProfile=0`r`nAccount=1`r`n[StartUp]`r`nScript=BotVang\$script`r`nScriptParameters=$presetName`r`nSymbol=$Symbol`r`nPeriod=M5`r`n"
$ini=Join-Path $terminal 'recovery56.ini'
[IO.File]::WriteAllText($ini,$config,$encoding)
$process=Start-Process -FilePath $binary -ArgumentList '/portable',('/config:"'+$ini+'"') -WorkingDirectory $terminal -WindowStyle Hidden -PassThru
$deadline=[DateTime]::UtcNow.AddMinutes(2)
while(-not $process.HasExited -and [DateTime]::UtcNow -lt $deadline){Start-Sleep -Seconds 1;$process.Refresh()}
if(-not $process.HasExited){throw "Isolated terminal did not close, PID $($process.Id). Inspect before another request."}
$data=Get-Content -LiteralPath $output -Raw | ConvertFrom-Json
if($data.utc_ms -lt $began-1000 -or $data.version -ne $candidate.version -or $data.source_hash -ne $candidate.source_hash -or $data.account_key -ne $expected){throw 'Stale evidence, wrong build or account'}
if($Action -eq 'PREFLIGHT'){
    if($data.account_demo -ne 1 -or $data.tester -ne 0 -or $data.other_experts -ne 0 -or $data.connected -ne 1 -or $data.snapshot_ok -ne 1){throw 'Preflight failed; no position change permitted'}
}elseif(-not $data.passed){throw "Controlled case failed: $($data.reason)"}
$data | Select-Object version,action,passed,reason,account_demo,symbol,connected,snapshot_ok,market_open,all_positions,xau_positions,xau_orders,active,volume,entry,initial_sl,sl,partial_done,action_sequence,risk_budget,risk_at_minimum_h70,fault_blocked,state_restored,no_new_requests | ConvertTo-Json
