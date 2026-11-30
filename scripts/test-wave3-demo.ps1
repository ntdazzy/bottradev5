# Uses the project's MT5 tools and always restores the sealed observer afterwards.
param(
    [ValidateSet('Unit','Tester')][string]$Mode='Unit',
    [string]$Folder='Wave3\demo_tests\unit52_v1',
    [string]$SetFile='',
    [ValidateSet('Wave3DemoExecutor','Wave3DemoRecoveryTest')][string]$Expert='Wave3DemoExecutor',
    [string]$From='2026.01.04',
    [string]$To='2026.01.06',
    [int]$Deposit=1000000,
    [int]$DelayMs=0,
    [ValidateSet('','H70_VOLUME_UNAVAILABLE')][string]$ExpectedSkipReason=''
)
$ErrorActionPreference='Stop'
& python -B -X utf8 (Join-Path $PSScriptRoot 'freeze-wave3-forward.py') verify
if ($LASTEXITCODE -ne 0) { throw 'Bản quan sát đã đổi; không tiếp tục bài kiểm.' }
$wave3Failure=$null
try {
    if ($Mode -eq 'Unit') {
        if (-not $Folder.StartsWith('Wave3\demo_tests\')) { throw 'Chỉ dùng thư mục demo_tests.' }
        & (Join-Path $PSScriptRoot 'run-script.ps1') -Script 'BotVang\Wave3DemoSelfTest' -Params "InpFolder=$Folder" -TimeoutMin 10
        $wave3Result = Join-Path (Join-Path $env:APPDATA 'MetaQuotes\Terminal\Common\Files') "$Folder\selftest.json"
        $wave3Data = Get-Content -Raw -LiteralPath $wave3Result | ConvertFrom-Json
        if ($wave3Data.failed -ne 0) { throw "Kiểm MQL5 không đạt: $wave3Result" }
    } else {
        if (-not $SetFile) { throw 'Cần chỉ rõ file tham số máy thử.' }
        $wave3SetText=Get-Content -Raw -LiteralPath $SetFile
        $wave3Match=[regex]::Match($wave3SetText,'(?m)^InpFolder=(.+)$')
        if (-not $wave3Match.Success) { throw 'Thiếu InpFolder.' }
        $wave3RunFolder=$wave3Match.Groups[1].Value.Trim()
        if (-not $wave3RunFolder.StartsWith('Wave3\demo_tests\') -or $wave3RunFolder.Contains('..')) { throw 'Chỉ dùng thư mục demo_tests.' }
        $wave3Root=Join-Path (Join-Path $env:APPDATA 'MetaQuotes\Terminal\Common\Files') $wave3RunFolder
        if (Test-Path -LiteralPath $wave3Root) { throw "Thư mục kiểm đã có; dùng tên mới: $wave3RunFolder" }
        & (Join-Path $PSScriptRoot 'run-tester.ps1') -Expert "BotVang\$Expert.ex5" -SetFile $SetFile -From $From -To $To -Period M5 -Model 4 -Deposit $Deposit -DelayMs $DelayMs -TimeoutMin 20
        if ($LASTEXITCODE -ne 0) { throw 'Máy thử chưa kết thúc bình thường.' }
        $wave3Out=Join-Path (Split-Path $PSScriptRoot -Parent) ("local\wave3-demo-52\"+(Split-Path $wave3RunFolder -Leaf))
        & python -B -X utf8 (Join-Path $PSScriptRoot 'compare-wave3-demo.py') --root $wave3Root --out $wave3Out
        if ($LASTEXITCODE -ne 0) { throw 'Không đọc được kết quả kiểm.' }
        $wave3Data=Get-Content -Raw -LiteralPath (Join-Path $wave3Out 'summary.json') | ConvertFrom-Json
        if ($wave3Data.actual_active -or $wave3Data.reconciliation_blocked -or $wave3Data.errors.Count -gt 0) { throw 'Máy thử kết thúc nhưng trạng thái giao dịch chưa đạt.' }
        if ($wave3SetText -match '(?m)^ExecutionMode=0\s*$') {
            if ($wave3Data.request_count -ne 0 -or $wave3Data.actual_entries -ne 0) { throw 'Chế độ quan sát đã phát sinh lệnh.' }
        } elseif ($ExpectedSkipReason) {
            $wave3Skips=Import-Csv -LiteralPath (Join-Path $wave3Root 'broker\execution.csv') -Delimiter ';' | Where-Object { $_.event -eq 'SIGNAL_REJECTED' -and $_.detail -eq $ExpectedSkipReason }
            if ($wave3Data.request_count -ne 0 -or $wave3Data.actual_entries -ne 0 -or @($wave3Skips).Count -lt 1) { throw 'Không chứng minh được việc bỏ lệnh theo lý do yêu cầu.' }
        } elseif ($wave3Data.actual_entries -eq 0 -or $wave3Data.actual_entries -ne $wave3Data.actual_completed) {
            throw 'Chưa kiểm được đầy đủ chuỗi mở và đóng lệnh.'
        }
        if ($Expert -eq 'Wave3DemoRecoveryTest') {
            $wave3Recovery=Get-Content -Raw -LiteralPath (Join-Path $wave3Root 'recovery_test.json') | ConvertFrom-Json
            if ($wave3Recovery.failed -ne 0 -or $wave3Recovery.stages -ne 4) { throw 'Khôi phục từ file chưa đạt.' }
        }
    }
} catch { $wave3Failure=$_ }
finally {
    # This launcher verifies the immutable observer and keeps AutoTrading OFF.
    & (Join-Path $PSScriptRoot 'start-wave3-forward.ps1')
    if ($LASTEXITCODE -eq 2) { throw 'Chưa khôi phục được trạng thái khỏe của observer.' }
}
if ($wave3Failure) { throw $wave3Failure }
