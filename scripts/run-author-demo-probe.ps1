param([Parameter(Mandatory=$true)][ValidateSet('live','live2')][string]$Terminal,
      [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_]+$')][string]$RunName)
$ErrorActionPreference='Stop'
$repo=Split-Path $PSScriptRoot -Parent
$dir=Join-Path $repo ('local\grid-stop-20261008\'+$Terminal)
$exe=Join-Path $dir 'terminal64.exe'
if((Resolve-Path -LiteralPath $dir).Path -ne $dir -or (Get-Item -LiteralPath $dir -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'UNEXPECTED_TERMINAL'}
if(Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq $exe}){throw 'TERMINAL_BUSY_NO_RESTART'}
$build=Join-Path $repo 'local\author-observer-20261010\compile-terminal\MQL5\Scripts\BotVang\AuthorDemoAccountProbe'
if(-not (Test-Path -LiteralPath ($build+'.ex5')) -or [IO.File]::ReadAllText(($build+'.log'),[Text.Encoding]::Unicode) -notmatch 'Result: 0 errors, 0 warnings,'){throw 'CLEAN_PROBE_BUILD_REQUIRED'}
$record=Join-Path $repo ('local\author-demo-20261010\'+$RunName)
$output=Join-Path $env:APPDATA ('MetaQuotes\Terminal\Common\Files\ResearchSignals\demo123\probes\'+$RunName+'.csv')
$ini=Join-Path $dir ($RunName+'.ini'); $preset=Join-Path $dir ('MQL5\Presets\'+$RunName+'.set')
foreach($path in @($record,$output,$ini,$preset)){if(Test-Path -LiteralPath $path){throw 'EVIDENCE_EXISTS'}}
New-Item -ItemType Directory -Path $record | Out-Null
Copy-Item -LiteralPath ($build+'.ex5') -Destination (Join-Path $dir 'MQL5\Scripts\BotVang\AuthorDemoAccountProbe.ex5')
$enc=[Text.UnicodeEncoding]::new($false,$true)
$config="[Experts]`r`nEnabled=0`r`nAllowLiveTrading=0`r`nAllowDllImport=0`r`n[StartUp]`r`nScript=BotVang\AuthorDemoAccountProbe`r`nScriptParameters=$RunName.set`r`nSymbol=BTCUSD`r`nPeriod=M1`r`n"
[IO.File]::WriteAllText($ini,$config,$enc)
[IO.File]::WriteAllText($preset,"InpRun=$RunName`r`nInpCloseTerminal=true`r`n",$enc)
[ordered]@{run=$RunName;terminal=$Terminal;authority='READ_ONLY_NO_ORDERS';binary_sha256=(Get-FileHash -LiteralPath ($build+'.ex5')).Hash.ToLowerInvariant();output=$output;utc=[DateTime]::UtcNow.ToString('o')} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $record 'launch.json') -Encoding utf8
$process=Start-Process -FilePath $exe -ArgumentList '/portable',('/config:"'+$ini+'"') -WorkingDirectory $dir -WindowStyle Hidden -PassThru
[pscustomobject]@{Pid=$process.Id;Evidence=$record;Output=$output;Authority='READ_ONLY_NO_ORDERS'} | ConvertTo-Json
