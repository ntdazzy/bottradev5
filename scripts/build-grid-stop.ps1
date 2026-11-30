# GridStop / FlipTrail / SmcBot build: copies repo mql5/ GridStop, FlipTrail and SmcBot sources (UTF-8 -> UTF-16 LE with BOM, so MetaEditor reads
# Vietnamese text) into the ISOLATED terminal local\grid-stop-20261008\terminal only, compiles each target
# (-Instance 2: terminal2, a second copy for parallel tester runs; -Instance 3: live, the copy that runs demo bot 1;
# -Instance 4: live2, the copy that runs demo bot 2)
# with that terminal's own MetaEditor64.exe in /portable mode and parses the .log (MetaEditor always exits 0).
# Exit code 1 on any error or warning. It never touches the main MT5 data folder or other isolated terminals.
param(
    [string[]]$Target = @('Experts\BotVang\GridStopEA.mq5'),
    [ValidateSet(1,2,3,4)][int]$Instance = 1
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$repo = Split-Path $PSScriptRoot -Parent
$terminal = Join-Path $repo ('local\grid-stop-20261008\' + @('terminal', 'terminal2', 'live', 'live2')[$Instance - 1])
$src = Join-Path $repo 'mql5'
$metaEditor = Join-Path $terminal 'MetaEditor64.exe'
$mql = Join-Path $terminal 'MQL5'
if (-not (Test-Path $mql) -or -not (Test-Path $metaEditor)) { throw "Isolated grid terminal missing: $terminal" }
$busy = Get-Process metaeditor64 -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -and $_.Path.StartsWith($terminal + '\', [StringComparison]::OrdinalIgnoreCase) }
if ($busy) { throw 'Isolated grid MetaEditor is running' }

$utf16 = New-Object System.Text.UnicodeEncoding($false, $true)
$utf8 = New-Object System.Text.UTF8Encoding($false)
$copied = 0
$files = @(Get-ChildItem (Join-Path $src 'Include\BotVang\GridStop') -Recurse -File -Include *.mqh) +
         @(Get-ChildItem (Join-Path $src 'Include\BotVang\FlipTrail') -Recurse -File -Include *.mqh) +
         @(Get-ChildItem (Join-Path $src 'Include\BotVang\SmcBot') -Recurse -File -Include *.mqh) +
         @(Get-ChildItem (Join-Path $src 'Experts\BotVang') -File -Filter 'GridStop*.mq5') +
         @(Get-ChildItem (Join-Path $src 'Experts\BotVang') -File -Filter 'FlipTrail*.mq5') +
         @(Get-ChildItem (Join-Path $src 'Experts\BotVang') -File -Filter 'SmcBot*.mq5') +
         @(Get-ChildItem (Join-Path $src 'Experts\BotVang') -File -Filter 'ScalpEma*.mq5') +
         @(Get-ChildItem (Join-Path $src 'Experts\BotVang') -File -Filter 'ZoneWick*.mq5') +
         @(Get-ChildItem (Join-Path $src 'Experts\BotVang') -File -Filter 'SnrScalp*.mq5') +
         @(Get-ChildItem (Join-Path $src 'Experts\BotVang') -File -Filter 'Breakout*.mq5') +
         @(Get-ChildItem (Join-Path $src 'Experts\BotVang') -File -Filter 'GoldLevels*.mq5') +
         @(Get-ChildItem (Join-Path $src 'Experts\BotVang') -File -Filter 'Sfp*.mq5') +
         @(Get-ChildItem (Join-Path $src 'Scripts\BotVang') -File -Filter 'GridStop*.mq5' -ErrorAction SilentlyContinue)
foreach ($f in $files) {
    $dst = Join-Path $mql $f.FullName.Substring($src.Length + 1)
    New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null
    [System.IO.File]::WriteAllText($dst, [System.IO.File]::ReadAllText($f.FullName, $utf8), $utf16)
    $copied++
}
Write-Host "Copied $copied files into $mql"

$failed = $false
foreach ($t in $Target) {
    $file = Join-Path $mql $t
    if (-not (Test-Path $file)) { Write-Host "ERROR: missing $file"; $failed = $true; continue }
    $log = [System.IO.Path]::ChangeExtension($file, '.log')
    Remove-Item $log -ErrorAction SilentlyContinue
    Start-Process -FilePath $metaEditor -ArgumentList '/portable', "/compile:`"$file`"", "/log:`"$log`"", "/inc:`"$mql`"" -Wait -NoNewWindow
    if (-not (Test-Path $log)) { Write-Host "ERROR: MetaEditor wrote no log for $t"; $failed = $true; continue }
    $lines = [System.IO.File]::ReadAllLines($log, [System.Text.Encoding]::Unicode)
    $lines | Where-Object { $_ -match ': (error|warning) ' } | ForEach-Object { Write-Host $_ }
    $result = $lines | Where-Object { $_ -match '^Result: \d+ errors?, \d+ warnings?' } | Select-Object -Last 1
    Write-Host "$t -> $result"
    $m = [regex]::Match([string]$result, '^Result: (\d+) errors?, (\d+) warnings?')
    if (-not $m.Success -or [int]$m.Groups[1].Value -gt 0 -or [int]$m.Groups[2].Value -gt 0) { $failed = $true }
}
if ($failed) { exit 1 }
