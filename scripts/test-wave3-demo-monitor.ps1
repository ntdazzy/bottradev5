# Observe only on the connected account, restore the sealed observer afterwards.
param([string]$Root='Wave3\demo_live_tests\monitor53_v1')
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'mt5-main.ps1')
if (-not $Root.StartsWith('Wave3\demo_live_tests\') -or $Root.Contains('..')) { throw 'Sai thư mục kiểm.' }
$wave3Folder=Join-Path (Join-Path $env:APPDATA 'MetaQuotes\Terminal\Common\Files') $Root
if (Test-Path -LiteralPath $wave3Folder) { throw 'Lượt kiểm đã có; không ghi đè.' }
$wave3Preset=Join-Path $Mt5Data 'MQL5\Presets\wave3_demo_monitor53.set'
[IO.File]::WriteAllText($wave3Preset,"ExecutionMode=0`r`nRiskPercent=0.25`r`nMaxConcurrentBasket=1`r`nMaxNewBasketPerDay=5`r`nInpFolder=$Root`r`nInpSeed=Wave3\observer\seed_m1.bin`r`n",$Mt5Utf16)
$wave3Ini=Join-Path (Split-Path $PSScriptRoot -Parent) 'local\wave3-demo-53\monitor.ini'
$wave3Text=@"
[Experts]
Enabled=0
AllowLiveTrading=0
AllowDllImport=0
[StartUp]
Expert=BotVang\Wave3DemoExecutor
ExpertParameters=wave3_demo_monitor53.set
Symbol=XAUUSDm
Period=M5
"@
[IO.File]::WriteAllText($wave3Ini,$wave3Text,$Mt5Utf16)
try {
    [void](Stop-MainTerminal)
    Start-Process -FilePath $Mt5Terminal -ArgumentList "/config:`"$wave3Ini`"" -WindowStyle Hidden | Out-Null
    $wave3Ready=$false
    for ($i=0;$i -lt 40;$i++) {
        Start-Sleep -Seconds 1
        $wave3HealthPath=Join-Path $wave3Folder 'demo_health.json'
        if (-not (Test-Path -LiteralPath $wave3HealthPath)) { continue }
        $wave3Health=Get-Content -Raw -LiteralPath $wave3HealthPath | ConvertFrom-Json
        if ($wave3Health.alive -eq 1 -and $wave3Health.synchronized -eq 1) { $wave3Ready=$true;break }
    }
    if (-not $wave3Ready) { throw 'Không thấy nhịp trạng thái khỏe mới.' }
    & python -B -X utf8 (Join-Path $PSScriptRoot 'check-wave3-demo-health.py') --root $wave3Folder --allow-test --json-out local/wave3-demo-53/live-monitor-health.json
    if ($LASTEXITCODE -ne 0) { throw 'Kiểm trạng thái chưa đạt.' }
    & python -B -X utf8 (Join-Path $PSScriptRoot 'analyze-wave3-demo.py') --root $wave3Folder --allow-test --out local/wave3-demo-53/live-monitor-report.md
    if ($LASTEXITCODE -ne 0) { throw 'Báo cáo chưa đọc được.' }
} finally {
    & (Join-Path $PSScriptRoot 'start-wave3-forward.ps1') -Restart
}
