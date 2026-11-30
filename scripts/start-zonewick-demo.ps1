# Starts ZoneWick (wick rejection at old H1 swing highs/lows, TP 10 / SL 10 / break-even at +5) on a demo account in an
# ISOLATED portable terminal: local\grid-stop-20261008\live (-Terminal live) or ...\live2 (-Terminal live2).
# Each terminal uses the login saved in its own config by the operator; this script never types or stores a password and
# never touches the main MT5. The EA itself refuses non-demo accounts. Build first:
#   build-grid-stop.ps1 -Target 'Experts\BotVang\ZoneWickEA.mq5' -Instance 3   (3 = live, 4 = live2)
# Writes MQL5\Presets\zonewick_live.set + zonewick.ini, removes the terminal's saved charts (so no old EA is restored),
# then opens the terminal with the EA attached to <Symbol>,M5. Journal: Common\Files\ZoneWick\demo\<Version>\opens.csv.
# Closing the terminal leaves open positions (with their SL/TP) on the server; start again to resume management.
param(
    [ValidateSet('live','live2')][string]$Terminal='live',
    [ValidatePattern('\A[A-Za-z0-9_.]{1,32}\z')][string]$Symbol='XAUUSD',
    [ValidateRange(0.01,1.0)][double]$Lot=0.01,
    [ValidateRange(1,20)][int]$MaxPositions=10,
    [ValidatePattern('\A[A-Za-z0-9_\-]{1,40}\z')][string]$Version='ZONEWICK-1-DEMO',
    [switch]$CheckOnly
)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo=Split-Path $PSScriptRoot -Parent
$terminalDir=Join-Path $repo ('local\grid-stop-20261008\'+$Terminal)
$exe=Join-Path $terminalDir 'terminal64.exe'
$ex5=Join-Path $terminalDir 'MQL5\Experts\BotVang\ZoneWickEA.ex5'
foreach($f in @($exe,$ex5)){if(-not (Test-Path $f)){throw "Missing: $f"}}
$running=Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -and $_.Path.StartsWith($terminalDir+'\',[StringComparison]::OrdinalIgnoreCase)}
if($running){throw "Terminal $Terminal already running (pid $($running.Id -join ','))"}
if(-not (Test-Path (Join-Path $terminalDir 'config\accounts.dat'))){throw "Terminal $Terminal has no saved login"}
$c=[Globalization.CultureInfo]::InvariantCulture
$set="InpLot=$($Lot.ToString($c))`r`nInpMaxPositions=$MaxPositions`r`nInpFolder=ZoneWick\demo\$Version`r`nInpJournal=true`r`n"
$ini="[Experts]`r`nEnabled=1`r`nAllowLiveTrading=1`r`nAllowDllImport=0`r`n[StartUp]`r`nExpert=BotVang\ZoneWickEA`r`nExpertParameters=zonewick_live.set`r`nSymbol=$Symbol`r`nPeriod=M5`r`n"
if($CheckOnly){Write-Host "CHECK OK. Would start terminal $Terminal, $Symbol M5 with:";Write-Host $set;exit 0}
$enc=[Text.UnicodeEncoding]::new($false,$true)
Get-ChildItem (Join-Path $terminalDir 'MQL5\Profiles\Charts') -Recurse -Filter '*.chr' -ErrorAction SilentlyContinue | Remove-Item
New-Item -ItemType Directory -Force (Join-Path $terminalDir 'MQL5\Presets') | Out-Null
[IO.File]::WriteAllText((Join-Path $terminalDir 'MQL5\Presets\zonewick_live.set'),$set,$enc)
[IO.File]::WriteAllText((Join-Path $terminalDir 'zonewick.ini'),$ini,$enc)
$p=Start-Process -FilePath $exe -ArgumentList '/portable',('/config:"'+(Join-Path $terminalDir 'zonewick.ini')+'"') -WorkingDirectory $terminalDir -PassThru
Write-Host "Started terminal $Terminal pid $($p.Id): ZoneWick $Symbol M5 lot $Lot. Journal: Common\Files\ZoneWick\demo\$Version"
