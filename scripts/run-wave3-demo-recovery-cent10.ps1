# CENT10 (WAVE3-SETUP1-DEMO-5-CENT10): kiểm có kiểm soát trong terminal RIÊNG local\wave3-cent10-65\terminal.
# Không bao giờ dừng, cấu hình hoặc gắn EA vào MT5 chính. Bản sao của run-wave3-demo-recovery.ps1 (H50, giữ nguyên), đổi:
# - chỉ dùng terminal cent10, candidate-build.json / test-tools-build.json của vòng 65, Wave3DemoCent10LiveProbe/LiveCase;
# - mọi bước trừ PREFLIGHT chỉ chạy trên BTCUSDm: không thử lệnh XAU khi bot Wave3 có thể đang giao dịch XAU;
# - OPEN cần -ControlledOrders, -UnitCap 1 (lệnh nguyên 0,01) hoặc 2 (0,01/0,01 H50) và một PLAN cùng giới hạn trong 10 phút;
# - PREFLIGHT chạy thêm một PLAN không gửi lệnh để báo ngân sách rủi ro; số tiền bị che (***) trừ khi có -ShowMoney.
#   PLAN chạy TRƯỚC, ảnh chụp vị thế (LiveProbe) chạy SAU CÙNG, để preflight.json là lần đọc sàn mới nhất.
# Lưu UTF-8 có BOM để Windows PowerShell 5.1 đọc đúng chữ Việt.
param(
    [ValidateSet('PREFLIGHT','PLAN','OPEN','HIT1','PARTIAL','TARGET','TRAIL','SNAPSHOT','OFFLINE','RECONNECT','MISMATCH_LOCAL','MISMATCH_VOLUME','MISMATCH_SL','MISMATCH_CLOSED','CLOSE')][string]$Action='PREFLIGHT',
    [ValidateSet('XAUUSDm','BTCUSDm')][string]$Symbol='BTCUSDm',
    [ValidateSet('BUY','SELL')][string]$TestSide='BUY',
    [ValidatePattern('\AWave3\\demo_live_tests\\[A-Za-z0-9_-]{1,64}\z')][string]$Root='Wave3\demo_live_tests\cent10_65_v1',
    [ValidatePattern('\A[A-Za-z0-9_-]{1,64}\z')][string]$Label='preflight',
    [ValidateRange(0,2)][int]$UnitCap=0,
    [ValidatePattern('\A([0-9a-f]{64})?\z')][string]$AccountKey='',
    [switch]$ControlledOrders,
    [switch]$SkipBudget,
    [switch]$ShowMoney
)
$ErrorActionPreference='Stop'
$version='WAVE3-SETUP1-DEMO-5-CENT10'
$riskPercent='10'
$repo=Split-Path $PSScriptRoot -Parent
$base=Join-Path $repo 'local\wave3-cent10-65'
$candidate=Get-Content -LiteralPath (Join-Path $base 'candidate-build.json') -Raw | ConvertFrom-Json
$tools=Get-Content -LiteralPath (Join-Path $base 'test-tools-build.json') -Raw | ConvertFrom-Json
$workspace=Join-Path $base 'workspace'
$terminal=Join-Path $base 'terminal'
$binary=Join-Path $terminal 'terminal64.exe'
if($candidate.version -ne $version -or $tools.candidate_source_hash -ne $candidate.source_hash){throw 'Manifest không phải bản CENT10 đã kiểm (sai version hoặc công cụ kiểm của bản khác).'}
foreach($p in @($candidate.source_files.PSObject.Properties)+@($tools.source_files.PSObject.Properties)){
    if((Get-FileHash -LiteralPath (Join-Path $workspace $p.Name) -Algorithm SHA256).Hash.ToLower() -ne $p.Value){throw "Mã CENT10 trong workspace đã đổi: $($p.Name)"}
}
foreach($p in @($candidate.binaries.PSObject.Properties)+@($tools.binary_files.PSObject.Properties)){
    if((Get-FileHash -LiteralPath (Join-Path $terminal ('MQL5\'+$p.Name)) -Algorithm SHA256).Hash.ToLower() -ne $p.Value){throw "EX5 trong terminal cent10 đã đổi: $($p.Name)"}
}
$running=Get-Process terminal64,metaeditor64,metatester64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -and $_.Path.StartsWith($terminal,[StringComparison]::OrdinalIgnoreCase)}
if($running){throw 'Terminal cent10 riêng đang chạy; đợi nó tắt rồi mới kiểm tiếp.'}
if($Action -ne 'PREFLIGHT' -and $Symbol -ne 'BTCUSDm'){throw 'Chỉ PREFLIGHT được đọc XAUUSDm. Mọi bước khác chỉ chạy trên BTCUSDm (không thử lệnh XAU khi bot Wave3 có thể giao dịch XAU).'}
$mutation=$Action -in @('OPEN','HIT1','PARTIAL','TARGET','TRAIL','CLOSE')
if($mutation -and -not $ControlledOrders){throw 'Bước này đổi vị thế demo thật: cần -ControlledOrders (chủ dự án đã đồng ý riêng).'}
if($Action -eq 'OPEN' -and $UnitCap -notin @(1,2)){throw 'OPEN cần -UnitCap 1 (lệnh nguyên 0,01) hoặc 2 (0,01/0,01 theo H50).'}
if($Action -notin @('OPEN','PLAN') -and $UnitCap -ne 0){throw '-UnitCap chỉ dùng cho PLAN hoặc OPEN.'}
$expected=$AccountKey.ToLower()
$readyPath=Join-Path $repo 'lab\wave3_demo_auto_v5_cent10_ready.json'
if(-not $expected -and (Test-Path -LiteralPath $readyPath)){$expected=(Get-Content -LiteralPath $readyPath -Raw | ConvertFrom-Json).config.account_key}
if(-not $expected -and $Action -ne 'PREFLIGHT'){throw 'Chưa biết tài khoản demo cần kiểm: truyền -AccountKey <account_key trong preflight.json> sau khi chủ dự án xác nhận tài khoản.'}
$common=Join-Path $env:APPDATA 'MetaQuotes\Terminal\Common\Files'
$folder=Join-Path $common $Root
$output=Join-Path $folder ($Label+'.json')
if(Test-Path -LiteralPath $output){throw 'Bằng chứng này đã có; dùng -Label mới (không ghi đè).'}
$budgetLabel=$Label+'_budget'
if($Action -eq 'PREFLIGHT' -and -not $SkipBudget -and (Test-Path -LiteralPath (Join-Path $folder ($budgetLabel+'.json')))){throw 'Bằng chứng ngân sách đã có; dùng -Label mới.'}
$began=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
$proof=$null
if($Action -ne 'PREFLIGHT'){
    $proofPath=Join-Path $folder 'preflight.json'
    if(-not (Test-Path -LiteralPath $proofPath)){throw 'Chưa có preflight.json trong thư mục bằng chứng này; chạy PREFLIGHT trước.'}
    $proof=Get-Content -LiteralPath $proofPath -Raw | ConvertFrom-Json
    if($proof.tester -ne 0 -or $proof.account_demo -ne 1 -or $proof.account_key -ne $expected -or $proof.other_experts -ne 0 -or $proof.symbol -ne $Symbol -or $proof.connected -ne 1 -or $proof.snapshot_ok -ne 1 -or $proof.version -ne $version -or $proof.source_hash -ne $candidate.source_hash){throw 'Ảnh chụp tài khoản demo chưa đạt (sai tài khoản/bản/ký hiệu hoặc chưa kết nối).'}
    if($began-[long]$proof.utc_ms -gt 1800000){throw 'Preflight cũ hơn 30 phút; chạy PREFLIGHT mới trong thư mục mới.'}
    if($Action -eq 'OPEN'){
        if($proof.all_positions -ne 0 -or $proof.xau_orders -ne 0 -or $proof.market_open -ne 1){throw 'Tài khoản còn vị thế/lệnh chờ hoặc thị trường đóng; không mở lệnh thử.'}
        $plans=@(Get-ChildItem -LiteralPath $folder -Filter '*.json' | ForEach-Object {
            try { Get-Content -LiteralPath $_.FullName -Raw | ConvertFrom-Json } catch { $null }
        } | Where-Object { $_ -and $_.action -eq 'PLAN' -and $_.passed -eq $true -and $_.unit_cap -eq $UnitCap -and $_.symbol -eq $Symbol -and $_.account_key -eq $expected -and ($began-[long]$_.utc_ms) -le 600000 -and ([string]$_.reason).StartsWith('SIZE_AVAILABLE') })
        if($plans.Count -eq 0){throw 'OPEN cần một PLAN cùng -UnitCap, có SIZE_AVAILABLE, trong 10 phút gần nhất.'}
    }
}
$encoding=[Text.UnicodeEncoding]::new($false,$true)
$presetName='wave3_recovery65_cent10.set'
$ini=Join-Path $terminal 'recovery65_cent10.ini'
function Invoke-Cent10Terminal([string]$Script,[string]$Settings,[int]$Enable,[string]$Proxy){
    [IO.File]::WriteAllText((Join-Path $terminal ('MQL5\Presets\'+$presetName)),$Settings,$encoding)
    $config="[Common]`r`n$Proxy`r`n[Experts]`r`nEnabled=$Enable`r`nAllowLiveTrading=$Enable`r`nAllowDllImport=0`r`nProfile=0`r`nAccount=1`r`n[StartUp]`r`nScript=BotVang\$Script`r`nScriptParameters=$presetName`r`nSymbol=$Symbol`r`nPeriod=M5`r`n"
    [IO.File]::WriteAllText($ini,$config,$encoding)
    $process=Start-Process -FilePath $binary -ArgumentList '/portable',('/config:"'+$ini+'"') -WorkingDirectory $terminal -WindowStyle Hidden -PassThru
    $deadline=[DateTime]::UtcNow.AddMinutes(2)
    while(-not $process.HasExited -and [DateTime]::UtcNow -lt $deadline){Start-Sleep -Seconds 1;$process.Refresh()}
    if(-not $process.HasExited){throw "Terminal cent10 riêng không tự tắt, PID $($process.Id). Kiểm tra trước khi chạy tiếp."}
}
function Read-Evidence([string]$Path){
    if(-not (Test-Path -LiteralPath $Path)){throw "Không có tệp bằng chứng $([IO.Path]::GetFileName($Path)): script chưa chạy xong."}
    $d=Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json
    if([long]$d.utc_ms -lt $began-1000 -or $d.version -ne $version -or $d.source_hash -ne $candidate.source_hash){throw 'Bằng chứng cũ hoặc sai bản.'}
    if($expected -and $d.account_key -ne $expected){throw 'Bằng chứng thuộc tài khoản khác.'}
    if($proof -and $d.account_key -ne $proof.account_key){throw 'Bằng chứng khác tài khoản của preflight.'}
    return $d
}
function Get-LiveCaseSettings([string]$CaseAction,[string]$CaseLabel,[bool]$Permit,[int]$Cap){
    $side=if($TestSide -eq 'BUY'){1}else{-1}
    return "InpRoot=$Root`r`nInpSymbol=$Symbol`r`nInpAction=$CaseAction`r`nInpLabel=$CaseLabel`r`nInpSourceHash=$($candidate.source_hash)`r`nInpTestSide=$side`r`nInpPermitControlledOrders=$($Permit.ToString().ToLower())`r`nInpCloseTerminal=true`r`nInpRiskPercent=$riskPercent`r`nInpUnitCap=$Cap`r`n"
}
function Get-Masked($Value){ if($ShowMoney){return $Value} return '***' }
if($Action -eq 'PREFLIGHT'){
    # Budget PLAN first, LiveProbe last: the position snapshot in preflight.json must be the newest broker read,
    # because start-wave3-demo-cent10.ps1 stops the main MT5 right after it (no second terminal run in between).
    $budget=$null
    $budgetStatus='SKIPPED'
    if(-not $SkipBudget){
        # No order is possible here: Experts Enabled=0 and InpPermitControlledOrders=false.
        Invoke-Cent10Terminal 'Wave3DemoCent10LiveCase' (Get-LiveCaseSettings 'PLAN' $budgetLabel $false 0) 0 'ProxyEnable=0'
        $budgetPath=Join-Path $folder ($budgetLabel+'.json')
        # The script writes nothing when it stops before sizing (no quote, history wait): report, do not fail the preflight.
        if(Test-Path -LiteralPath $budgetPath){$budget=Read-Evidence $budgetPath}else{$budgetStatus='UNAVAILABLE_NO_OUTPUT'}
    }
    Invoke-Cent10Terminal 'Wave3DemoCent10LiveProbe' "InpOutput=$Root\$Label.json`r`nInpSymbol=$Symbol`r`nInpSourceHash=$($candidate.source_hash)`r`nInpCloseTerminal=true`r`n" 0 'ProxyEnable=0'
    $data=Read-Evidence $output
    if($data.account_demo -ne 1 -or $data.tester -ne 0 -or $data.other_experts -ne 0 -or $data.connected -ne 1 -or $data.snapshot_ok -ne 1){throw 'Preflight chưa đạt; không được đổi vị thế.'}
    if($budget -and $budget.account_key -ne $data.account_key){throw 'Ngân sách và ảnh chụp tài khoản thuộc hai tài khoản khác nhau.'}
    $view=[ordered]@{version=$data.version;action='PREFLIGHT';account_masked=$data.account_masked;account_key=$data.account_key;account_demo=$data.account_demo;connected=$data.connected;snapshot_ok=$data.snapshot_ok;market_open=$data.market_open;symbol=$data.symbol;all_positions=$data.all_positions;xau_positions=$data.xau_positions;xau_orders=$data.xau_orders;other_experts=$data.other_experts;volume_step=$data.volume_step;risk_percent=[double]$riskPercent;budget_status=$budgetStatus}
    if($budget){
        $riskBudget=[double]$budget.risk_budget
        $view.budget_status=$budget.reason
        $view.risk_budget=Get-Masked $riskBudget
        $view.balance=Get-Masked ($riskBudget*100/[double]$riskPercent)
        $view.loss_per_lot=$budget.loss_per_lot
        $view.one_step_affordable=($budget.passed -eq $true -and $riskBudget -gt 0 -and $riskBudget -ge [double]$budget.risk_at_minimum)
    }
    [pscustomobject]$view | ConvertTo-Json
    exit 0
}
$proxy=if($Action -eq 'OFFLINE'){"ProxyEnable=1`r`nProxyType=2`r`nProxyAddress=127.0.0.1:1"}else{'ProxyEnable=0'}
Invoke-Cent10Terminal 'Wave3DemoCent10LiveCase' (Get-LiveCaseSettings $Action $Label $ControlledOrders.IsPresent $UnitCap) ([int]$mutation) $proxy
$data=Read-Evidence $output
if(-not $data.passed){throw "Ca kiểm chưa đạt: $($data.reason)"}
if($Action -eq 'OPEN'){
    $step=[double]$proof.volume_step
    $units=[math]::Round([double]$data.volume/$step)
    if($step -le 0 -or [double]$data.volume -gt $UnitCap*$step+1e-9 -or ($data.whole -eq 1 -and $units -ne 1) -or ($data.whole -eq 0 -and $units -ne 2)){
        throw "LOT KHÔNG ĐÚNG GIỚI HẠN ($units bước, cap $UnitCap). Đóng ngay: -Action CLOSE -ControlledOrders -Label cleanup_now"
    }
}
$view=$data | Select-Object version,action,passed,reason,account_demo,symbol,connected,management,whole,status,unit_cap,target_attempts,synchronized,blocked,active,volume,entry,initial_sl,sl,partial_done,runner_volume,hit1_ms,hit2_ms,action_sequence,fault_blocked,state_restored,no_new_requests,risk_budget,loss_per_lot,risk_at_minimum
$view.risk_budget=Get-Masked $view.risk_budget
$view | ConvertTo-Json
