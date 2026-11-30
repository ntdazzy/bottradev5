# GridStop Strategy Tester run in the ISOLATED terminal local\grid-stop-20261008\terminal only (/portable).
# Never stops, configures or attaches to the main MT5. [Experts] Enabled=0 and AllowLiveTrading=0 always.
# Model=4 (every tick based on real ticks). Waits for the terminal to exit, then prints where the report is.
# -Symbol XAUUSDm_Z0 = zero-spread copy (make it first with GridStopMakeZeroSpread). -Instance 2 = terminal2.
# -Params "Name=Value;Name=Value" sets EA inputs (no CR/LF; names must be EA inputs, i.e. start with Inp).
# -Expert FlipTrailEA / SmcBotEA / SnrScalpEA runs that bot instead (journal in Common\Files\FlipTrail|SmcBot|SnrScalp\tests\<RunName>).
# -Model 1 = 1 minute OHLC (years without real ticks); default 4 = every tick based on real ticks.
# -Expert GoldBreakoutEA / GoldLondonBreakout = third-party reference EAs (source read first) in MQL5\Experts\Research.
param(
    [Parameter(Mandatory=$true)][ValidatePattern('\A[a-zA-Z0-9_]{1,64}\z')][string]$RunName,
    [ValidatePattern('\A\d{4}\.\d{2}\.\d{2}\z')][string]$From='2026.09.16',
    [ValidatePattern('\A\d{4}\.\d{2}\.\d{2}\z')][string]$To='2026.09.17',
    [ValidateRange(100,10000000)][int]$Deposit=500,
    [ValidateSet('M1','M5','M15','M30','H1','H4','D1')][string]$Period='M1',
    [ValidateRange(0,5000)][int]$DelayMs=0,
    [string]$Params='',
    [ValidateRange(1,600)][int]$TimeoutMin=120,
    [ValidateSet('XAUUSDm','XAUUSDm_Z0')][string]$Symbol='XAUUSDm',
    [ValidateSet(1,2)][int]$Instance=1,
    [ValidateSet('GridStopEA','FlipTrailEA','SmcBotEA','ScalpEmaEA','ZoneWickEA','ZoneWickBarExport','SnrScalpEA','BreakoutEA','GoldLevelsEA','SfpEA','GoldBreakoutEA','GoldLondonBreakout')][string]$Expert='GridStopEA',
    [ValidateSet(1,4)][int]$Model=4
)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
if("$RunName$From$To$Params" -match "[`r`n]"){throw 'CR/LF is not allowed in any parameter'}
$culture=[Globalization.CultureInfo]::InvariantCulture
$fromDate=[datetime]::ParseExact($From,'yyyy.MM.dd',$culture);$toDate=[datetime]::ParseExact($To,'yyyy.MM.dd',$culture)
if($fromDate -gt $toDate){throw "From $From is after To $To"}
$repo=Split-Path $PSScriptRoot -Parent
$terminal=Join-Path $repo ('local\grid-stop-20261008\terminal'+$(if($Instance -eq 2){'2'}else{''}))
$exe=Join-Path $terminal 'terminal64.exe'
if(-not (Test-Path $exe)){throw "Isolated grid terminal missing: $terminal"}
function Get-GridTerminal{Get-Process terminal64,metatester64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -and $_.Path.StartsWith($terminal+'\',[StringComparison]::OrdinalIgnoreCase)}}
if(Get-GridTerminal){throw 'Isolated grid terminal is still running'}
$folder=$(switch($Expert){'FlipTrailEA'{'FlipTrail'}'SmcBotEA'{'SmcBot'}'SnrScalpEA'{'SnrScalp'}'BreakoutEA'{'Breakout'}'GoldLevelsEA'{'GoldLevels'}default{'GridStop'}})+'\tests\'+$RunName
# Third-party reference EAs (source read before use) live in MQL5\Experts\Research of the isolated terminal; no journal, use the report
$expertPath=$(if($Expert -in @('GoldBreakoutEA','GoldLondonBreakout')){'Research\'+$Expert+'.ex5'}else{'BotVang\'+$Expert+'.ex5'})
$resultRoot=Join-Path (Join-Path $env:APPDATA 'MetaQuotes\Terminal\Common\Files') $folder
if(Test-Path -LiteralPath $resultRoot){throw "Test data already exists: $folder"}
$settings="InpFolder=$folder`r`nInpJournal=true`r`n"
foreach($pair in ($Params -split ';' | Where-Object {$_ -ne ''})){
    if($pair -notmatch '\A(Inp[A-Za-z0-9_]{1,40})=([^=]{0,100})\z'){throw "Bad -Params item: $pair"}
    if($Matches[1] -eq 'InpFolder'){throw 'InpFolder is set by this script'}
    $settings+="$pair`r`n"
}
$encoding=[Text.UnicodeEncoding]::new($false,$true)
$presetDir=Join-Path $terminal 'MQL5\Profiles\Tester'
New-Item -ItemType Directory -Path $presetDir -Force | Out-Null
[IO.File]::WriteAllText((Join-Path $presetDir ($RunName+'.set')),$settings,$encoding)
$reportRel='reports\'+$RunName
$configuration="[Experts]`r`nEnabled=0`r`nAllowLiveTrading=0`r`nAllowDllImport=0`r`n[Tester]`r`nExpert=$expertPath`r`nExpertParameters=$RunName.set`r`nSymbol=$Symbol`r`nPeriod=$Period`r`nModel=$Model`r`nFromDate=$From`r`nToDate=$To`r`nDeposit=$Deposit`r`nCurrency=USD`r`nLeverage=1:2000`r`nExecutionMode=$DelayMs`r`nOptimization=0`r`nVisual=0`r`nUseLocal=1`r`nUseRemote=0`r`nUseCloud=0`r`nReport=$reportRel`r`nReplaceReport=0`r`nShutdownTerminal=1`r`n"
$ini=Join-Path $terminal ($RunName+'.ini')
[IO.File]::WriteAllText($ini,$configuration,$encoding)
New-Item -ItemType Directory -Path (Join-Path $terminal 'reports') -Force | Out-Null
$sw=[Diagnostics.Stopwatch]::StartNew()
$process=Start-Process -FilePath $exe -ArgumentList '/portable',('/config:"'+$ini+'"') -WorkingDirectory $terminal -WindowStyle Hidden -PassThru
$idle=0
while($sw.Elapsed.TotalMinutes -lt $TimeoutMin -and $idle -lt 3){Start-Sleep -Seconds 3;if(Get-GridTerminal){$idle=0}else{$idle++}}
$done=-not (Get-GridTerminal)
$report=Get-ChildItem (Join-Path $terminal 'reports') -Filter ($RunName+'*') -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName
[pscustomobject]@{Run=$RunName;Expert=$Expert;Model=$Model;Symbol=$Symbol;Instance=$Instance;From=$From;To=$To;Deposit=$Deposit;Period=$Period;DelayMs=$DelayMs;Params=$Params;Finished=$done;Seconds=[int]$sw.Elapsed.TotalSeconds;Journal=$resultRoot;Report=$report} | ConvertTo-Json
if(-not $done){exit 2}
