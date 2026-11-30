# Native MT5 restart cases against a labelled TEST cohort; never uses forward/.
param([string]$Root = 'Wave3\forward_tests\restart51_v2')
$ErrorActionPreference = 'Stop'
if (-not $Root.StartsWith('Wave3\forward_tests\')) { throw 'Chỉ cho phép thư mục forward_tests.' }
$wave3TestFolder = Join-Path (Join-Path $env:APPDATA 'MetaQuotes\Terminal\Common\Files') $Root
if (Test-Path -LiteralPath $wave3TestFolder) { throw 'Thư mục kiểm đã có; dùng tên mới để giữ bằng chứng.' }
$wave3Cases = @(
    @{Mode='BASE';Stage=5;Period='M5'},
    @{Mode='RESTART';Stage=0;Period='M5'},
    @{Mode='RESTART';Stage=1;Period='M1'},
    @{Mode='RESTART';Stage=2;Period='M5'},
    @{Mode='RESTART';Stage=3;Period='M1'},
    @{Mode='RESTART';Stage=4;Period='M5'},
    @{Mode='RESTART';Stage=5;Period='M5'}
)
foreach ($wave3Case in $wave3Cases) {
    & (Join-Path $PSScriptRoot 'run-script.ps1') -Script 'BotVang\Wave3ForwardVerify' -Period $wave3Case.Period -Params "InpRoot=$Root;InpMode=$($wave3Case.Mode);InpStage=$($wave3Case.Stage)" -TimeoutMin 5
    $wave3ResultPath = Join-Path $wave3TestFolder "$($wave3Case.Mode)_$($wave3Case.Stage).json"
    if (-not (Test-Path -LiteralPath $wave3ResultPath)) { throw "Thiếu kết quả: $wave3ResultPath" }
    $wave3Result = Get-Content -Raw -LiteralPath $wave3ResultPath | ConvertFrom-Json
    if (-not $wave3Result.passed) { throw "FAIL: $wave3ResultPath" }
    Write-Host "PASS $($wave3Case.Mode) $($wave3Case.Stage): quotes=$($wave3Result.processed) stop=$($wave3Result.stop) deadline=$($wave3Result.deadline_ms)"
}
Write-Host "PASS: khôi phục không có lệnh, sau giá vào, +1R, +2R và nâng dừng. Bằng chứng: $wave3TestFolder"
