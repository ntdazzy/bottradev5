# Starts GoldLevelsEA (legal reconstruction of the Gold Trade Pro design from public evidence: 8 parameter sets of one engine,
# buy/sell stop orders at prior daily highs/lows after a pullback, ATR-scaled SL/TP, break-even, high/low trailing, fake-breakout
# exit, news and Friday filters; docs/research/152-goldlevels-reconstruction.md) on a DEMO account in an ISOLATED portable
# terminal: local\grid-stop-20261008\live (-Terminal live) or ...\live2 (-Terminal live2). The account must be HEDGING.
# Each terminal uses the login saved in its own config by the operator; this script never types or stores a password and
# never touches the main MT5. The EA itself refuses non-demo and netting accounts. Build first:
#   build-grid-stop.ps1 -Target 'Experts\BotVang\GoldLevelsEA.mq5' -Instance 3   (3 = live, 4 = live2)
# The terminal must be closed first (this script refuses to start a running terminal). Closing a terminal leaves its open
# positions on the server with their SL/TP, but the EA that opened them stops managing them.
# Writes MQL5\Presets\goldlevels_live.set + goldlevels.ini, removes the terminal's saved charts (so no other EA is restored), then
# opens the terminal with the EA attached to <Symbol>,M15. Journal: Common\Files\GoldLevels\demo\<Version>\.
param(
    [ValidateSet('live','live2')][string]$Terminal='live2',
    [ValidatePattern('\A[A-Za-z0-9_.]{1,32}\z')][string]$Symbol='XAUUSD',
    [ValidateRange(0.01,1.0)][double]$Lot=0.01,
    [ValidateRange(0,10)][double]$RiskPct=0,
    [switch]$NoFakeExit,
    [ValidatePattern('\A[A-Za-z0-9_\-]{1,40}\z')][string]$Version='GOLDLEVELS-1-DEMO',
    [switch]$CheckOnly
)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo=Split-Path $PSScriptRoot -Parent
$terminalDir=Join-Path $repo ('local\grid-stop-20261008\'+$Terminal)
$exe=Join-Path $terminalDir 'terminal64.exe'
$ex5=Join-Path $terminalDir 'MQL5\Experts\BotVang\GoldLevelsEA.ex5'
foreach($f in @($exe,$ex5)){if(-not (Test-Path $f)){throw "Missing: $f"}}
$running=Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -and $_.Path.StartsWith($terminalDir+'\',[StringComparison]::OrdinalIgnoreCase)}
if($running){throw "Terminal $Terminal already running (pid $($running.Id -join ',')); close it first"}
if(-not (Test-Path (Join-Path $terminalDir 'config\accounts.dat'))){throw "Terminal $Terminal has no saved login"}
$c=[Globalization.CultureInfo]::InvariantCulture
$fake=$(if($NoFakeExit){'false'}else{'true'})
$set="InpLot=$($Lot.ToString($c))`r`nInpRiskPct=$($RiskPct.ToString($c))`r`nInpFakeExit=$fake`r`nInpFolder=GoldLevels\demo\$Version`r`nInpJournal=true`r`n"
$ini="[Experts]`r`nEnabled=1`r`nAllowLiveTrading=1`r`nAllowDllImport=0`r`n[StartUp]`r`nExpert=BotVang\GoldLevelsEA`r`nExpertParameters=goldlevels_live.set`r`nSymbol=$Symbol`r`nPeriod=M15`r`n"
if($CheckOnly){Write-Host "CHECK OK. Would start terminal $Terminal, $Symbol M15 with:";Write-Host $set;exit 0}
$enc=[Text.UnicodeEncoding]::new($false,$true)
Get-ChildItem (Join-Path $terminalDir 'MQL5\Profiles\Charts') -Recurse -Filter '*.chr' -ErrorAction SilentlyContinue | Remove-Item
New-Item -ItemType Directory -Force (Join-Path $terminalDir 'MQL5\Presets') | Out-Null
[IO.File]::WriteAllText((Join-Path $terminalDir 'MQL5\Presets\goldlevels_live.set'),$set,$enc)
[IO.File]::WriteAllText((Join-Path $terminalDir 'goldlevels.ini'),$ini,$enc)
$p=Start-Process -FilePath $exe -ArgumentList '/portable',('/config:"'+(Join-Path $terminalDir 'goldlevels.ini')+'"') -WorkingDirectory $terminalDir -PassThru
Write-Host "Started terminal $Terminal pid $($p.Id): GoldLevelsEA $Symbol M15 lot $Lot risk $RiskPct% fakeExit $fake. Journal: Common\Files\GoldLevels\demo\$Version"
