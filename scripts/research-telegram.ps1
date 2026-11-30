param(
    [ValidateSet('Setup', 'Check', 'Preview', 'Send', 'Update')][string]$Mode = 'Preview',
    [string]$Outbox = (Join-Path $PSScriptRoot '..\local\research-telegram\outbox'),
    [string]$UpdateReport,
    [string]$PreviousReport
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$Store = Join-Path $PSScriptRoot '..\local\research-telegram'
$Credentials = Join-Path $Store 'credentials.dpapi'

function Get-TextHash([string]$Text) {
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try {
        return ([BitConverter]::ToString($algorithm.ComputeHash([Text.Encoding]::UTF8.GetBytes($Text)))).Replace('-', '').ToLowerInvariant()
    } finally { $algorithm.Dispose() }
}

function Open-Secret([Security.SecureString]$Secret) {
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Secret)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
}

function Invoke-Telegram([string]$Token, [string]$Method, [hashtable]$Body) {
    $allowed = @('getMe', 'getChat', 'sendMessage', 'editMessageText')
    if ($Method -notin $allowed) { throw 'METHOD_NOT_ALLOWED' }
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    try {
        $json = [Text.Encoding]::UTF8.GetBytes(($Body | ConvertTo-Json -Depth 5 -Compress))
        $reply = Invoke-RestMethod -Method Post -Uri "https://api.telegram.org/bot$Token/$Method" -Body $json -ContentType 'application/json; charset=utf-8' -TimeoutSec 30 -MaximumRedirection 0
    } catch {
        $record = $_
        $status = 'NETWORK'
        $description = 'kiem tra mang, ma bot va quyen gui; khong in URL/ma bi mat.'
        $responseProperty = $record.Exception.PSObject.Properties['Response']
        if ($null -ne $responseProperty -and $null -ne $responseProperty.Value) { $status = [string][int]$responseProperty.Value.StatusCode }
        if ($null -ne $record.ErrorDetails) {
            try {
                $failure = $record.ErrorDetails.Message | ConvertFrom-Json
                if ($failure.PSObject.Properties.Name -contains 'description') {
                    $description = ([string]$failure.description).Replace($Token, '[REDACTED]')
                    if ($Body.ContainsKey('chat_id')) { $description = $description.Replace([string]$Body.chat_id, '[CHAT_REDACTED]') }
                    if ($description.Length -gt 200) { $description = $description.Substring(0, 200) }
                }
            } catch { $description = 'khong doc duoc ly do Telegram; khong in phan hoi tho.' }
        }
        throw "TELEGRAM_$($Method)_REQUEST_FAILED HTTP_$($status): $description"
    }
    if ($reply.ok -ne $true) { throw "TELEGRAM_$($Method)_REFUSED" }
    return $reply.result
}

function Read-Credentials {
    if (-not (Test-Path -LiteralPath $Credentials)) { throw 'TELEGRAM_NOT_CONFIGURED: can chay -Mode Setup truoc.' }
    try {
        $secure = ConvertTo-SecureString ([IO.File]::ReadAllText($Credentials).Trim())
        $config = (Open-Secret $secure) | ConvertFrom-Json
        if ($config.token -notmatch '^\d+:[A-Za-z0-9_-]+$') { throw 'INVALID_TOKEN' }
        return $config
    } catch { throw 'CREDENTIALS_UNREADABLE: chi tai khoan Windows da thiet lap moi doc duoc.' }
}

function Confirm-Evidence($Report) {
    if ($Report.schema -ne 'botvang.research.telegram.1') { throw 'UNKNOWN_REPORT_SCHEMA' }
    foreach ($key in @('summary', 'audit', 'selection')) {
        $path = $Report.$key
        $hashKey = $key + '_sha256'
        if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $Report.$hashKey) { throw "CHANGED_$($key)_EVIDENCE" }
    }
    $audit = Get-Content -LiteralPath $Report.audit -Raw -Encoding UTF8 | ConvertFrom-Json
    $folder = Split-Path -Parent $Report.audit
    foreach ($entry in $audit.files_sha256.PSObject.Properties) {
        if ([IO.Path]::GetFileName($entry.Name) -ne $entry.Name) { throw 'INVALID_CASE_PATH' }
        if ((Get-FileHash -LiteralPath (Join-Path $folder $entry.Name) -Algorithm SHA256).Hash.ToLowerInvariant() -ne $entry.Value) { throw 'CHANGED_CASE_EVIDENCE' }
    }
    if (@($Report.messages).Count -ne 2) { throw 'INCOMPLETE_MARKETS' }
    foreach ($message in $Report.messages) {
        if ([string]::IsNullOrWhiteSpace($message.text) -or $message.text.Length -gt 4096) { throw 'INVALID_MESSAGE_LENGTH' }
    }
}

function Send-Report($Report, [string]$ReportHash, $Config, [string]$ReceiptFolder, [string]$PreviousHash = '', $PreviousDocument = $null) {
    Confirm-Evidence $Report
    $destination = Get-TextHash "$($Config.bot_id):$($Config.chat_id)"
    for ($index = 0; $index -lt $Report.messages.Count; $index++) {
        $key = Get-TextHash "$ReportHash`:$index`:$destination"
        $path = Join-Path $ReceiptFolder ($key + '.json')
        if ($PreviousHash -ne '' -and $null -ne $PreviousDocument) {
            $before = $PreviousDocument.messages[$index]
            $after = $Report.messages[$index]
            $beforeFormat = if ($before.PSObject.Properties.Name -contains 'parse_mode') { $before.parse_mode } else { '' }
            $afterFormat = if ($after.PSObject.Properties.Name -contains 'parse_mode') { $after.parse_mode } else { '' }
            if ($before.text -ceq $after.text -and $beforeFormat -ceq $afterFormat) {
                $previousKey = Get-TextHash "$PreviousHash`:$index`:$destination"
                $previousPath = Join-Path $ReceiptFolder ($previousKey + '.json')
                if (-not (Test-Path -LiteralPath $previousPath)) { throw 'PREVIOUS_DELIVERY_MISSING' }
                $previous = Get-Content -LiteralPath $previousPath -Raw -Encoding UTF8 | ConvertFrom-Json
                if ($previous.status -ne 'SENT' -or $previous.message_id -le 0) { throw 'PREVIOUS_DELIVERY_NOT_CONFIRMED' }
                if (Test-Path -LiteralPath $path) {
                    $current = Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
                    if ($current.status -eq 'SENT') { Write-Output "ALREADY_SENT $key"; continue }
                    $archive = $path + '.before-unchanged-confirmation'
                    if (Test-Path -LiteralPath $archive) { throw 'UNCERTAIN_ARCHIVE_ALREADY_EXISTS' }
                    [IO.File]::Copy($path, $archive, $false)
                }
                $receipt = [ordered]@{status = 'SENT'; report_sha256 = $ReportHash; index = $index; message_id = $previous.message_id; inherited_unchanged_confirmation = $PreviousHash; new_network_request_made = $false; utc = [DateTime]::UtcNow.ToString('o')}
                [IO.File]::WriteAllText($path, ($receipt | ConvertTo-Json), [Text.UTF8Encoding]::new($false))
                Write-Output "UNCHANGED_CONFIRMED $key message_id=$($previous.message_id)"
                continue
            }
        }
        if (Test-Path -LiteralPath $path) {
            $old = Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($old.status -eq 'SENT') { Write-Output "ALREADY_SENT $key"; continue }
            throw 'DELIVERY_UNCERTAIN: da thu gui nhung chua co xac nhan; kiem tra Telegram truoc, khong tu gui lai.'
        }
        $method = 'sendMessage'
        $body = @{chat_id = $Config.chat_id; text = $Report.messages[$index].text; link_preview_options = @{is_disabled = $true}}
        if ($Report.messages[$index].PSObject.Properties.Name -contains 'parse_mode') {
            if ($Report.messages[$index].parse_mode -ne 'HTML') { throw 'UNSUPPORTED_MESSAGE_FORMAT' }
            $body.parse_mode = 'HTML'
        }
        if ($PreviousHash -ne '') {
            $previousKey = Get-TextHash "$PreviousHash`:$index`:$destination"
            $previousPath = Join-Path $ReceiptFolder ($previousKey + '.json')
            if (-not (Test-Path -LiteralPath $previousPath)) { throw 'PREVIOUS_DELIVERY_MISSING' }
            $previous = Get-Content -LiteralPath $previousPath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($previous.status -ne 'SENT' -or $previous.message_id -le 0) { throw 'PREVIOUS_DELIVERY_NOT_CONFIRMED' }
            $method = 'editMessageText'
            $body.message_id = $previous.message_id
        }
        $receipt = [ordered]@{ status = 'DELIVERY_UNCERTAIN'; report_sha256 = $ReportHash; index = $index; message_id = $null; utc = [DateTime]::UtcNow.ToString('o') }
        [IO.File]::WriteAllText($path, ($receipt | ConvertTo-Json), [Text.UTF8Encoding]::new($false))
        $reply = Invoke-Telegram $Config.token $method $body
        if ($reply.chat.id.ToString() -ne $Config.chat_id.ToString() -or $reply.message_id -le 0) { throw 'DELIVERY_NOT_CONFIRMED' }
        if ($method -eq 'editMessageText' -and $reply.message_id -ne $body.message_id) { throw 'EDITED_WRONG_MESSAGE' }
        $receipt.status = 'SENT'
        $receipt.message_id = $reply.message_id
        [IO.File]::WriteAllText($path, ($receipt | ConvertTo-Json), [Text.UTF8Encoding]::new($false))
        Write-Output "SENT $key message_id=$($reply.message_id)"
    }
}

function Invoke-ResearchTelegram {
    if ($Mode -eq 'Setup') {
        if (Test-Path -LiteralPath $Credentials) { throw 'ALREADY_CONFIGURED: khong ghi de noi nhan da luu.' }
        $secret = Read-Host 'Nhap ma bi mat cua bot (duoc an, khong gui trong chat)' -AsSecureString
        $token = Open-Secret $secret
        if ($token -notmatch '^\d+:[A-Za-z0-9_-]+$') { throw 'INVALID_TOKEN_FORMAT' }
        $chatId = Read-Host 'Nhap chat_id cua noi nhan, hoac @ten_kenh'
        if ($chatId -notmatch '^(-?\d+|@[A-Za-z0-9_]+)$') { throw 'INVALID_CHAT_ID' }
        $bot = Invoke-Telegram $token 'getMe' @{}
        $chat = Invoke-Telegram $token 'getChat' @{chat_id = $chatId}
        $title = if ($chat.PSObject.Properties.Name -contains 'title') { $chat.title } else { $chat.first_name }
        $confirm = Read-Host "Bot @$($bot.username), noi nhan '$title'. Nhap YES de luu"
        if ($confirm -cne 'YES') { throw 'SETUP_CANCELLED' }
        $config = @{token = $token; bot_id = $bot.id; bot_username = $bot.username; chat_id = $chat.id.ToString()}
        $encrypted = ConvertTo-SecureString ($config | ConvertTo-Json -Compress) -AsPlainText -Force | ConvertFrom-SecureString
        New-Item -ItemType Directory -Path $Store -Force | Out-Null
        [IO.File]::WriteAllText($Credentials, $encrypted, [Text.UTF8Encoding]::new($false))
        Write-Output 'CONFIGURED_NOT_SENT: da luu ma hoa tren may, chua gui ket qua.'
        return
    }
    if ($Mode -eq 'Check') {
        $config = Read-Credentials
        $bot = Invoke-Telegram $config.token 'getMe' @{}
        $chat = Invoke-Telegram $config.token 'getChat' @{chat_id = $config.chat_id}
        if ($bot.id -ne $config.bot_id -or $chat.id.ToString() -ne $config.chat_id) { throw 'DESTINATION_MISMATCH' }
        Write-Output 'CONNECTION_OK_NOT_SENT'
        return
    }
    if (-not (Test-Path -LiteralPath $Outbox)) { Write-Output 'NO_NEW_REPORTS'; return }
    $reports = @(Get-ChildItem -LiteralPath $Outbox -Filter '*.json' -File | Sort-Object Name)
    if ($reports.Count -eq 0) { Write-Output 'NO_NEW_REPORTS'; return }
    $lock = $null
    $previousHash = ''
    $previousDocument = $null
    try {
        if ($Mode -eq 'Send' -or $Mode -eq 'Update') {
            $config = Read-Credentials
            $receiptFolder = Join-Path $Store 'receipts'
            New-Item -ItemType Directory -Path $receiptFolder -Force | Out-Null
            $lock = [IO.File]::Open((Join-Path $Store 'send.lock'), [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
        }
        if ($Mode -eq 'Update') {
            if ($UpdateReport -eq '' -or $PreviousReport -eq '') { throw 'UPDATE_NEEDS_BOTH_REPORT_PATHS' }
            $previousFile = Get-Item -LiteralPath $PreviousReport
            $previousHash = (Get-FileHash -LiteralPath $previousFile.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
            if ($previousHash -ne $previousFile.BaseName) { throw 'PREVIOUS_REPORT_CHANGED' }
            $previousDocument = Get-Content -LiteralPath $previousFile.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
            Confirm-Evidence $previousDocument
            $reports = @(Get-Item -LiteralPath $UpdateReport)
        }
        foreach ($file in $reports) {
            $hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
            if ($hash -ne $file.BaseName) { throw 'REPORT_CHANGED_AFTER_PREPARATION' }
            $report = Get-Content -LiteralPath $file.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($Mode -eq 'Update') {
                foreach ($key in @('indicator_name', 'summary_sha256', 'audit_sha256', 'selection_sha256')) {
                    if ($report.$key -ne $previousDocument.$key) { throw 'UPDATE_MUST_KEEP_THE_SAME_RESEARCH' }
                }
                for ($index = 0; $index -lt 2; $index++) {
                    if ($report.messages[$index].market -ne $previousDocument.messages[$index].market) { throw 'UPDATE_MARKET_ORDER_CHANGED' }
                }
            }
            if ($Mode -eq 'Preview') {
                Confirm-Evidence $report
                foreach ($message in $report.messages) { Write-Output $message.text; Write-Output '' }
            } else { Send-Report $report $hash $config $receiptFolder $previousHash $previousDocument }
        }
    } finally { if ($null -ne $lock) { $lock.Dispose() } }
}

if ($MyInvocation.InvocationName -ne '.') {
    try { Invoke-ResearchTelegram }
    catch { Write-Error ("RESEARCH_TELEGRAM_FAILED: " + $_.Exception.Message) -ErrorAction Continue; exit 1 }
}
