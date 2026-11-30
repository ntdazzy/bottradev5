# Starts GridStop on a demo account in an ISOLATED portable terminal: local\grid-stop-20261008\live (-Terminal live) or
# local\grid-stop-20261008\live2 (-Terminal live2). Each terminal uses the login saved in its own config by the operator;
# this script never types or stores a password and never touches the main MT5. The EA itself refuses non-demo accounts.
# Writes MQL5\Presets\gridstop_live.set + live.ini, then opens the terminal with the EA attached to <Symbol>,M1.
# -Mode 0 = close all and re-seed (shared trailing SL); -Mode 1 = clip-like (own SL per position, winners held).
# GridStop keeps real BUY STOP / SELL STOP orders on the server, each with its own SL. Closing the terminal leaves
# positions and pending orders on the server; start again to resume.
# -Flatten starts the EA with InpOnTo in the past: it closes all positions, deletes all pending orders and stays idle.
# -OpenOnly opens the terminal without the EA (first login of a new account: the operator logs in and saves it).
param(
    [ValidateSet('live','live2')][string]$Terminal='live',
    [ValidateRange(0,1)][int]$Mode=0,
    [ValidateRange(0,1)][int]$SideClose=1,
    [ValidatePattern('\A[A-Za-z0-9_.]{1,32}\z')][string]$Symbol='XAUUSD',
    [ValidateRange(0.01,1.0)][double]$Lot=0.03,
    [ValidateRange(0.01,5.0)][double]$FirstOffset=0.10,
    [ValidateRange(0.05,50.0)][double]$Step=0.30,
    [ValidateRange(0.01,50.0)][double]$Trail=0.30,
    [double]$BeTrigger=-1,
    [ValidateRange(2,100)][int]$MaxOrders=20,
    [ValidateRange(1,200)][int]$MaxPositions=20,
    [double]$LockStart=-1,
    [ValidateRange(0.0,100.0)][double]$LockKeep=0.0,
    [double]$LockTrail=-1,
    [ValidateRange(0.0,1000.0)][double]$BasketLock=0.0,
    [ValidateRange(0.0,0.99)][double]$BasketKeep=0.5,
    [bool]$UseTp=$true,
    [ValidateRange(0.0,50.0)][double]$SlPushStep=0.10,
    [ValidateRange(0.0,50.0)][double]$MaxSpread=0.0,
    [ValidateRange(3,1000)][int]$MaxReq1m=90,
    [ValidateRange(3,10000)][int]$MaxReq30m=1500,
    [ValidateRange(1,999)][int]$SeedReserve=12,
    [ValidatePattern('\A[A-Za-z0-9_\-]{0,40}\z')][string]$Version='',
    [switch]$Flatten,
    [switch]$OpenOnly,
    [switch]$CheckOnly
)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
if($BeTrigger -lt 0){$BeTrigger=if($Mode -eq 0){0.01}else{0.0}}   # mode 0: SL jumps to the newest entry as soon as price passes it
if($LockStart -lt 0){$LockStart=if($Mode -eq 0){0.0}else{3.0}}    # mode 1: lock profit from +3.0 (best clip-mode setting in tests)
if($LockTrail -lt 0){$LockTrail=if($Mode -eq 0){1.0}else{3.0}}
if($BeTrigger -gt 5){throw "BeTrigger ($BeTrigger) must be 0..5"}
if($Version -eq ''){$Version=if($Mode -eq 0){'GRIDSTOP-31-RESEED'}else{'GRIDSTOP-31-CLIP'}}
if(2 * $MaxOrders + $SeedReserve -gt $MaxReq1m){throw "2 x MaxOrders + SeedReserve ($(2 * $MaxOrders + $SeedReserve)) must not exceed MaxReq1m ($MaxReq1m)"}
if($MaxReq1m -gt $MaxReq30m){throw "MaxReq1m ($MaxReq1m) must not exceed MaxReq30m ($MaxReq30m)"}
$repo=Split-Path $PSScriptRoot -Parent
$terminalDir=Join-Path $repo ('local\grid-stop-20261008\'+$Terminal)
$exe=Join-Path $terminalDir 'terminal64.exe'
$ex5=Join-Path $terminalDir 'MQL5\Experts\BotVang\GridStopEA.ex5'
foreach($f in @($exe,$ex5)){if(-not (Test-Path $f)){throw "Missing: $f"}}
$running=Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -and $_.Path.StartsWith($terminalDir+'\',[StringComparison]::OrdinalIgnoreCase)}
if($running){throw "Terminal $Terminal already running (pid $($running.Id -join ','))"}
$enc=[Text.UnicodeEncoding]::new($false,$true)
if($OpenOnly){
    $p=Start-Process -FilePath $exe -ArgumentList '/portable' -WorkingDirectory $terminalDir -PassThru
    Write-Host "Opened terminal $Terminal pid $($p.Id) without the EA. Log in to the demo account there (File > Login to Trade Account, tick Save password)."
    exit 0
}
if(-not (Test-Path (Join-Path $terminalDir 'config\accounts.dat'))){throw "Terminal $Terminal has no saved login yet: run with -OpenOnly and log in first"}
$c=[Globalization.CultureInfo]::InvariantCulture
function F([double]$v){$v.ToString($c)}
$tp=if($UseTp){'true'}else{'false'}
$set="InpMode=$Mode`r`nInpSideClose=$(if($SideClose -eq 1){'true'}else{'false'})`r`nInpLot=$(F $Lot)`r`nInpFirstOffset=$(F $FirstOffset)`r`nInpStep=$(F $Step)`r`nInpTrail=$(F $Trail)`r`nInpBeTrigger=$(F $BeTrigger)`r`nInpMaxOrders=$MaxOrders`r`nInpMaxPositions=$MaxPositions`r`nInpLockStart=$(F $LockStart)`r`nInpLockKeep=$(F $LockKeep)`r`nInpLockTrail=$(F $LockTrail)`r`nInpBasketLock=$(F $BasketLock)`r`nInpBasketKeep=$(F $BasketKeep)`r`nInpUseTp=$tp`r`nInpPivotWing=3`r`nInpPivotLookback=100`r`nInpTpMinDist=0.30`r`nInpSlPushStep=$(F $SlPushStep)`r`nInpMaxSpread=$(F $MaxSpread)`r`nInpMaxReq1m=$MaxReq1m`r`nInpMaxReq30m=$MaxReq30m`r`nInpSeedReserve=$SeedReserve`r`nInpMagic=20261008`r`nInpFolder=GridStop\demo\$Version`r`nInpJournal=true`r`nInpOnFrom=0`r`nInpOnTo=$(if($Flatten){1}else{0})`r`n"
$ini="[Experts]`r`nEnabled=1`r`nAllowLiveTrading=1`r`nAllowDllImport=0`r`n[StartUp]`r`nExpert=BotVang\GridStopEA`r`nExpertParameters=gridstop_live.set`r`nSymbol=$Symbol`r`nPeriod=M1`r`n"
if($CheckOnly){Write-Host "CHECK OK. Would start terminal $Terminal, $Symbol M1 with:";Write-Host $set;exit 0}
# MT5 restores the charts saved at the last exit (with the EA and its OLD inputs) and would then attach a second
# copy from [StartUp]. Remove the saved charts of this isolated terminal so only the new chart runs the EA.
Get-ChildItem (Join-Path $terminalDir 'MQL5\Profiles\Charts') -Recurse -Filter '*.chr' -ErrorAction SilentlyContinue | Remove-Item
New-Item -ItemType Directory -Force (Join-Path $terminalDir 'MQL5\Presets') | Out-Null
[IO.File]::WriteAllText((Join-Path $terminalDir 'MQL5\Presets\gridstop_live.set'),$set,$enc)
[IO.File]::WriteAllText((Join-Path $terminalDir 'live.ini'),$ini,$enc)
$p=Start-Process -FilePath $exe -ArgumentList '/portable',('/config:"'+(Join-Path $terminalDir 'live.ini')+'"') -WorkingDirectory $terminalDir -PassThru
Write-Host "Started terminal $Terminal (mode $Mode) pid $($p.Id). Journal: Common\Files\GridStop\demo\$Version"
