param([Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_]+$')][string]$RunName)
$ErrorActionPreference='Stop'
$repo=Split-Path $PSScriptRoot -Parent
$folder=Join-Path $repo ('local\author-portfolio-review-20261011\'+$RunName)
if(Test-Path -LiteralPath $folder){throw 'TEST_EVIDENCE_EXISTS'}
New-Item -ItemType Directory -Path $folder | Out-Null
$base=Join-Path $folder 'fixture'
$original=Join-Path $folder 'source.txt'
$copy=Join-Path $folder 'compiled-input.txt'
$utf8=[Text.UTF8Encoding]::new($false)
foreach($path in @($original,$copy,($base+'.ex5'),($base+'.log'))){[IO.File]::WriteAllText($path,'original-fixture',$utf8)}
$sourceHash=(Get-FileHash -LiteralPath $original).Hash.ToLowerInvariant()
$copiedHash=(Get-FileHash -LiteralPath $copy).Hash.ToLowerInvariant()
$sourceMap=@{}; $sourceMap[$original]=$sourceHash
$copiedMap=@{}; $copiedMap[$copy]=$copiedHash
[ordered]@{version=1;binary_sha256=$sourceHash;log_sha256=$sourceHash;sources=$sourceMap;compiled_inputs=$copiedMap} |
 ConvertTo-Json -Depth 5 | Set-Content -LiteralPath ($base+'.build.json') -Encoding utf8
$results=@()
& (Join-Path $PSScriptRoot 'check-author-build.ps1') -BuildBase $base
$results+=[pscustomobject]@{case='unchanged_build_accepted';passed=$true}
foreach($case in @(
 @{name='changed_source_refused';path=$original;message='SOURCE_CHANGED_SINCE_TARGET_BUILD'},
 @{name='changed_compiled_include_refused';path=$copy;message='SOURCE_CHANGED_SINCE_TARGET_BUILD'},
 @{name='changed_binary_refused';path=$base+'.ex5';message='BUILT_BINARY_CHANGED'},
 @{name='changed_log_refused';path=$base+'.log';message='BUILD_LOG_CHANGED'})){
 [IO.File]::WriteAllText($case.path,'changed-fixture',$utf8)
 $caught=''
 try { & (Join-Path $PSScriptRoot 'check-author-build.ps1') -BuildBase $base } catch { $caught=$_.Exception.Message }
 $results+=[pscustomobject]@{case=$case.name;passed=($caught -eq $case.message)}
 [IO.File]::WriteAllText($case.path,'original-fixture',$utf8)
}
$caught=''
try { & (Join-Path $PSScriptRoot 'check-author-build.ps1') -BuildBase (Join-Path $folder 'missing') } catch { $caught=$_.Exception.Message }
$results+=[pscustomobject]@{case='missing_receipt_refused';passed=($caught -eq 'BUILD_RECEIPT_REQUIRED_REBUILD_TARGET')}
$tokens=$null; $errors=$null
$tree=[Management.Automation.Language.Parser]::ParseFile((Join-Path $PSScriptRoot 'run-author-demo-terminal.ps1'),[ref]$tokens,[ref]$errors)
if($errors.Count -gt 0){throw 'LAUNCHER_PARSE_FAILED'}
$function=$tree.Find({param($node) $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Test-AuthorStartBalance'},$true)
if(-not $function){throw 'BALANCE_CHECK_FUNCTION_MISSING'}
$balanceCheck=$function.Body.GetScriptBlock()
$enabledAssignment=$tree.Find({param($node) $node -is [Management.Automation.Language.AssignmentStatementAst] -and $node.Left.Extent.Text -eq '$enabled'},$true)
if(-not $enabledAssignment){throw 'MODE_PERMISSION_ASSIGNMENT_MISSING'}
$permissionExpression=[scriptblock]::Create($enabledAssignment.Right.Extent.Text)
foreach($modeCase in @('Probe','Audit','SourceAudit','PriceAudit','ChartAudit')){
 $Mode=$modeCase
 $actual=& $permissionExpression
 $results+=[pscustomobject]@{case=('read_only_'+$modeCase);passed=($actual -eq 0)}
}
foreach($case in @(
 @{name='first_start_exact_balance';current=800.26;restoring=$false;wanted=$true},
 @{name='first_start_changed_balance_refused';current=799.81;restoring=$false;wanted=$false},
 @{name='resume_after_loss';current=799.81;restoring=$true;wanted=$true},
 @{name='resume_after_profit';current=810.26;restoring=$true;wanted=$true},
 @{name='resume_zero_balance_no_invented_cash';current=0;restoring=$true;wanted=$true},
 @{name='invalid_balance_refused';current=[double]::NaN;restoring=$true;wanted=$false},
 @{name='infinite_balance_refused';current=[double]::PositiveInfinity;restoring=$true;wanted=$false})){
 $actual=& $balanceCheck -CurrentBalance $case.current -InitialBalance 800.26 -Restoring $case.restoring
 $results+=[pscustomobject]@{case=$case.name;passed=($actual -eq $case.wanted)}
}
$results | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $folder 'results.json') -Encoding utf8
$failed=@($results | Where-Object {-not $_.passed})
[pscustomobject]@{Pass=$results.Count-$failed.Count;Fail=$failed.Count;NoTerminalStarted=$true} | ConvertTo-Json
if($failed.Count -gt 0){throw 'BUILD_RECEIPT_TEST_FAILED'}
