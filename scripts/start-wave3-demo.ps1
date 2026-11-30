# Enable the authorized frozen XAU demo only after verified live recovery evidence.
param([switch]$PrepareOnly,[switch]$Restart)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'mt5-main.ps1')
$wave3Repo=Split-Path $PSScriptRoot -Parent
$wave3Bundle=Get-Content -Raw -LiteralPath (Join-Path $wave3Repo 'lab\wave3_demo_auto_v4_h50.json') | ConvertFrom-Json
$wave3Config=$wave3Bundle.config
if ($wave3Config.version -ne 'WAVE3-SETUP1-DEMO-4-H50' -or $wave3Config.management -ne 'H50' -or $wave3Config.partial_fraction -ne 0.5 -or $wave3Config.runner_fraction -ne 0.5 -or $wave3Config.min_total_lot -ne 0.02 -or $wave3Config.symbol -ne 'XAUUSDm' -or $wave3Config.mode -ne 'DEMO_AUTO' -or $wave3Config.risk_percent -ne 0.25 -or $wave3Config.max_baskets -ne 1 -or $wave3Config.max_per_day -ne 5) { throw 'Cấu hình không đúng bản demo 4 H50.' }
foreach ($wave3File in $wave3Bundle.source_files.PSObject.Properties) {
    if ((Get-FileHash -LiteralPath (Join-Path $wave3Repo $wave3File.Name) -Algorithm SHA256).Hash.ToLower() -ne $wave3File.Value) { throw "Mã đã đổi: $($wave3File.Name)" }
}
$wave3Binary=Join-Path $Mt5Data 'MQL5\Experts\BotVang\Wave3DemoExecutor.ex5'
if ((Get-FileHash -LiteralPath $wave3Binary -Algorithm SHA256).Hash.ToLower() -ne $wave3Bundle.binary_sha256) { throw 'Bản biên dịch đã đổi.' }
$wave3Common=Join-Path $env:APPDATA 'MetaQuotes\Terminal\Common\Files'
$wave3ReceiptPath=Join-Path $wave3Common $wave3Config.qualification
$wave3Receipt=Get-Content -Raw -LiteralPath $wave3ReceiptPath | ConvertFrom-Json
if (-not $wave3Receipt.passed -or $wave3Receipt.dataset_kind -ne 'LIVE_DEMO_TEST' -or $wave3Receipt.account_key -ne $wave3Config.account_key -or $wave3Receipt.source_hash -ne $wave3Config.source_hash) { throw 'Thiếu bằng chứng khôi phục phù hợp.' }
foreach ($wave3Case in @('restart_A','restart_B','restart_C','restart_D','reconnect','missing_local','missing_broker','volume_mismatch','sl_mismatch','real_guard')) {
    if ($wave3Receipt.$wave3Case -ne $true) { throw "Ca chưa đạt: $wave3Case" }
}
foreach ($wave3Proof in $wave3Receipt.evidence_sha256.PSObject.Properties) {
    if ((Get-FileHash -LiteralPath (Join-Path $wave3Receipt.evidence_directory $wave3Proof.Name) -Algorithm SHA256).Hash.ToLower() -ne $wave3Proof.Value) { throw 'Bằng chứng đã đổi.' }
}
$wave3PresetName='wave3_demo_auto_v4_h50.set'
$wave3Preset=@"
ExecutionMode=1
RiskPercent=0.25
MaxConcurrentBasket=1
MaxNewBasketPerDay=5
InpFolder=$($wave3Config.folder.Replace('/','\'))
InpSeed=$($wave3Config.seed.Replace('/','\'))
InpSourceHash=$($wave3Config.source_hash)
InpConfigHash=$($wave3Bundle.config_hash)
InpQualification=$($wave3Config.qualification.Replace('/','\'))
"@
[IO.File]::WriteAllText((Join-Path $Mt5Data "MQL5\Presets\$wave3PresetName"),$wave3Preset,$Mt5Utf16)
$wave3Ini=Join-Path $wave3Repo 'local\wave3-h50-57\demo-auto.ini'
$wave3IniText=@"
[Common]
ProxyEnable=0
[Charts]
ProfileLast=Wave3Demo53Controlled
[Experts]
Enabled=1
AllowLiveTrading=1
AllowDllImport=0
Profile=1
Account=1
[StartUp]
Expert=BotVang\Wave3DemoExecutor
ExpertParameters=$wave3PresetName
Symbol=XAUUSDm
Period=M5
"@
[IO.File]::WriteAllText($wave3Ini,$wave3IniText,$Mt5Utf16)
if ($PrepareOnly) { Write-Host 'Đã chuẩn bị; chưa bật.';exit 0 }
$wave3Folder=Join-Path $wave3Common $wave3Config.folder
if (-not $Restart -and (Get-MainTerminal) -and (Test-Path -LiteralPath (Join-Path $wave3Folder 'demo_health.json'))) {
    $wave3Metadata=Get-Content -LiteralPath (Join-Path $wave3Folder 'demo_metadata.json') -Raw | ConvertFrom-Json
    if($wave3Metadata.version -ne $wave3Config.version -or $wave3Metadata.source_hash -ne $wave3Config.source_hash -or $wave3Metadata.config_hash -ne $wave3Bundle.config_hash){throw 'Bản đang chạy khác nguồn hoặc cấu hình đã kiểm.'}
    & python -B -X utf8 (Join-Path $PSScriptRoot 'check-wave3-demo-health.py') --root $wave3Folder
    if ($LASTEXITCODE -eq 0) { Write-Host 'Demo đúng bản đang chạy; không gắn thêm hoặc khởi động lại.';exit 0 }
}
# Read the actual account and all positions again, with trading OFF, before enabling.
$wave3ProbeRoot='Wave3\demo_live_tests\enable57_'+[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
& (Join-Path $PSScriptRoot 'run-wave3-demo-recovery.ps1') -Action PREFLIGHT -Symbol XAUUSDm -Root $wave3ProbeRoot -CandidateManifest 'local\wave3-h50-57\candidate-build.json' -TestToolsManifest 'local\wave3-h50-57\test-tools-build.json'
$wave3Probe=Get-Content -Raw -LiteralPath (Join-Path $wave3Common "$wave3ProbeRoot\preflight.json") | ConvertFrom-Json
if ($wave3Probe.connected -ne 1 -or $wave3Probe.snapshot_ok -ne 1 -or $wave3Probe.account_demo -ne 1 -or $wave3Probe.account_key -ne $wave3Config.account_key -or $wave3Probe.xau_orders -ne 0 -or $wave3Probe.other_experts -ne 0) { throw 'Tài khoản hoặc lệnh chờ chưa đủ điều kiện bật.' }
$wave3HasDataset=Test-Path -LiteralPath (Join-Path $wave3Folder 'demo_metadata.json')
if (-not $wave3HasDataset -and $wave3Probe.all_positions -ne 0) { throw 'Lần bật đầu tiên cần tài khoản không có vị thế.' }
if ($wave3HasDataset) {
    $wave3Saved=Get-Content -Raw -LiteralPath (Join-Path $wave3Folder 'broker\execution_state.json') | ConvertFrom-Json
    if ($wave3Saved.account_key -ne $wave3Config.account_key) { throw 'Trạng thái không thuộc tài khoản này.' }
    if ($wave3Probe.xau_positions -gt 0 -and ($wave3Probe.xau_positions -ne 1 -or $wave3Probe.owned_positions -ne 1 -or $wave3Saved.active -ne 1 -or $wave3Probe.position_id -ne $wave3Saved.position_id)) {
        throw 'Vị thế XAU không khớp trạng thái của bot; không tự nhận vị thế.'
    }
    # If the saved position has closed while offline, the EA must reconcile its exit deals.
    # Never require a flat account to recover a known, already-open owned position.
}
$wave3Activated=$false
try {
    [void](Stop-MainTerminal)
    $wave3Launched=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
    Start-Process -FilePath $Mt5Terminal -ArgumentList "/config:`"$wave3Ini`"" -WindowStyle Hidden | Out-Null
    $wave3Folder=Join-Path $wave3Common $wave3Config.folder
    for ($i=0;$i -lt 45;$i++) {
        Start-Sleep -Seconds 1
        $wave3HealthPath=Join-Path $wave3Folder 'demo_health.json'
        if (-not (Test-Path -LiteralPath $wave3HealthPath)) { continue }
        $wave3Health=Get-Content -Raw -LiteralPath $wave3HealthPath | ConvertFrom-Json
        if ($wave3Health.utc_ms -ge $wave3Launched-1000 -and $wave3Health.demo_auto_enabled -eq 1 -and $wave3Health.synchronized -eq 1 -and $wave3Health.blocked -eq 0) {
            & python -B -X utf8 (Join-Path $PSScriptRoot 'check-wave3-demo-health.py') --root $wave3Folder --json-out local/wave3-h50-57/enabled-health.json
            if ($LASTEXITCODE -eq 0) { $wave3Activated=$true;break }
        }
    }
    if (-not $wave3Activated) { throw 'Chưa xác nhận bản 50/50 khỏe; dừng bản vừa mở để kiểm.' }
    Write-Host 'DEMO_AUTO đã bật đúng tài khoản demo, XAUUSDm/M5, rủi ro 0,25%.'
} finally {
    if (-not $wave3Activated) { [void](Stop-MainTerminal); Write-Host 'Đã dừng bản chưa xác nhận; dữ liệu và bản quay lui được giữ.' }
}
