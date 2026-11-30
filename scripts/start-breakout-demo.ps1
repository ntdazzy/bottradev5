# Starts BreakoutEA (H4 Donchian breakout, long-only, EMA200 filter, ATR stop, 2R target; or previous-day high/low breakout with
# -Signal 1) on a DEMO account in an ISOLATED portable terminal: local\grid-stop-20261008\live (-Terminal live) or ...\live2.
# Each terminal uses the login saved in its own config by the operator; this script never types or stores a password and
# never touches the main MT5. The EA itself refuses non-demo accounts. Build first:
#   build-grid-stop.ps1 -Target 'Experts\BotVang\BreakoutEA.mq5' -Instance 3   (3 = live, 4 = live2)
# -RiskPct 2 = lot so that the initial stop loses 2% of the current balance (cent $50 emulation = Standard demo balance 5,000 USD,
# same lot numbers; 1% is below the minimum lot with 2026 gold ATR). -Signal 0 = Donchian H4 (default), 1 = previous-day high/low.
# -AllowShort adds sell breakouts (lost money on gold 2020-2026 in every test; pass it for -Signal 2 to mirror the original's 33% shorts).
# -Exit 0 ATR trail / 1 Turtle channel / 2 fixed 2R.
# Writes MQL5\Presets\breakout_live.set + breakout.ini, removes the terminal's saved charts (so no other EA is restored), then opens
# the terminal with the EA attached to <Symbol>,H4. Journal: Common\Files\Breakout\demo\<Version>\. Closing the terminal leaves
# open positions (with their SL/TP) on the server; start again to resume management.
param(
    [ValidateSet('live','live2')][string]$Terminal='live',
    [ValidatePattern('\A[A-Za-z0-9_.]{1,32}\z')][string]$Symbol='XAUUSD',
    [ValidateSet(0,1,2)][int]$Signal=0,
    [ValidateRange(0,20)][double]$RiskPct=2,
    [ValidateRange(0.01,1.0)][double]$Lot=0.01,
    [ValidateSet(0,1,2)][int]$Exit=2,
    [switch]$AllowShort,
    [switch]$CloseEod,
    [ValidatePattern('\A[A-Za-z0-9_\-]{1,40}\z')][string]$Version='BREAKOUT-1-DEMO',
    [switch]$CheckOnly
)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo=Split-Path $PSScriptRoot -Parent
$terminalDir=Join-Path $repo ('local\grid-stop-20261008\'+$Terminal)
$exe=Join-Path $terminalDir 'terminal64.exe'
$ex5=Join-Path $terminalDir 'MQL5\Experts\BotVang\BreakoutEA.ex5'
foreach($f in @($exe,$ex5)){if(-not (Test-Path $f)){throw "Missing: $f"}}
$running=Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -and $_.Path.StartsWith($terminalDir+'\',[StringComparison]::OrdinalIgnoreCase)}
if($running){throw "Terminal $Terminal already running (pid $($running.Id -join ','))"}
if(-not (Test-Path (Join-Path $terminalDir 'config\accounts.dat'))){throw "Terminal $Terminal has no saved login"}
$c=[Globalization.CultureInfo]::InvariantCulture
$short=$(if($AllowShort){'true'}else{'false'}); $eod=$(if($CloseEod -or $Signal -eq 2){'true'}else{'false'})
$set="InpSignal=$Signal`r`nInpRiskPct=$($RiskPct.ToString($c))`r`nInpLot=$($Lot.ToString($c))`r`nInpExitMode=$Exit`r`nInpAllowLong=true`r`nInpAllowShort=$short`r`nInpCloseEod=$eod`r`nInpFolder=Breakout\demo\$Version`r`nInpJournal=true`r`n"
# -Signal 2 = Gold-Trade-Pro-like daily-level breakout (closest fingerprint found = variant v4 in docs/research/151): D1 ATR/EMA, H1 confirm,
# previous-day high/low only, stop 1 x ATR(D1), target 1.1 R, HL trailing 3 bars, close at 20:00 server, both sides, max 3 positions.
if($Signal -eq 2){$set+="InpTf=16408`r`nInpConfirmTf=16385`r`nInpAtrPeriod=14`r`nInpStopAtr=1.0`r`nInpTargetR=1.1`r`nInpHlBars=3`r`nInpEodHour=20`r`nInpMaxPos=3`r`nInpLvlPrevWeek=false`r`nInpLvlPivot=false`r`nInpLvlAsia=false`r`nInpUseTrend=false`r`n"}
$ini="[Experts]`r`nEnabled=1`r`nAllowLiveTrading=1`r`nAllowDllImport=0`r`n[StartUp]`r`nExpert=BotVang\BreakoutEA`r`nExpertParameters=breakout_live.set`r`nSymbol=$Symbol`r`nPeriod=H4`r`n"
if($CheckOnly){Write-Host "CHECK OK. Would start terminal $Terminal, $Symbol H4 with:";Write-Host $set;exit 0}
$enc=[Text.UnicodeEncoding]::new($false,$true)
Get-ChildItem (Join-Path $terminalDir 'MQL5\Profiles\Charts') -Recurse -Filter '*.chr' -ErrorAction SilentlyContinue | Remove-Item
New-Item -ItemType Directory -Force (Join-Path $terminalDir 'MQL5\Presets') | Out-Null
[IO.File]::WriteAllText((Join-Path $terminalDir 'MQL5\Presets\breakout_live.set'),$set,$enc)
[IO.File]::WriteAllText((Join-Path $terminalDir 'breakout.ini'),$ini,$enc)
$p=Start-Process -FilePath $exe -ArgumentList '/portable',('/config:"'+(Join-Path $terminalDir 'breakout.ini')+'"') -WorkingDirectory $terminalDir -PassThru
Write-Host "Started terminal $Terminal pid $($p.Id): BreakoutEA $Symbol H4 signal $Signal risk $RiskPct% exit $Exit short $short. Journal: Common\Files\Breakout\demo\$Version"
