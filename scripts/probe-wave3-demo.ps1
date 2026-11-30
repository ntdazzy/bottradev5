# Read-only account/session probe. Restore the sealed observer with trading OFF.
param([string]$Output='Wave3\demo_live_tests\preflight53\probe.json',[ValidateSet('XAUUSDm','BTCUSDm')][string]$Symbol='XAUUSDm')
$ErrorActionPreference='Stop'
if (-not $Output.StartsWith('Wave3\demo_live_tests\') -or $Output.Contains('..')) { throw 'Sai thư mục bằng chứng.' }
try {
    & (Join-Path $PSScriptRoot 'run-script.ps1') -Script 'BotVang\Wave3DemoLiveProbe' -Params "InpOutput=$Output;InpSymbol=$Symbol" -TimeoutMin 2
    if ($LASTEXITCODE -eq 2) { throw 'Chưa có kết quả đọc MT5.' }
    $wave3Path=Join-Path (Join-Path $env:APPDATA 'MetaQuotes\Terminal\Common\Files') $Output
    Get-Content -Raw -LiteralPath $wave3Path
} finally {
    & (Join-Path $PSScriptRoot 'start-wave3-forward.ps1')
}
