param([Parameter(Mandatory=$true)][ValidateSet('Gold','Btc')][string]$Asset,
      [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_]+$')][string]$ProbeRun,
      [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_]+$')][string]$RunName,
      [Parameter(Mandatory=$true)][ValidateRange(1,9999)][int]$ConfirmedAccountLast4,
      [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-f]{64}$')][string]$ConfirmedAccountKey,
      [switch]$Portfolio,
      [switch]$RecoveryInstance,
      [ValidatePattern('^[A-Za-z0-9_-]*$')][string]$QualificationName='')
$ErrorActionPreference='Stop'
if($RecoveryInstance -and -not $Portfolio){throw 'RECOVERY_INSTANCE_REQUIRES_PORTFOLIO'}
$repo=Split-Path $PSScriptRoot -Parent
$work=Join-Path $repo 'local\author-portfolio-20261011'
$botWorkspace=if($Portfolio){'author-portfolio-20261011'}else{'author-demo-20261010'}
$probeWorkspace=if($Portfolio){'author-demo-20261010'}else{'author-portfolio-20261011'}
$namespace=if($Portfolio){'portfolio126'}else{'demo123'}
$expert=if($Portfolio){'PortfolioMultiDemo'}else{'ResearchMultiDemo'}
$launch=Get-Content -LiteralPath (Join-Path $repo "local\$probeWorkspace\$ProbeRun\launch.json") -Raw|ConvertFrom-Json
$directProbe=$launch.mode -eq 'Probe' -and $launch.asset -eq $Asset -and $launch.confirmed_last4 -eq $ConfirmedAccountLast4
$peer=if($Asset -eq 'Gold'){'live'}else{'live2'}
$peerProbe=$Portfolio -and $launch.authority -eq 'READ_ONLY_NO_ORDERS' -and $launch.terminal -eq $peer
if($peerProbe){
 $probeBinary=Join-Path $repo 'local\author-observer-20261010\compile-terminal\MQL5\Scripts\BotVang\AuthorDemoAccountProbe.ex5'
 $peerProbe=(Get-FileHash -LiteralPath $probeBinary).Hash.ToLowerInvariant() -eq $launch.binary_sha256
}
if(-not $directProbe -and -not $peerProbe){throw 'CONFIRMED_READBACK_REQUIRED'}
$age=([DateTime]::UtcNow-([DateTimeOffset]$launch.utc).UtcDateTime).TotalSeconds
if($age -lt 0 -or $age -gt 120){throw 'READBACK_TOO_OLD_OR_FUTURE'}
$values=@{}; foreach($row in Import-Csv -LiteralPath $launch.output){if($row.key -ne 'owned_deal_b64'){$values[$row.key]=$row.value}}
if($values.demo -ne 'true' -or $values.connected -ne '1' -or $values.account_key -ne $ConfirmedAccountKey -or [int]$values.account_last4 -ne $ConfirmedAccountLast4 -or $values.positions -ne '0' -or $values.orders -ne '0'){throw 'CONFIRMED_FLAT_DEMO_REQUIRED'}
$symbol=if($Asset -eq 'Gold'){'XAUUSD'}else{'BTCUSD'}
$suffix=if($RecoveryInstance){'-recovery-terminal'}else{'-terminal'}
$terminal=Join-Path $repo ("local\$botWorkspace\"+$Asset.ToLowerInvariant()+$suffix)
if((Resolve-Path -LiteralPath $terminal).Path -ne $terminal -or (Get-Item -LiteralPath $terminal -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'UNEXPECTED_OLD_TERMINAL'}
$receiptName=if($QualificationName -eq ''){'qualification-'+$Asset.ToLowerInvariant()}else{$QualificationName}
$qualified=Get-Content -LiteralPath (Join-Path $repo ("local\$botWorkspace\"+$receiptName+'.json')) -Raw|ConvertFrom-Json
if($qualified.account_key -ne $ConfirmedAccountKey -or $qualified.last4 -ne $ConfirmedAccountLast4 -or $qualified.symbol -ne $symbol){throw 'OLD_BOT_IDENTITY_CHANGED'}
if((Get-FileHash -LiteralPath (Join-Path $terminal "MQL5\Experts\BotVang\$expert.ex5")).Hash.ToLowerInvariant() -ne $qualified.binary_sha256){throw 'OLD_BOT_BINARY_CHANGED'}
$common=Join-Path $env:APPDATA ("MetaQuotes\Terminal\Common\Files\ResearchSignals\$namespace\accounts\"+$ConfirmedAccountKey+'\'+$symbol)
$health=@{}; foreach($line in Get-Content -LiteralPath (Join-Path $common 'health.txt')){$pair=$line -split '=',2; $health[$pair[0]]=$pair[1]}
if($health.active -ne '0' -or $health.waiting -ne '0' -or $health.connected -ne '1' -or $health.failed -ne '0' -or $health.blocked -ne '0' -or [int]$health.last4 -ne $ConfirmedAccountLast4 -or $health.symbol -ne $symbol){throw 'OLD_BOT_NOT_HEALTHY_AND_FLAT'}
$stream=[IO.File]::Open((Join-Path $common 'events.csv'),[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::ReadWrite)
$buffer=[IO.MemoryStream]::new()
try{$stream.CopyTo($buffer); $eventBytes=$buffer.ToArray()}finally{$stream.Dispose(); $buffer.Dispose()}
$events=[Text.Encoding]::UTF8.GetString($eventBytes).TrimStart([char]0xFEFF)|ConvertFrom-Csv
foreach($signal in $events|Where-Object {$_.event -eq 'SOURCE_SIGNAL'}){
 $last=$events|Where-Object {$_.provider -eq $signal.provider -and $_.known_ms -eq $signal.known_ms -and (-not $Portfolio -or $_.side -eq $signal.side)}|Select-Object -Last 1
 if([int]$last.status -notin @(4,5)){throw 'OLD_BOT_HAS_UNSETTLED_SIGNAL_OR_REQUEST'}
}
$process=@(Get-Process terminal64 -ErrorAction SilentlyContinue|Where-Object {$_.Path -eq (Join-Path $terminal 'terminal64.exe')})
if($process.Count -ne 1){throw 'EXACT_OLD_PROCESS_REQUIRED'}
$record=Join-Path $work $RunName; if(Test-Path -LiteralPath $record){throw 'EVIDENCE_EXISTS'}
New-Item -ItemType Directory -Path $record|Out-Null
[IO.File]::WriteAllBytes((Join-Path $record 'old-events-snapshot.csv'),$eventBytes)
$pidToStop=$process[0].Id
$proof=[ordered]@{asset=$Asset;last4=$ConfirmedAccountLast4;old_pid=$pidToStop;old_executable=$process[0].Path;probe_output=$launch.output;probe_sha256=(Get-FileHash -LiteralPath $launch.output).Hash.ToLowerInvariant();health=$health;events_sha256=(Get-FileHash -LiteralPath (Join-Path $record 'old-events-snapshot.csv')).Hash.ToLowerInvariant();no_position_or_pending_request_observed=$true;post_stop_broker_readback_required=$true;utc=[DateTime]::UtcNow.ToString('o')}
$proof|ConvertTo-Json -Depth 5|Set-Content -LiteralPath (Join-Path $record 'before-stop.json') -Encoding utf8
Stop-Process -Id $pidToStop -ErrorAction Stop
$process[0].WaitForExit()
if(Get-Process terminal64 -ErrorAction SilentlyContinue|Where-Object {$_.Path -eq (Join-Path $terminal 'terminal64.exe')}){throw 'OLD_PROCESS_NOT_STOPPED'}
[ordered]@{stopped_pid=$pidToStop;utc=[DateTime]::UtcNow.ToString('o');new_bot_not_started=$true;post_stop_broker_readback_required=$true}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $record 'stopped.json') -Encoding utf8
'Stopped only the selected confirmed flat author demo. Read the broker again before starting126. No charts, positions, files or S1 were removed.'
