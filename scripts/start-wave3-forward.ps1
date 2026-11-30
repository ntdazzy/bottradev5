# Attach only the sealed observer through MT5's documented startup configuration.
param([switch]$Restart, [switch]$PrepareOnly)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'mt5-main.ps1')
$wave3Repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
& python -B -X utf8 (Join-Path $PSScriptRoot 'freeze-wave3-forward.py') verify
if ($LASTEXITCODE -ne 0) { throw 'Bản khóa hoặc EX5 không khớp. Không mở EA.' }
$wave3Config = Get-Content -Raw -LiteralPath (Join-Path $wave3Repo 'lab\wave3_forward_v2.json') | ConvertFrom-Json
$wave3Build = Get-Content -Raw -LiteralPath (Join-Path $wave3Repo 'docs\research\51-wave3-forward-build-v2.json') | ConvertFrom-Json
$wave3Folder = Join-Path (Join-Path $env:APPDATA 'MetaQuotes\Terminal\Common\Files') $wave3Config.folder
$wave3Heartbeat = Join-Path $wave3Folder 'heartbeat.csv'
if (-not $Restart -and (Test-Path -LiteralPath $wave3Heartbeat) -and (Get-MainTerminal)) {
    $wave3Last = Import-Csv -LiteralPath $wave3Heartbeat -Delimiter ';' | Select-Object -Last 1
    $wave3Now = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
    if ($wave3Last.alive -eq '1' -and $wave3Last.terminal_trade_allowed -eq '0' -and $wave3Last.build_id -eq $wave3Build.build_id -and ($wave3Now - [long]$wave3Last.utc_epoch) -lt 660000) {
        Write-Host 'Observer đúng bản đang chạy; không gắn thêm bản thứ hai.'
        exit 0
    }
}
$wave3PresetDir = Join-Path $Mt5Data 'MQL5\Presets'
New-Item -ItemType Directory -Force -Path $wave3PresetDir | Out-Null
$wave3Preset = "InpFolder=$($wave3Config.folder.Replace('/','\'))`r`nInpSeed=$($wave3Config.seed.Replace('/','\'))`r`n"
[System.IO.File]::WriteAllText((Join-Path $wave3PresetDir 'wave3_forward_v2.set'), $wave3Preset, $Mt5Utf16)
$wave3Ini = Join-Path $wave3Repo 'local\wave3-forward-51\forward.ini'
$wave3IniText = @"
[Experts]
Enabled=0
AllowLiveTrading=0
AllowDllImport=0
[StartUp]
Expert=BotVang\Wave3Observer
ExpertParameters=wave3_forward_v2.set
Symbol=XAUUSDm
Period=M5
"@
[System.IO.File]::WriteAllText($wave3Ini, $wave3IniText, $Mt5Utf16)
if ($PrepareOnly) { Write-Host "Đã chuẩn bị: $wave3Ini"; exit 0 }
[void](Stop-MainTerminal)
$wave3Launched = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
Start-Process -FilePath $Mt5Terminal -ArgumentList "/config:`"$wave3Ini`"" -WindowStyle Hidden | Out-Null
$wave3Ready = $false
for ($wave3Attempt = 0; $wave3Attempt -lt 45; $wave3Attempt++) {
    Start-Sleep -Seconds 1
    if (-not (Test-Path -LiteralPath $wave3Heartbeat)) { continue }
    try {
        $wave3Last = Import-Csv -LiteralPath $wave3Heartbeat -Delimiter ';' | Select-Object -Last 1
        if ($wave3Last.END -eq 'END' -and $wave3Last.alive -eq '1' -and $wave3Last.terminal_trade_allowed -eq '0' -and $wave3Last.build_id -eq $wave3Build.build_id -and [long]$wave3Last.utc_epoch -ge $wave3Launched - 1000) {
            $wave3Ready = $true; break
        }
    } catch { continue } # the append may be in progress; bounded retry
}
if (-not $wave3Ready) { throw "Chưa xác nhận được observer hoạt động. Kiểm $wave3Folder và nhật ký MT5; không bật giao dịch." }
Write-Host "Đã gắn observer trên XAUUSDm/M5; AutoTrading=OFF; nhật ký: $wave3Folder"
& python -B -X utf8 (Join-Path $PSScriptRoot 'check-wave3-forward-health.py')
exit $LASTEXITCODE
