# Test connection loss only in the main MT5, with a labelled TEST dataset.
# The existing direct connection is restored in finally. No network adapter/firewall change.
param([string]$Root = 'Wave3\forward_tests\connection51_v1')
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'mt5-main.ps1')
if (-not $Root.StartsWith('Wave3\forward_tests\')) { throw 'Chỉ cho phép dữ liệu TEST.' }
$wave3TestPreset = Join-Path $Mt5Data 'MQL5\Presets\wave3_connection_test.set'
[System.IO.File]::WriteAllText($wave3TestPreset, "InpRoot=$Root`r`nInpMode=RUNTIME`r`nInpCloseTerminal=true`r`n", $Mt5Utf16)
$wave3DefaultIni = Join-Path $Mt5Data 'config\common.ini'
$wave3DefaultText = [System.IO.File]::ReadAllText($wave3DefaultIni)
if ($wave3DefaultText -notmatch '(?m)^ProxyEnable=0\s*$') { throw 'Chưa xác nhận MT5 dùng kết nối trực tiếp; không thay cấu hình proxy.' }
function Invoke-Wave3ConnectionProbe([bool]$Offline) {
    $wave3Proxy = if ($Offline) { "ProxyEnable=1`r`nProxyType=2`r`nProxyAddress=127.0.0.1:1" } else { 'ProxyEnable=0' }
    $wave3Ini = @"
[Common]
$wave3Proxy
[Experts]
Enabled=0
AllowLiveTrading=0
AllowDllImport=0
[StartUp]
Script=BotVang\Wave3ForwardVerify
ScriptParameters=wave3_connection_test.set
Symbol=XAUUSDm
Period=M5
"@
    [void](Stop-MainTerminal)
    if (-not (Invoke-MainTerminal $wave3Ini 3)) { throw 'MT5 chưa đóng sau bài kiểm kết nối.' }
}
Invoke-Wave3ConnectionProbe $false
try { Invoke-Wave3ConnectionProbe $true }
finally { Invoke-Wave3ConnectionProbe $false }
Write-Host "Đã chạy online → proxy tạm không có kết nối → online. Kiểm events/heartbeat tại $Root\runtime."
