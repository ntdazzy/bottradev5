# Chép mql5/ của dự án vào thư mục dữ liệu MT5 (lưu UTF-16 để MetaEditor đọc đúng tiếng Việt),
# biên dịch từng file .mq5 bằng MetaEditor và in lỗi. Thoát mã 1 nếu có lỗi.
# Ví dụ: powershell -ExecutionPolicy Bypass -File scripts\build.ps1 -Target Experts\BotVang\BotScpMtf.mq5
param(
    [string[]]$Target = @('Experts\BotVang\BotScpMtf.mq5'),
    [string]$DataDir = $(if ($env:BOTVANG_MT5_DATA) { $env:BOTVANG_MT5_DATA } else { Join-Path $env:APPDATA 'MetaQuotes\Terminal\D0E8209F77C8CF37AD8BF550E51FF075' }),
    [string]$MetaEditor = $(if ($env:BOTVANG_MT5_INSTALL) { Join-Path $env:BOTVANG_MT5_INSTALL 'MetaEditor64.exe' } else { 'C:\Program Files\MetaTrader 5\MetaEditor64.exe' })
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8   # in tiếng Việt đúng khi đầu ra được chuyển tiếp

$src = (Resolve-Path (Join-Path $PSScriptRoot '..\mql5')).Path
$mql = Join-Path $DataDir 'MQL5'
if (-not (Test-Path $mql)) { throw "Không thấy thư mục dữ liệu MT5: $mql" }
$mql = (Resolve-Path -LiteralPath $mql).Path

# MetaEditor mở file UTF-8 không BOM theo bảng mã ANSI, làm hỏng chữ Việt; UTF-16 LE có BOM thì đọc đúng.
$utf16 = New-Object System.Text.UnicodeEncoding($false, $true)
$utf8 = New-Object System.Text.UTF8Encoding($false)
$copied = 0
Get-ChildItem $src -Recurse -File -Include *.mq5, *.mqh | ForEach-Object {
    $dst = Join-Path $mql $_.FullName.Substring($src.Length + 1)
    New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null
    [System.IO.File]::WriteAllText($dst, [System.IO.File]::ReadAllText($_.FullName, $utf8), $utf16)
    $copied++
}
Write-Host "Đã chép $copied file vào $mql"

function Get-BuildInputs([string]$Path, [hashtable]$Hashes) {
    $full = (Resolve-Path -LiteralPath $Path).Path
    if (-not $full.StartsWith($mql + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'BUILD_INCLUDE_OUTSIDE_MQL5' }
    if ($Hashes.ContainsKey($full)) { return }
    $Hashes[$full] = (Get-FileHash -LiteralPath $full).Hash.ToLowerInvariant()
    $text = [IO.File]::ReadAllText($full)
    foreach ($include in [regex]::Matches($text, '(?m)^\s*#include\s*([<"])([^>"]+)[>"]')) {
        $base = if ($include.Groups[1].Value -eq '<') { Join-Path $mql 'Include' } else { Split-Path $full }
        Get-BuildInputs (Join-Path $base $include.Groups[2].Value) $Hashes
    }
}

$failed = $false
foreach ($t in $Target) {
    $file = Join-Path $mql $t
    if (-not (Test-Path $file)) { Write-Host "LỖI: không có $file"; $failed = $true; continue }
    $log = [System.IO.Path]::ChangeExtension($file, '.log')
    $inputs = @{}
    Get-BuildInputs $file $inputs
    $originals = @{}
    foreach ($built in $inputs.Keys) {
        $original = Join-Path $src $built.Substring($mql.Length + 1)
        if (Test-Path -LiteralPath $original) {
            if ([IO.File]::ReadAllText($original) -cne [IO.File]::ReadAllText($built)) { throw 'COPIED_SOURCE_DIFFERS_FROM_REPOSITORY' }
            $originals[$original] = (Get-FileHash -LiteralPath $original).Hash.ToLowerInvariant()
        }
    }
    Remove-Item $log -ErrorAction SilentlyContinue
    # MetaEditor luôn trả mã thoát 0, nên kết quả phải đọc từ file log.
    Start-Process -FilePath $MetaEditor -ArgumentList "/compile:`"$file`"", "/log:`"$log`"", "/inc:`"$mql`"" -Wait -NoNewWindow
    if (-not (Test-Path $log)) { Write-Host "LỖI: MetaEditor không tạo log cho $t"; $failed = $true; continue }
    $lines = [System.IO.File]::ReadAllLines($log, [System.Text.Encoding]::Unicode)
    $lines | Where-Object { $_ -match ': (error|warning) ' } | ForEach-Object { Write-Host $_ }
    $result = $lines | Where-Object { $_ -match '^Result: (\d+) errors?' } | Select-Object -Last 1
    Write-Host "$t -> $result"
    if (-not $result -or [int]([regex]::Match($result, '\d+').Value) -gt 0) { $failed = $true; continue }
    foreach ($path in $inputs.Keys) {
        if ((Get-FileHash -LiteralPath $path).Hash.ToLowerInvariant() -ne $inputs[$path]) { throw 'BUILD_INPUT_CHANGED_DURING_COMPILATION' }
    }
    foreach ($path in $originals.Keys) {
        if ((Get-FileHash -LiteralPath $path).Hash.ToLowerInvariant() -ne $originals[$path]) { throw 'SOURCE_CHANGED_DURING_COMPILATION' }
    }
    $binary = [IO.Path]::ChangeExtension($file, '.ex5')
    [ordered]@{ version=1; target=$t; binary_sha256=(Get-FileHash -LiteralPath $binary).Hash.ToLowerInvariant();
        log_sha256=(Get-FileHash -LiteralPath $log).Hash.ToLowerInvariant(); sources=$originals; compiled_inputs=$inputs } |
        ConvertTo-Json -Depth 5 | Set-Content -LiteralPath ([IO.Path]::ChangeExtension($file, '.build.json')) -Encoding utf8
}
if ($failed) { exit 1 }
