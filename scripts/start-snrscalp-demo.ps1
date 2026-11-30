# Starts SnrScalp (price reaction at H1 swing-high/low zones, market entry, TP 10 / SL 10 / trailing 5-3, optional context
# filters, % risk lot sizing and DCA) on a DEMO account in an ISOLATED portable terminal: local\grid-stop-20261008\live
# (-Terminal live) or ...\live2 (-Terminal live2).
# Each terminal uses the login saved in its own config by the operator; this script never types or stores a password and
# never touches the main MT5. The EA itself refuses non-demo accounts. Build first:
#   build-grid-stop.ps1 -Target 'Experts\BotVang\SnrScalpEA.mq5' -Instance 3   (3 = live, 4 = live2)
# -Filters full  = EMA200 H1 trend + 1-3 ATR distance + slow approach (bot 1.10 default, ~4 trades/month)
# -Filters trend = EMA200 H1 trend + slow approach only (~10 trades/month)
# -Filters none  = no context filter (~1.5 trades/day; lost 2023-2025 in the tester)
# -RiskPct 5 = lot so that the initial stop loses 5% of the current balance (0 = fixed -Lot). Cent $50 emulation = Standard demo
# balance 5,000 USD with the same lot numbers. -DcaAdds 1 -DcaStep 5 = one add when price goes 5 against the last fill.
# Writes MQL5\Presets\snrscalp_live.set + snrscalp.ini, removes the terminal's saved charts (so no old EA such as ZoneWick is
# restored), then opens the terminal with the EA attached to <Symbol>,M5. Journal: Common\Files\SnrScalp\demo\<Version>\.
# Closing the terminal leaves open positions (with their SL/TP) on the server; start again to resume management.
param(
    [ValidateSet('live','live2')][string]$Terminal='live',
    [ValidatePattern('\A[A-Za-z0-9_.]{1,32}\z')][string]$Symbol='XAUUSD',
    [ValidateRange(0.01,1.0)][double]$Lot=0.01,
    [ValidateRange(0,20)][double]$RiskPct=0,
    [ValidateRange(1,20)][int]$MaxPositions=1,
    [ValidateSet(0,1)][int]$EntryMode=0,
    [ValidateSet('full','trend','none')][string]$Filters='full',
    [ValidateRange(0,3)][int]$DcaAdds=0,
    [ValidateRange(0.5,50)][double]$DcaStep=5,
    [ValidateRange(0,23)][int]$HourFrom=0,
    [ValidateRange(1,24)][int]$HourTo=24,
    [ValidatePattern('\A[A-Za-z0-9_\-]{1,40}\z')][string]$Version='SNRSCALP-1-DEMO',
    [switch]$CheckOnly
)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
if($HourFrom -ge $HourTo){throw "HourFrom must be before HourTo"}
if($DcaAdds -gt 0 -and $MaxPositions -ne 1){throw "DCA needs MaxPositions 1"}
$repo=Split-Path $PSScriptRoot -Parent
$terminalDir=Join-Path $repo ('local\grid-stop-20261008\'+$Terminal)
$exe=Join-Path $terminalDir 'terminal64.exe'
$ex5=Join-Path $terminalDir 'MQL5\Experts\BotVang\SnrScalpEA.ex5'
foreach($f in @($exe,$ex5)){if(-not (Test-Path $f)){throw "Missing: $f"}}
$running=Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -and $_.Path.StartsWith($terminalDir+'\',[StringComparison]::OrdinalIgnoreCase)}
if($running){throw "Terminal $Terminal already running (pid $($running.Id -join ','))"}
if(-not (Test-Path (Join-Path $terminalDir 'config\accounts.dat'))){throw "Terminal $Terminal has no saved login"}
$c=[Globalization.CultureInfo]::InvariantCulture
$filter=switch($Filters){'full'{"InpTrendEma=200`r`nInpEmaDistMin=1.0`r`nInpEmaDistMax=3.0`r`nInpApproachMax=0.7`r`n"}'trend'{"InpTrendEma=200`r`nInpEmaDistMin=0`r`nInpEmaDistMax=0`r`nInpApproachMax=0.7`r`n"}'none'{"InpTrendEma=0`r`nInpEmaDistMin=0`r`nInpEmaDistMax=0`r`nInpApproachMax=0`r`n"}}
$set="InpLot=$($Lot.ToString($c))`r`nInpRiskPct=$($RiskPct.ToString($c))`r`nInpMaxPositions=$MaxPositions`r`nInpEntryMode=$EntryMode`r`n$filter"+
     "InpDcaAdds=$DcaAdds`r`nInpDcaStep=$($DcaStep.ToString($c))`r`nInpHourFrom=$HourFrom`r`nInpHourTo=$HourTo`r`nInpFolder=SnrScalp\demo\$Version`r`nInpJournal=true`r`n"
$ini="[Experts]`r`nEnabled=1`r`nAllowLiveTrading=1`r`nAllowDllImport=0`r`n[StartUp]`r`nExpert=BotVang\SnrScalpEA`r`nExpertParameters=snrscalp_live.set`r`nSymbol=$Symbol`r`nPeriod=M5`r`n"
if($CheckOnly){Write-Host "CHECK OK. Would start terminal $Terminal, $Symbol M5 with:";Write-Host $set;exit 0}
$enc=[Text.UnicodeEncoding]::new($false,$true)
Get-ChildItem (Join-Path $terminalDir 'MQL5\Profiles\Charts') -Recurse -Filter '*.chr' -ErrorAction SilentlyContinue | Remove-Item
New-Item -ItemType Directory -Force (Join-Path $terminalDir 'MQL5\Presets') | Out-Null
[IO.File]::WriteAllText((Join-Path $terminalDir 'MQL5\Presets\snrscalp_live.set'),$set,$enc)
[IO.File]::WriteAllText((Join-Path $terminalDir 'snrscalp.ini'),$ini,$enc)
$p=Start-Process -FilePath $exe -ArgumentList '/portable',('/config:"'+(Join-Path $terminalDir 'snrscalp.ini')+'"') -WorkingDirectory $terminalDir -PassThru
Write-Host "Started terminal $Terminal pid $($p.Id): SnrScalp $Symbol M5 lot $Lot risk $RiskPct% filters $Filters dca $DcaAdds/$DcaStep hours $HourFrom-$HourTo. Journal: Common\Files\SnrScalp\demo\$Version"
