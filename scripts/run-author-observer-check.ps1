param([Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_]+$')][string]$RunName,
      [ValidateSet('Source','Unit')][string]$Mode='Source')
$ErrorActionPreference='Stop'
$repo=Split-Path $PSScriptRoot -Parent
$terminal=Join-Path $repo 'local\wave3-demo-55\terminal'
$binary=Join-Path $terminal 'terminal64.exe'
if((Resolve-Path -LiteralPath $terminal).Path -ne $terminal -or (Get-Item -LiteralPath $terminal -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'UNEXPECTED_ISOLATED_TERMINAL'}
if(Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq $binary}){throw 'ISOLATED_TERMINAL_BUSY'}
$folder=Join-Path $repo "local\author-observer-20261010\checks\$RunName"
if($Mode -eq 'Source'){
 $prepared=Get-Content -LiteralPath (Join-Path $folder 'prepared.json') -Raw | ConvertFrom-Json
 if((Get-FileHash -LiteralPath $prepared.manifest -Algorithm SHA256).Hash.ToLowerInvariant() -ne $prepared.manifest_sha256){throw 'MANIFEST_CHANGED'}
 foreach($case in $prepared.cases){if(Test-Path -LiteralPath $case.output){throw 'OUTPUT_EXISTS'};if($case.prefix_output -and (Test-Path -LiteralPath $case.prefix_output)){throw 'PREFIX_EXISTS'}}
 $scriptName='AuthorObserverExport'
 $settings="InpManifest=$($prepared.manifest_relative)`r`nInpCloseTerminal=true`r`n"
 $cases=$prepared.rows
}else{
 if(Test-Path -LiteralPath $folder){throw 'UNIT_EVIDENCE_EXISTS'}
 New-Item -ItemType Directory -Path $folder | Out-Null
 $scriptName='AuthorObserverSelfTest'
 $settings="InpSession=$RunName`r`nInpCloseTerminal=true`r`n"
 $cases=23
}
$build=Join-Path $repo ('local\author-observer-20261010\compile-terminal\MQL5\Scripts\BotVang\'+$scriptName)
if(-not (Test-Path -LiteralPath ($build+'.ex5')) -or [IO.File]::ReadAllText(($build+'.log'),[Text.Encoding]::Unicode) -notmatch 'Result: 0 errors, 0 warnings,'){throw 'CLEAN_NATIVE_BUILD_REQUIRED'}
$target=Join-Path $terminal ('MQL5\Scripts\BotVang\'+$scriptName+'.ex5')
Copy-Item -LiteralPath ($build+'.ex5') -Destination $target
$config="[Experts]`r`nEnabled=0`r`nAllowLiveTrading=0`r`nAllowDllImport=0`r`n[StartUp]`r`nScript=BotVang\$scriptName`r`nScriptParameters=$RunName.set`r`nSymbol=XAUUSDm`r`nPeriod=M1`r`n"
$ini=Join-Path $terminal ($RunName+'.ini')
$preset=Join-Path $terminal ('MQL5\Presets\'+$RunName+'.set')
if((Test-Path -LiteralPath $ini) -or (Test-Path -LiteralPath $preset)){throw 'LAUNCH_RECORD_EXISTS'}
$encoding=[Text.UnicodeEncoding]::new($false,$true)
[IO.File]::WriteAllText($preset,$settings,$encoding)
[IO.File]::WriteAllText($ini,$config,$encoding)
$record=Join-Path $repo "local\author-observer-20261010\checks\$RunName\launch.json"
if(Test-Path -LiteralPath $record){throw 'LAUNCH_RECORD_EXISTS'}
$sources=@{}
$paths=@(Get-ChildItem -LiteralPath (Join-Path $repo 'mql5\Include\BotVang\AuthorObserver') -File)
$paths+=Get-Item -LiteralPath (Join-Path $repo ('mql5\Scripts\BotVang\'+$scriptName+'.mq5'))
foreach($file in $paths){$sources[$file.FullName]=(Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()}
[ordered]@{run=$RunName;mode=$Mode;sources=$sources;binary_sha256=(Get-FileHash -LiteralPath $target).Hash.ToLowerInvariant();configuration=$config;settings=$settings;no_orders=$true;utc=[DateTime]::UtcNow.ToString('o')} | ConvertTo-Json -Depth 7 | Set-Content -LiteralPath $record -Encoding utf8
$process=Start-Process -FilePath $binary -ArgumentList '/portable',('/config:"'+$ini+'"') -WorkingDirectory $terminal -WindowStyle Hidden -PassThru
[pscustomobject]@{TestPid=$process.Id;Receipt=$record;Cases=$cases;Authority='PURE_DATA_NO_ORDERS'} | ConvertTo-Json
