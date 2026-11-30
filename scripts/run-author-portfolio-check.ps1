param([Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_]+$')][string]$RunName,
      [ValidateSet('Sources','Broker','Control','Protection')][string]$Mode='Sources')
$ErrorActionPreference='Stop'
$repo=Split-Path $PSScriptRoot -Parent
$terminal=Join-Path $repo 'local\wave3-demo-55\terminal'; $exe=Join-Path $terminal 'terminal64.exe'
if((Resolve-Path -LiteralPath $terminal).Path -ne $terminal -or (Get-Item -LiteralPath $terminal -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'UNEXPECTED_TEST_TERMINAL'}
if(Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq $exe}){throw 'TEST_TERMINAL_BUSY'}
$record=Join-Path $repo ('local\author-portfolio-20261011\'+$RunName)
$name=if($Mode -eq 'Protection'){'AuthorPortfolioProtectionCheck'}elseif($Mode -eq 'Broker'){'AuthorPortfolioBrokerCheck'}elseif($Mode -eq 'Control'){'AuthorPortfolioControlCheck'}else{'AuthorPortfolioCheck'}
if($Mode -ne 'Sources'){
 if(Test-Path -LiteralPath $record){throw 'EVIDENCE_EXISTS'}
 $output=Join-Path $env:APPDATA ('MetaQuotes\Terminal\Common\Files\ResearchSignals\portfolio126\checks\'+$RunName)
 if(Test-Path -LiteralPath $output){throw 'OUTPUT_EXISTS'}
 $sources=[ordered]@{}
 foreach($path in @('Include\BotVang\AuthorPortfolio\Broker.mqh','Include\BotVang\AuthorPortfolio\Contract.mqh','Include\BotVang\AuthorPortfolio\Catalogue.mqh','Include\BotVang\AuthorObserver\Contract.mqh',('Scripts\BotVang\'+$name+'.mq5'))){
  $file=Join-Path $repo ('mql5\'+$path); $sources[$file]=(Get-FileHash -LiteralPath $file).Hash.ToLowerInvariant()
 }
 if($Mode -eq 'Control'){
  foreach($path in @('Include\BotVang\AuthorPortfolio\Control.mqh','Include\BotVang\AuthorPortfolio\Panel.mqh')){
   $file=Join-Path $repo ('mql5\'+$path); $sources[$file]=(Get-FileHash -LiteralPath $file).Hash.ToLowerInvariant()
  }
 }
 if($Mode -eq 'Protection'){
  foreach($path in @('Include\BotVang\AuthorPortfolio\Protection.mqh','Include\BotVang\AuthorPortfolio\Store.mqh','Include\BotVang\AuthorPortfolio\Panel.mqh','Include\BotVang\AuthorPortfolio\Control.mqh','Scripts\BotVang\AuthorPortfolioBrokerCheck.mq5')){
   $file=Join-Path $repo ('mql5\'+$path); $sources[$file]=(Get-FileHash -LiteralPath $file).Hash.ToLowerInvariant()
  }
 }
 New-Item -ItemType Directory -Path $record | Out-Null
 $r=[pscustomobject]@{sources=[pscustomobject]$sources;runs=1}
}else{
$r=Get-Content -LiteralPath (Join-Path $record 'prepared.json') -Raw | ConvertFrom-Json
foreach($key in @('manifest','levels')){if((Get-FileHash -LiteralPath $r.$key).Hash.ToLowerInvariant() -ne $r.($key+'_sha256')){throw 'INPUT_CHANGED'}}
foreach($item in $r.sources.PSObject.Properties){if((Get-FileHash -LiteralPath $item.Name).Hash.ToLowerInvariant() -ne $item.Value){throw 'SOURCE_CHANGED'}}
foreach($case in $r.cases){
 foreach($key in @('input','reference','expected')){if((Get-FileHash -LiteralPath $case.$key).Hash.ToLowerInvariant() -ne $case.($key+'_sha256')){throw 'SOURCE_OR_REFERENCE_CHANGED'}}
 foreach($key in @('output','prefix_output','copied_output')){if(Test-Path -LiteralPath $case.$key){throw 'OUTPUT_EXISTS'}}
}
}
$build=Join-Path $repo ('local\author-portfolio-20261011\compile-terminal\MQL5\Scripts\BotVang\'+$name)
if(-not (Test-Path -LiteralPath ($build+'.ex5')) -or [IO.File]::ReadAllText(($build+'.log'),[Text.Encoding]::Unicode) -notmatch 'Result: 0 errors, 0 warnings,'){throw 'CLEAN_BUILD_REQUIRED'}
& (Join-Path $PSScriptRoot 'check-author-build.ps1') -BuildBase $build
$ini=Join-Path $terminal ($RunName+'.ini'); $preset=Join-Path $terminal ('MQL5\Presets\'+$RunName+'.set')
foreach($path in @($ini,$preset,(Join-Path $record 'launch.json'))){if(Test-Path -LiteralPath $path){throw 'LAUNCH_EXISTS'}}
Copy-Item -LiteralPath ($build+'.ex5') -Destination (Join-Path $terminal ('MQL5\Scripts\BotVang\'+$name+'.ex5'))
$enc=[Text.UnicodeEncoding]::new($false,$true)
$settings="InpRun=$RunName`r`nInpCloseTerminal=true`r`n"
if($Mode -eq 'Sources'){$settings+="InpManifest=$($r.manifest_relative)`r`nInpLevels=$($r.levels_relative)`r`n"}
$config="[Experts]`r`nEnabled=0`r`nAllowLiveTrading=0`r`nAllowDllImport=0`r`n[StartUp]`r`nScript=BotVang\$name`r`nScriptParameters=$RunName.set`r`nSymbol=XAUUSDm`r`nPeriod=M1`r`n"
[IO.File]::WriteAllText($ini,$config,$enc); [IO.File]::WriteAllText($preset,$settings,$enc)
$authority=if($Mode -eq 'Protection'){'FAKE_BROKER_APIS_PROFIT_MANAGEMENT_NO_REAL_ORDERS'}elseif($Mode -eq 'Broker'){'FAKE_BROKER_APIS_NO_REAL_ORDERS'}elseif($Mode -eq 'Control'){'ISOLATED_SETTINGS_AND_PANEL_NO_ORDERS'}else{'PURE_FILES_AND_FROZEN_BARS_NO_ORDERS'}
[ordered]@{run=$RunName;configuration=$config;settings=$settings;binary_sha256=(Get-FileHash -LiteralPath ($build+'.ex5')).Hash.ToLowerInvariant();sources=$r.sources;authority=$authority;utc=[DateTime]::UtcNow.ToString('o')} | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $record 'launch.json') -Encoding utf8
$p=Start-Process -FilePath $exe -ArgumentList '/portable',('/config:"'+$ini+'"') -WorkingDirectory $terminal -WindowStyle Hidden -PassThru
[pscustomobject]@{Pid=$p.Id;Cases=$r.runs;Evidence=$record;Authority=$authority} | ConvertTo-Json
