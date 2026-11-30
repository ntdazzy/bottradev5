# Controlled live-demo script only; the strategy EA is never enabled by this tool.
param(
    [ValidateSet('PREFLIGHT','PLAN','OPEN','HIT1','PARTIAL','TRAIL','SNAPSHOT','OFFLINE','RECONNECT','MISMATCH_LOCAL','MISMATCH_VOLUME','MISMATCH_SL','MISMATCH_CLOSED','CLOSE')][string]$Action='PREFLIGHT',
    [ValidateSet('XAUUSDm','BTCUSDm')][string]$Symbol='BTCUSDm',
    [string]$Root='Wave3\demo_live_tests\btc53_v1',
    [string]$Label='preflight',
    [switch]$ControlledOrders
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'mt5-main.ps1')
if (-not $Root.StartsWith('Wave3\demo_live_tests\') -or $Root.Contains('..') -or $Label -notmatch '^[A-Za-z0-9_-]+$') { throw 'Sai đường dẫn bằng chứng.' }
$wave3Common=Join-Path $env:APPDATA 'MetaQuotes\Terminal\Common\Files'
$wave3Folder=Join-Path $wave3Common $Root
$wave3ProbePath=Join-Path $wave3Folder 'preflight.json'
$wave3Mutation=$Action -in @('OPEN','HIT1','PARTIAL','TRAIL','CLOSE')
if ($wave3Mutation -and -not $ControlledOrders) { throw 'Phải chỉ rõ ControlledOrders cho bài kiểm có thay đổi vị thế demo.' }
$wave3IniText=[IO.File]::ReadAllText((Join-Path $Mt5Data 'config\common.ini'))
$wave3ProfileMatch=[regex]::Match($wave3IniText,'(?m)^ProfileLast=(.+)$')
if (-not $wave3ProfileMatch.Success) { throw 'Không đọc được hồ sơ MT5 để khôi phục.' }
$wave3OriginalProfile=$wave3ProfileMatch.Groups[1].Value.Trim()
if ($Action -eq 'OFFLINE' -and $wave3IniText -notmatch '(?m)^ProxyEnable=0\s*$') { throw 'Không đổi proxy đã có; cần xác nhận kết nối trực tiếp.' }
if ($wave3OriginalProfile -notmatch '^[A-Za-z0-9 _-]+$') { throw 'Tên hồ sơ chưa hỗ trợ.' }
$wave3Profile='Wave3Demo53Controlled'
$wave3ProfilePath=Join-Path $Mt5Data "MQL5\Profiles\Charts\$wave3Profile"
New-Item -ItemType Directory -Force -Path $wave3ProfilePath | Out-Null
$wave3PresetName='wave3_live_case53.set'
$wave3PresetPath=Join-Path $Mt5Data "MQL5\Presets\$wave3PresetName"
$wave3Repo=Split-Path $PSScriptRoot -Parent
$wave3Began=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
try {
    if ($Action -eq 'PREFLIGHT') {
        $wave3Script='Wave3DemoLiveProbe'
        $wave3Preset="InpOutput=$Root\preflight.json`r`nInpSymbol=$Symbol`r`nInpCloseTerminal=true`r`n"
    } else {
        if (Test-Path -LiteralPath (Join-Path $wave3Folder "$Label.json")) { throw 'Bằng chứng đã có; không ghi đè.' }
        $wave3Proof=Get-Content -Raw -LiteralPath $wave3ProbePath | ConvertFrom-Json
        if ($wave3Proof.tester -ne 0 -or $wave3Proof.account_demo -ne 1 -or $wave3Proof.other_experts -ne 0 -or $wave3Proof.symbol -ne $Symbol -or $wave3Proof.connected -ne 1) { throw 'Chưa xác nhận tài khoản demo và hồ sơ riêng sạch.' }
        if ($wave3Began-[long]$wave3Proof.utc_ms -gt 1800000) { throw 'Đọc lại trạng thái trước kiểm; bằng chứng đã quá 30 phút.' }
        if ($Action -eq 'OPEN' -and ($wave3Proof.all_positions -ne 0 -or $wave3Proof.xau_orders -ne 0 -or $wave3Proof.market_open -ne 1)) { throw 'Không trống hoặc thị trường chưa mở.' }
        $wave3Script='Wave3DemoLiveCase'
        $wave3Preset="InpRoot=$Root`r`nInpSymbol=$Symbol`r`nInpAction=$Action`r`nInpLabel=$Label`r`nInpPermitControlledOrders=$($ControlledOrders.IsPresent.ToString().ToLower())`r`nInpCloseTerminal=true`r`n"
    }
    [IO.File]::WriteAllText($wave3PresetPath,$wave3Preset,$Mt5Utf16)
    $wave3Enabled=[int]$wave3Mutation
    $wave3Proxy=if ($Action -eq 'OFFLINE') { "ProxyEnable=1`r`nProxyType=2`r`nProxyAddress=127.0.0.1:1" } else { 'ProxyEnable=0' }
    $wave3Config=@"
[Common]
$wave3Proxy
[Charts]
ProfileLast=$wave3Profile
[Experts]
Enabled=$wave3Enabled
AllowLiveTrading=$wave3Enabled
AllowDllImport=0
Profile=0
Account=1
[StartUp]
Script=BotVang\$wave3Script
ScriptParameters=$wave3PresetName
Symbol=$Symbol
Period=M5
"@
    [void](Stop-MainTerminal)
    if (-not (Invoke-MainTerminal $wave3Config 2)) { throw 'MT5 chưa tắt hoàn toàn sau ca kiểm.' }
    $wave3Result=if ($Action -eq 'PREFLIGHT') { $wave3ProbePath } else { Join-Path $wave3Folder "$Label.json" }
    $wave3Data=Get-Content -Raw -LiteralPath $wave3Result | ConvertFrom-Json
    if ([long]$wave3Data.utc_ms -lt $wave3Began-1000) { throw 'Kết quả cũ; không chấp nhận.' }
    if ($Action -eq 'PREFLIGHT') {
        if ($wave3Data.account_demo -ne 1 -or $wave3Data.tester -ne 0 -or $wave3Data.other_experts -ne 0) { throw 'Hồ sơ chưa sạch hoặc tài khoản không phải demo.' }
    } elseif ($wave3Data.passed -ne $true) { throw "Ca kiểm chưa đạt: $($wave3Data.reason)" }
    $wave3Data | ConvertTo-Json -Depth 8
} finally {
    # Return to the exact prior profile, with global trading OFF and the sealed observer.
    [void](Stop-MainTerminal)
    & (Join-Path $PSScriptRoot 'start-wave3-forward.ps1') -PrepareOnly
    $wave3ForwardIni=Join-Path $wave3Repo 'local\wave3-forward-51\forward.ini'
    $wave3ForwardText=[IO.File]::ReadAllText($wave3ForwardIni).Replace('AllowDllImport=0',"AllowDllImport=0`r`nProfile=1`r`nAccount=1")
    $wave3Restore="[Common]`r`nProxyEnable=0`r`n[Charts]`r`nProfileLast=$wave3OriginalProfile`r`n"+$wave3ForwardText
    [IO.File]::WriteAllText($wave3ForwardIni,$wave3Restore,$Mt5Utf16)
    Start-Process -FilePath $Mt5Terminal -ArgumentList "/config:`"$wave3ForwardIni`"" -WindowStyle Hidden | Out-Null
    Start-Sleep -Seconds 10
    & python -B -X utf8 (Join-Path $PSScriptRoot 'check-wave3-forward-health.py')
}
