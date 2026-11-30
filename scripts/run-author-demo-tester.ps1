param([Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_]+$')][string]$RunName,
      [ValidateSet('Gold','Btc')][string]$Asset='Gold',
      [ValidatePattern('^2026\.0[56]\.\d{2}$')][string]$From='2026.05.15',
      [ValidatePattern('^2026\.0[56]\.\d{2}$')][string]$To='2026.05.23',
      [switch]$Portfolio,
      [switch]$Control126,
      [switch]$Protection144,
      [ValidateRange(0.01,0.05)][double]$Lot=.01,
      [ValidateRange(1,100000)][double]$Deposit=200)
$ErrorActionPreference='Stop'
if($Control126 -and -not $Portfolio){throw 'CONTROL_REQUIRES_PORTFOLIO_TESTER'}
if($Protection144 -and (-not $Portfolio -or $Control126)){throw 'PROTECTION_REQUIRES_CURRENT_PORTFOLIO_TESTER'}
if($Lot -ne .01 -and -not $Protection144){throw 'CHANGED_LOT_ONLY_FOR_EXPLICIT_PROTECTION_TEST'}
if([Math]::Abs($Lot/.01-[Math]::Round($Lot/.01)) -gt 1e-8){throw 'LOT_NOT_ON_001_GRID'}
if($Asset -eq 'Btc'){throw 'BTC_NATIVE_PREFETCH_EXCEEDS_ALLOWED_MONTH_SCOPE_USE_VERIFIED_FROZEN_INPUTS_OR_AUTHORIZED_DEMO'}
if($Deposit -ne [Math]::Floor($Deposit)){throw 'NATIVE_TESTER_TRUNCATES_FRACTIONAL_DEPOSIT_USE_AN_EXPLICIT_WHOLE_TEST_AMOUNT_NOT_A_DEMO_BALANCE_CHANGE'}
$repo=Split-Path $PSScriptRoot -Parent
$terminal=Join-Path $repo 'local\wave3-demo-55\terminal'; $exe=Join-Path $terminal 'terminal64.exe'
if((Resolve-Path -LiteralPath $terminal).Path -ne $terminal -or (Get-Item -LiteralPath $terminal -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'UNEXPECTED_TEST_TERMINAL'}
if(Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq $exe}){throw 'TEST_TERMINAL_BUSY'}
$start=[DateTime]::ParseExact($From,'yyyy.MM.dd',[Globalization.CultureInfo]::InvariantCulture)
$end=[DateTime]::ParseExact($To,'yyyy.MM.dd',[Globalization.CultureInfo]::InvariantCulture)
if($start -lt [DateTime]'2026-05-01' -or $end -gt [DateTime]'2026-06-30' -or $start -ge $end){throw 'ONLY_APPROVED_MAY_JUNE_WINDOW'}
$expert=if($Portfolio){'PortfolioMultiDemo'}else{'ResearchMultiDemo'}
if($Protection144){$expert='PortfolioProtectedDemo'}
$workspace=if($Portfolio){'author-portfolio-20261011'}else{'author-demo-20261010'}
$namespace=if($Portfolio){'portfolio126'}else{'demo123'}
if($Protection144){$namespace='portfolio144'}
$compiler=if($Portfolio){'author-portfolio-20261011'}else{'author-observer-20261010'}
$build=Join-Path $repo "local\$compiler\compile-terminal\MQL5\Experts\BotVang\$expert"
$binary=$build+'.ex5'
$controlSources=@{}
if($Control126){
 $control=Join-Path $repo 'local\author-portfolio-review-20261011'
 $baseline=Get-Content -LiteralPath (Join-Path $control 'baseline.json') -Raw | ConvertFrom-Json
 $approved=Get-Content -LiteralPath (Join-Path $repo 'local\author-portfolio-20261011\qualification-btc.json') -Raw | ConvertFrom-Json
 $binary=Join-Path $control 'before\PortfolioMultiDemo.ex5'
 if((Get-FileHash -LiteralPath $binary).Hash.ToLowerInvariant() -ne $approved.binary_sha256 -or $baseline.running_binary_sha256 -ne $approved.binary_sha256){throw 'CONTROL_BINARY_CHANGED'}
 foreach($item in $approved.sources.PSObject.Properties){
  $relative=$item.Name.Substring($repo.Length+1)
  if(-not $item.Name.StartsWith($repo+'\',[StringComparison]::OrdinalIgnoreCase)){throw 'CONTROL_SOURCE_OUTSIDE_REPOSITORY'}
  $copy=Join-Path $control ('before\'+$relative)
  if((Get-FileHash -LiteralPath $copy).Hash.ToLowerInvariant() -ne $item.Value){throw 'CONTROL_SOURCE_CHANGED'}
  $controlSources[$copy]=$item.Value
 }
}else{
 if(-not (Test-Path -LiteralPath $binary) -or [IO.File]::ReadAllText(($build+'.log'),[Text.Encoding]::Unicode) -notmatch 'Result: 0 errors, 0 warnings,'){throw 'CLEAN_BUILD_REQUIRED'}
 if($Portfolio){& (Join-Path $PSScriptRoot 'check-author-build.ps1') -BuildBase $build}
}
$record=Join-Path $repo ("local\$workspace\"+$RunName)
$output=Join-Path $env:APPDATA ("MetaQuotes\Terminal\Common\Files\ResearchSignals\$namespace\tester\"+$RunName)
$ini=Join-Path $terminal ($RunName+'.ini'); $preset=Join-Path $terminal ('MQL5\Profiles\Tester\'+$RunName+'.set')
foreach($path in @($record,$output,$ini,$preset)){if(Test-Path -LiteralPath $path){throw 'EVIDENCE_EXISTS'}}
New-Item -ItemType Directory -Path $record | Out-Null
Copy-Item -LiteralPath $binary -Destination (Join-Path $terminal "MQL5\Experts\BotVang\$expert.ex5")
$symbol=if($Asset -eq 'Gold'){'XAUUSDm'}else{'BTCUSDm'}
$mode=if($Asset -eq 'Gold'){0}else{1}
$leverage=if($Asset -eq 'Gold'){'1:2000'}else{'1:400'}
$amount=$Deposit.ToString([Globalization.CultureInfo]::InvariantCulture)
$settings="InpAsset=$mode`r`nInpSymbol=$symbol`r`nInpAccountLast4=1234`r`nInpEnableDemo=true`r`nInpAccountKey=`r`nInpStartBalance=$amount`r`nInpTesterRun=$RunName`r`n"
if($Protection144){$settings+="InpLot=$($Lot.ToString([Globalization.CultureInfo]::InvariantCulture))`r`nInpBreakeven=true`r`nInpBreakevenR=1`r`nInpPartialPercent=50`r`nInpPartialR=1`r`n"}
$config="[Experts]`r`nEnabled=0`r`nAllowLiveTrading=0`r`nAllowDllImport=0`r`n[Tester]`r`nExpert=BotVang\$expert.ex5`r`nExpertParameters=$RunName.set`r`nSymbol=$symbol`r`nPeriod=M1`r`nLogin=1234`r`nModel=4`r`nFromDate=$From`r`nToDate=$To`r`nDeposit=$amount`r`nCurrency=USD`r`nLeverage=$leverage`r`nExecutionMode=0`r`nOptimization=0`r`nVisual=0`r`nUseLocal=1`r`nUseRemote=0`r`nUseCloud=0`r`nReport=reports\$RunName`r`nReplaceReport=0`r`nShutdownTerminal=1`r`n"
$enc=[Text.UnicodeEncoding]::new($false,$true)
[IO.File]::WriteAllText($ini,$config,$enc); [IO.File]::WriteAllText($preset,$settings,$enc)
$hashes=@{}
$dirs=if($Portfolio){@('mql5\Include\BotVang\AuthorObserver','mql5\Include\BotVang\AuthorCandidates','mql5\Include\BotVang\AuthorPortfolio')}else{@('mql5\Include\BotVang\AuthorObserver','mql5\Include\BotVang\AuthorDemo')}
foreach($dir in $dirs){
 foreach($file in Get-ChildItem -LiteralPath (Join-Path $repo $dir) -File){$hashes[$file.FullName]=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()}
}
$source=Join-Path $repo "mql5\Experts\BotVang\$expert.mq5"
$hashes[$source]=(Get-FileHash -LiteralPath $source).Hash.ToLowerInvariant()
if($Protection144){$source=Join-Path $repo 'mql5\Experts\BotVang\PortfolioMultiDemo.mq5';$hashes[$source]=(Get-FileHash -LiteralPath $source).Hash.ToLowerInvariant()}
if($Control126){$hashes=$controlSources}
[ordered]@{run=$RunName;asset=$Asset;authority='MT5_TESTER_NOT_DEMO';control126=[bool]$Control126;protection144=[bool]$Protection144;configuration=$config;settings=$settings;source_sha256=$hashes;binary_sha256=(Get-FileHash -LiteralPath $binary).Hash.ToLowerInvariant();output=$output;utc=[DateTime]::UtcNow.ToString('o')} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $record 'launch.json') -Encoding utf8
$p=Start-Process -FilePath $exe -ArgumentList '/portable',('/config:"'+$ini+'"') -WorkingDirectory $terminal -WindowStyle Hidden -PassThru
[pscustomobject]@{Pid=$p.Id;Asset=$Asset;Evidence=$record;Output=$output;Authority='MT5_TESTER_NOT_DEMO';Deposit=$Deposit} | ConvertTo-Json
