param([Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_]+$')][string]$RunName)
$ErrorActionPreference='Stop'
$repo=Split-Path $PSScriptRoot -Parent
$terminal=Join-Path $repo 'local\wave3-demo-55\terminal'
$exe=Join-Path $terminal 'terminal64.exe'
if((Resolve-Path -LiteralPath $terminal).Path -ne $terminal -or (Get-Item -LiteralPath $terminal -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'UNEXPECTED_TERMINAL'}
if(Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq $exe}){throw 'TEST_TERMINAL_BUSY'}
$build=Join-Path $repo 'local\author-observer-20261010\compile-terminal\MQL5\Scripts\BotVang\AuthorDemoSelfTest'
if(-not (Test-Path -LiteralPath ($build+'.ex5')) -or [IO.File]::ReadAllText(($build+'.log'),[Text.Encoding]::Unicode) -notmatch 'Result: 0 errors, 0 warnings,'){throw 'CLEAN_BUILD_REQUIRED'}
$record=Join-Path $repo ('local\author-demo-20261010\'+$RunName)
$output=Join-Path $env:APPDATA ('MetaQuotes\Terminal\Common\Files\ResearchSignals\demo123\tests\'+$RunName)
$ini=Join-Path $terminal ($RunName+'.ini'); $preset=Join-Path $terminal ('MQL5\Presets\'+$RunName+'.set')
foreach($path in @($record,$output,$ini,$preset)){if(Test-Path -LiteralPath $path){throw 'EVIDENCE_EXISTS'}}
New-Item -ItemType Directory -Path $record | Out-Null
Copy-Item -LiteralPath ($build+'.ex5') -Destination (Join-Path $terminal 'MQL5\Scripts\BotVang\AuthorDemoSelfTest.ex5')
$enc=[Text.UnicodeEncoding]::new($false,$true)
$config="[Experts]`r`nEnabled=0`r`nAllowLiveTrading=0`r`nAllowDllImport=0`r`n[StartUp]`r`nScript=BotVang\AuthorDemoSelfTest`r`nScriptParameters=$RunName.set`r`nSymbol=XAUUSDm`r`nPeriod=M1`r`n"
[IO.File]::WriteAllText($ini,$config,$enc); [IO.File]::WriteAllText($preset,"InpRun=$RunName`r`nInpCloseTerminal=true`r`n",$enc)
[ordered]@{run=$RunName;authority='PURE_FUNCTIONS_AND_REAL_FILES_NO_ORDERS';binary_sha256=(Get-FileHash -LiteralPath ($build+'.ex5')).Hash.ToLowerInvariant();utc=[DateTime]::UtcNow.ToString('o');output=$output} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $record 'launch.json') -Encoding utf8
$p=Start-Process -FilePath $exe -ArgumentList '/portable',('/config:"'+$ini+'"') -WorkingDirectory $terminal -WindowStyle Hidden -PassThru
[pscustomobject]@{Pid=$p.Id;Evidence=$record;Output=$output;Authority='PURE_FUNCTIONS_AND_REAL_FILES_NO_ORDERS'} | ConvertTo-Json
