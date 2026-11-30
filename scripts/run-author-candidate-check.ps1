param([Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_]+$')][string]$RunName)
$ErrorActionPreference='Stop'
$repo=Split-Path $PSScriptRoot -Parent
$terminal=Join-Path $repo 'local\wave3-demo-55\terminal'; $exe=Join-Path $terminal 'terminal64.exe'
if((Resolve-Path -LiteralPath $terminal).Path -ne $terminal -or (Get-Item -LiteralPath $terminal -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'UNEXPECTED_TEST_TERMINAL'}
if(Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq $exe}){throw 'TEST_TERMINAL_BUSY'}
$record=Join-Path $repo ('local\author-candidates-20261010\'+$RunName)
$r=Get-Content -LiteralPath (Join-Path $record 'prepared.json') -Raw | ConvertFrom-Json
if((Get-FileHash -LiteralPath $r.manifest).Hash.ToLowerInvariant() -ne $r.manifest_sha256){throw 'MANIFEST_CHANGED'}
foreach($case in $r.cases){
 foreach($key in @('input','reference','source')){if((Get-FileHash -LiteralPath $case.$key).Hash.ToLowerInvariant() -ne $case.($key+'_sha256')){throw 'INPUT_OR_SOURCE_CHANGED'}}
 foreach($key in @('output','prefix_output')){if(Test-Path -LiteralPath $case.$key){throw 'OUTPUT_EXISTS'}}
}
$build=Join-Path $repo 'local\author-candidates-20261010\compile-terminal\MQL5\Scripts\BotVang\AuthorCandidateExport'
if(-not (Test-Path -LiteralPath ($build+'.ex5')) -or [IO.File]::ReadAllText(($build+'.log'),[Text.Encoding]::Unicode) -notmatch 'Result: 0 errors, 0 warnings,'){throw 'CLEAN_BUILD_REQUIRED'}
$ini=Join-Path $terminal ($RunName+'.ini'); $preset=Join-Path $terminal ('MQL5\Presets\'+$RunName+'.set')
foreach($path in @($ini,$preset,(Join-Path $record 'launch.json'))){if(Test-Path -LiteralPath $path){throw 'LAUNCH_EXISTS'}}
Copy-Item -LiteralPath ($build+'.ex5') -Destination (Join-Path $terminal 'MQL5\Scripts\BotVang\AuthorCandidateExport.ex5')
$enc=[Text.UnicodeEncoding]::new($false,$true)
$settings="InpManifest=$($r.manifest_relative)`r`nInpCloseTerminal=true`r`n"
$config="[Experts]`r`nEnabled=0`r`nAllowLiveTrading=0`r`nAllowDllImport=0`r`n[StartUp]`r`nScript=BotVang\AuthorCandidateExport`r`nScriptParameters=$RunName.set`r`nSymbol=XAUUSDm`r`nPeriod=M1`r`n"
[IO.File]::WriteAllText($ini,$config,$enc); [IO.File]::WriteAllText($preset,$settings,$enc)
$hashes=@{}
foreach($file in Get-ChildItem -LiteralPath (Join-Path $repo 'mql5\Include\BotVang\AuthorCandidates') -File){$hashes[$file.FullName]=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()}
$source=Join-Path $repo 'mql5\Scripts\BotVang\AuthorCandidateExport.mq5'; $hashes[$source]=(Get-FileHash -LiteralPath $source).Hash.ToLowerInvariant()
[ordered]@{run=$RunName;configuration=$config;settings=$settings;binary_sha256=(Get-FileHash -LiteralPath ($build+'.ex5')).Hash.ToLowerInvariant();sources=$hashes;authority='DATA_ONLY_NO_ORDERS';utc=[DateTime]::UtcNow.ToString('o')} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $record 'launch.json') -Encoding utf8
$p=Start-Process -FilePath $exe -ArgumentList '/portable',('/config:"'+$ini+'"') -WorkingDirectory $terminal -WindowStyle Hidden -PassThru
[pscustomobject]@{Pid=$p.Id;Cases=$r.runs;Evidence=$record;Authority='DATA_ONLY_NO_ORDERS'} | ConvertTo-Json
