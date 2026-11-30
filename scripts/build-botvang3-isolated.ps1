param([string]$DataDir='C:\Users\NTD\Desktop\BotTradeEA\local\wave3-demo-55\terminal',[ValidateSet('M1','M2','M2Api','M3Market')][string]$Milestone='M1',[switch]$ValidateOnly)
$ErrorActionPreference='Stop'
$repo=Split-Path $PSScriptRoot -Parent
$expected=Join-Path $repo 'local\wave3-demo-55\terminal'
$resolved=[IO.Path]::GetFullPath($DataDir).TrimEnd('\')
if($resolved -ne $expected -or (Resolve-Path -LiteralPath $DataDir).Path -ne $expected){throw 'M1 build refuses main or unapproved MT5 directory'}
$cursor=Get-Item -LiteralPath $DataDir -Force
while($cursor -and $cursor.FullName.Length -ge $repo.Length){if($cursor.Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'M1 build refuses redirected directories'};$cursor=$cursor.Parent}
if($ValidateOnly){Write-Output 'ISOLATED_TARGET_VERIFIED';exit 0}
if($Milestone -eq 'M2Api'){
 & python -B -X utf8 (Join-Path $PSScriptRoot 'prepare-botvang3-api-probes.py') --check
 if($LASTEXITCODE -ne 0){throw 'Test probes no longer match the sealed source'}
}
& python -B -X utf8 (Join-Path $PSScriptRoot 'check-s1-integrity.py') --out (Join-Path $repo 'local\botvang3-m1\integrity-before-build.json')
if($LASTEXITCODE -ne 0){throw 'S1 integrity failed before build'}
& python -B -X utf8 (Join-Path $PSScriptRoot 'check-no-order-path.py') --out (Join-Path $repo 'local\botvang3-m1\no-order-path.json')
if($LASTEXITCODE -ne 0){throw 'New code has an unapproved dependency or execution path'}
# The existing compiler tool reads ONLY the isolated workspace's mql5 tree.
$targets=switch($Milestone){'M1'{@('Scripts\BotVang\MultiSelfTest.mq5')} 'M2'{@('Experts\BotVang\BotVang3Shadow.mq5','Scripts\BotVang\MultiS1Test.mq5','Experts\BotVang\Wave3DemoExecutor.mq5')} 'M2Api'{@('Scripts\BotVang\MultiApiFailureTest.mq5')} 'M3Market'{@('Scripts\BotVang\MultiMarketTest.mq5')}}
& (Join-Path $repo 'local\botvang3-m1\workspace\scripts\build.ps1') -DataDir $resolved -Target $targets
if($LASTEXITCODE -ne 0){throw 'M1 compilation failed'}
$work=Join-Path $repo 'local\botvang3-m1\workspace'
$hashes=[ordered]@{}
Get-ChildItem -LiteralPath (Join-Path $work 'mql5') -Recurse -File | Where-Object {$_.Extension -in @('.mqh','.mq5')} | Sort-Object FullName | ForEach-Object {
 $name=$_.FullName.Substring($work.Length+1).Replace('\','/');$hashes[$name]=(Get-FileHash -LiteralPath $_.FullName).Hash.ToLower()
}
$binaries=[ordered]@{}
foreach($target in $targets){
 $log=Join-Path $resolved ('MQL5\'+[IO.Path]::ChangeExtension($target,'.log'))
 if([IO.File]::ReadAllText($log) -notmatch 'Result: 0 errors, 0 warnings,'){throw 'Need a warning-free compile log'}
 $binaries[$target]=[ordered]@{binary_sha256=(Get-FileHash -LiteralPath (Join-Path $resolved ('MQL5\'+[IO.Path]::ChangeExtension($target,'.ex5')))).Hash.ToLower();compile_log_sha256=(Get-FileHash -LiteralPath $log).Hash.ToLower()}
}
$receipt=[ordered]@{version=('BOTVANG-MULTI-'+$Milestone+'-1');sources=$hashes;binaries=$binaries}
if($Milestone -eq 'M1'){$receipt.binary_sha256=$binaries[$targets[0]].binary_sha256;$receipt.compile_log_sha256=$binaries[$targets[0]].compile_log_sha256}
$receiptName=switch($Milestone){'M1'{'build-receipt.json'} 'M2'{'m2-build-receipt.json'} 'M2Api'{'m2api-build-receipt.json'} 'M3Market'{'m3market-build-receipt.json'}}
$receipt | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $repo ('local\botvang3-m1\'+$receiptName)) -Encoding utf8
& python -B -X utf8 (Join-Path $PSScriptRoot 'check-s1-integrity.py') --out (Join-Path $repo 'local\botvang3-m1\integrity-after-build.json')
if($LASTEXITCODE -ne 0){throw 'S1 integrity failed after build'}
