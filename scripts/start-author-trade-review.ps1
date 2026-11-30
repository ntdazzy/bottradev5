param([string]$Run = 'portfolio147_review_v3', [int]$Port = 8766)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
$folder = Join-Path $root "local\author-portfolio-20261011\$Run"
if ($Run -notmatch '^[a-zA-Z0-9_-]+$' -or -not (Test-Path -LiteralPath (Join-Path $folder 'verification.json'))) { throw 'Missing verified history run' }
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) { throw "Port $Port is already in use. Choose another port." }
$script = Join-Path $root 'scripts\serve-author-trade-review.py'
$process = Start-Process -FilePath $python -ArgumentList @('-B', '-X', 'utf8', "`"$script`"", '--run', $Run, '--port', $Port) -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $folder 'server.log') -RedirectStandardError (Join-Path $folder 'server-error.log')
for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 250
    if ($process.HasExited) { throw "History viewer stopped. Read server-error.log in $folder" }
    try {
        $response = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/history" -TimeoutSec 2
        if ($response.snapshot.authority -eq 'READ_ONLY_ARCHIVED_DEMO') {
            [pscustomobject]@{ pid = $process.Id; url = "http://127.0.0.1:$Port/"; closed = $response.snapshot.closed; read_only = $true }
            return
        }
    } catch { if ($i -eq 39) { Stop-Process -Id $process.Id; throw } }
}
Stop-Process -Id $process.Id
throw 'History viewer did not become ready'
