param(
 [ValidatePattern('^M[123]_[A-Za-z0-9_]+$')][string]$RunName='M1_contract_v1',
 [ValidateSet('M1','M2Unit','M2Baseline','M2Shadow','M2Api','M3Market')][string]$Mode='M1',
 [switch]$NoPrefix
)
$ErrorActionPreference='Stop'
$repo=Split-Path $PSScriptRoot -Parent
$terminal=Join-Path $repo 'local\wave3-demo-55\terminal'
$binary=Join-Path $terminal 'terminal64.exe'
if((Resolve-Path -LiteralPath $terminal).Path -ne $terminal -or (Get-Item -LiteralPath $terminal -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Invalid isolated test path'}
if(Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq $binary}){throw 'Isolated terminal is already running'}
& python -B -X utf8 (Join-Path $PSScriptRoot 'check-s1-integrity.py')
if($LASTEXITCODE -ne 0){throw 'S1 integrity failed'}
& python -B -X utf8 (Join-Path $PSScriptRoot 'check-no-order-path.py')
if($LASTEXITCODE -ne 0){throw 'M1 static guard failed'}
$target=switch($Mode){'M1'{'Scripts\BotVang\MultiSelfTest.mq5'} 'M2Unit'{'Scripts\BotVang\MultiS1Test.mq5'} 'M2Baseline'{'Experts\BotVang\Wave3DemoExecutor.mq5'} 'M2Shadow'{'Experts\BotVang\BotVang3Shadow.mq5'} 'M2Api'{'Scripts\BotVang\MultiApiFailureTest.mq5'} 'M3Market'{'Scripts\BotVang\MultiMarketTest.mq5'}}
$log=Join-Path $terminal ('MQL5\'+[IO.Path]::ChangeExtension($target,'.log'))
if(-not (Test-Path -LiteralPath $log) -or [IO.File]::ReadAllText($log) -notmatch 'Result: 0 errors, 0 warnings,'){throw 'Need clean compilation evidence'}
$receiptName=if($Mode -eq 'M1'){'build-receipt.json'}elseif($Mode -eq 'M2Api'){'m2api-build-receipt.json'}elseif($Mode -eq 'M3Market'){'m3market-build-receipt.json'}else{'m2-build-receipt.json'}
$receipt=Get-Content -LiteralPath (Join-Path $repo ('local\botvang3-m1\'+$receiptName)) -Raw | ConvertFrom-Json
foreach($p in $receipt.sources.PSObject.Properties){
 if((Get-FileHash -LiteralPath (Join-Path $repo ('local\botvang3-m1\workspace\'+$p.Name))).Hash.ToLower() -ne $p.Value){throw 'M1 source changed after build'}
}
$expectedHash=if($Mode -eq 'M1'){$receipt.binary_sha256}else{$receipt.binaries.$target.binary_sha256}
if(-not $expectedHash -or (Get-FileHash -LiteralPath (Join-Path $terminal ('MQL5\'+[IO.Path]::ChangeExtension($target,'.ex5')))).Hash.ToLower() -ne $expectedHash){throw 'Binary changed after build'}
$folder='Wave3\shadow_tests\'+$RunName
$root=Join-Path (Join-Path $env:APPDATA 'MetaQuotes\Terminal\Common\Files') $folder
if(Test-Path -LiteralPath $root){throw 'Evidence exists; choose a fresh run name'}
$encoding=[Text.UnicodeEncoding]::new($false,$true)
$settings="InpFolder=$folder`r`n"
$config="[Experts]`r`nEnabled=0`r`nAllowLiveTrading=0`r`nAllowDllImport=0`r`n"
if($Mode -in @('M1','M2Unit','M2Api','M3Market')){
 $name=[IO.Path]::GetFileNameWithoutExtension($target)
 $preset=Join-Path $terminal ('MQL5\Presets\'+$RunName+'.set')
 $settings+="InpCloseTerminal=true`r`nInpPrefix=$((-not $NoPrefix).ToString().ToLower())`r`n"
 $config+="[StartUp]`r`nScript=BotVang\$name`r`nScriptParameters=$RunName.set`r`nSymbol=XAUUSDm`r`nPeriod=M5`r`n"
}else{
 $name=[IO.Path]::GetFileNameWithoutExtension($target)
 $preset=Join-Path $terminal ('MQL5\Profiles\Tester\'+$RunName+'.set')
 $settings+="InpSeed=Wave3\observer\seed_m1_pre20260104.bin`r`nExecutionMode=0`r`nRiskPercent=0.25`r`nMaxConcurrentBasket=1`r`nMaxNewBasketPerDay=5`r`n"
 $config+="[Tester]`r`nExpert=BotVang\$name.ex5`r`nExpertParameters=$RunName.set`r`nSymbol=XAUUSDm`r`nPeriod=M5`r`nModel=4`r`nFromDate=2026.01.04`r`nToDate=2026.01.24`r`nDeposit=1000000`r`nCurrency=USD`r`nLeverage=1:200`r`nExecutionMode=0`r`nOptimization=0`r`nVisual=0`r`nUseLocal=1`r`nUseRemote=0`r`nUseCloud=0`r`nShutdownTerminal=1`r`n"
}
[IO.File]::WriteAllText($preset,$settings,$encoding)
$ini=Join-Path $terminal ($RunName+'.ini')
[IO.File]::WriteAllText($ini,$config,$encoding)
$records=Join-Path $repo 'local\botvang3-m1\runs'
New-Item -ItemType Directory -Path $records -Force | Out-Null
$record=Join-Path $records ($RunName+'.json')
if(Test-Path -LiteralPath $record){throw 'Launch evidence already exists'}
[ordered]@{run=$RunName;mode=$Mode;auto_trading=$false;created_utc=[DateTime]::UtcNow.ToString('o');target=$target;receipt=$receipt;settings=$settings;configuration=$config} | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $record -Encoding utf8
$process=Start-Process -FilePath $binary -ArgumentList '/portable',('/config:"'+$ini+'"') -WorkingDirectory $terminal -WindowStyle Hidden -PassThru
[pscustomobject]@{TestPid=$process.Id;Mode=$Mode;Output=$root;S1Untouched=$true;AutoTrading=$false} | ConvertTo-Json
