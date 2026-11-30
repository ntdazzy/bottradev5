# Delivery fixtures only. All Telegram network calls below are mocked.
. (Join-Path $PSScriptRoot 'research-telegram.ps1')

$testRoot = Join-Path $Store ('tests-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $testRoot -Force | Out-Null
$passed = 0
function Assert-True([bool]$Condition, [string]$Name) {
    if (-not $Condition) { throw "TEST_FAILED: $Name" }
    $script:passed++
}
function Assert-Throws([scriptblock]$Action, [string]$Expected) {
    $caught = $false
    try { & $Action | Out-Null } catch { $caught = $_.Exception.Message.Contains($Expected) }
    Assert-True $caught $Expected
}

$realTelegram = (Get-Command Invoke-Telegram).ScriptBlock
function Invoke-RestMethod { throw 'test transport failure: https://api.telegram.org/bot123456:FAKE_ONLY/sendMessage' }
try { Invoke-Telegram '123456:FAKE_ONLY' 'sendMessage' @{} | Out-Null }
catch { Assert-True (-not $_.Exception.Message.Contains('FAKE_ONLY') -and $_.Exception.Message.Contains('REQUEST_FAILED')) 'secret_not_in_error' }

$config = [pscustomobject]@{token = '123456:FAKE_ONLY'; bot_id = 111; chat_id = '222'}
$Credentials = Join-Path $testRoot 'fixture-credentials.dpapi'
$secure = ConvertTo-SecureString ($config | ConvertTo-Json -Compress) -AsPlainText -Force
[IO.File]::WriteAllText($Credentials, ($secure | ConvertFrom-SecureString))
Assert-True (-not [IO.File]::ReadAllText($Credentials).Contains('FAKE_ONLY')) 'credentials_encrypted'
$loaded = Read-Credentials
Assert-True ($loaded.token -eq $config.token -and $loaded.chat_id -eq '222') 'credentials_roundtrip'

$script:calls = 0
function Invoke-Telegram([string]$Token, [string]$Method, [hashtable]$Body) {
    $script:calls++
    if ($Method -ne 'sendMessage' -or $Body.chat_id -ne '222') { throw 'WRONG_METHOD_OR_DESTINATION' }
    return [pscustomobject]@{message_id = $script:calls; chat = [pscustomobject]@{id = 222}}
}
$file = Get-ChildItem -LiteralPath $Outbox -Filter '*.json' -File | Select-Object -Last 1
if ($null -eq $file) { throw 'PREPARE_A_VERIFIED_REPORT_FIRST' }
$report = Get-Content -LiteralPath $file.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
$hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
$receipts = Join-Path $testRoot 'sent'
New-Item -ItemType Directory -Path $receipts | Out-Null
Send-Report $report $hash $config $receipts | Out-Null
Assert-True ($script:calls -eq 2) 'one_message_per_market'
Send-Report $report $hash $config $receipts | Out-Null
Assert-True ($script:calls -eq 2) 'restart_does_not_duplicate'
$saved = @(Get-ChildItem -LiteralPath $receipts -Filter '*.json' | ForEach-Object { Get-Content -LiteralPath $_.FullName -Raw | ConvertFrom-Json })
Assert-True ($saved.Count -eq 2 -and @($saved | Where-Object { $_.status -eq 'SENT' -and $_.message_id -gt 0 }).Count -eq 2) 'positive_ack_required'

function Invoke-Telegram([string]$Token, [string]$Method, [hashtable]$Body) {
    $script:calls++
    if ($Method -ne 'editMessageText' -or $Body.message_id -notin @(1, 2)) { throw 'MUST_EDIT_PREVIOUS_MESSAGE' }
    return [pscustomobject]@{message_id = $Body.message_id; chat = [pscustomobject]@{id = 222}}
}
$updatedHash = '9' * 64
Send-Report $report $updatedHash $config $receipts $hash | Out-Null
Assert-True ($script:calls -eq 4) 'updates_edit_both_old_messages'
Send-Report $report $updatedHash $config $receipts $hash | Out-Null
Assert-True ($script:calls -eq 4) 'updated_report_does_not_duplicate'
Assert-Throws { Send-Report $report ('8' * 64) $config $receipts ('7' * 64) } 'PREVIOUS_DELIVERY_MISSING'

$oneChanged = ($report | ConvertTo-Json -Depth 10) | ConvertFrom-Json
$oneChanged.messages[1].text += "`nfixture changed"
$oneChangedHash = '6' * 64
$destination = Get-TextHash "$($config.bot_id):$($config.chat_id)"
$unchangedKey = Get-TextHash "$oneChangedHash`:0`:$destination"
$unchangedPath = Join-Path $receipts ($unchangedKey + '.json')
[IO.File]::WriteAllText($unchangedPath, '{"status":"DELIVERY_UNCERTAIN"}')
Send-Report $oneChanged $oneChangedHash $config $receipts $hash $report | Out-Null
Assert-True ($script:calls -eq 5) 'only_changed_market_calls_telegram'
$inherited = Get-Content -LiteralPath $unchangedPath -Raw | ConvertFrom-Json
Assert-True ($inherited.status -eq 'SENT' -and $inherited.message_id -eq 1 -and $inherited.inherited_unchanged_confirmation -eq $hash -and $inherited.new_network_request_made -eq $false) 'unchanged_market_uses_prior_positive_ack'
Assert-True (Test-Path -LiteralPath ($unchangedPath + '.before-unchanged-confirmation')) 'old_uncertain_evidence_preserved'
Send-Report $oneChanged $oneChangedHash $config $receipts $hash $report | Out-Null
Assert-True ($script:calls -eq 5) 'partial_update_does_not_duplicate'
$twoChanged = ($oneChanged | ConvertTo-Json -Depth 10) | ConvertFrom-Json
$twoChanged.messages[0].text += "`nfixture changed btc"
$blockedHash = '7' * 64
$blockedKey = Get-TextHash "$blockedHash`:0`:$destination"
[IO.File]::WriteAllText((Join-Path $receipts ($blockedKey + '.json')), '{"status":"DELIVERY_UNCERTAIN"}')
Assert-Throws { Send-Report $twoChanged $blockedHash $config $receipts $hash $report } 'DELIVERY_UNCERTAIN'
Assert-True ($script:calls -eq 5) 'changed_uncertain_market_is_not_retried'

$report.summary_sha256 = '0' * 64
Assert-Throws { Send-Report $report $hash $config $receipts } 'CHANGED_summary_EVIDENCE'
$report = Get-Content -LiteralPath $file.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
$uncertain = Join-Path $testRoot 'uncertain'
New-Item -ItemType Directory -Path $uncertain | Out-Null
function Invoke-Telegram([string]$Token, [string]$Method, [hashtable]$Body) {
    $script:calls++
    throw 'MOCK_TIMEOUT_AFTER_POST'
}
Assert-Throws { Send-Report $report $hash $config $uncertain } 'MOCK_TIMEOUT_AFTER_POST'
$afterTimeout = $script:calls
Assert-Throws { Send-Report $report $hash $config $uncertain } 'DELIVERY_UNCERTAIN'
Assert-True ($script:calls -eq $afterTimeout) 'uncertain_delivery_not_retried'

$Credentials = Join-Path $testRoot 'absent.dpapi'
Assert-Throws { Read-Credentials } 'TELEGRAM_NOT_CONFIGURED'
Set-Item -Path Function:Invoke-Telegram -Value $realTelegram
Write-Output "PASS $passed delivery checks; NO_REAL_MESSAGES_SENT; fixtures=$testRoot"
