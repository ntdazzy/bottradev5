# Bật bản demo CENT10 (WAVE3-SETUP1-DEMO-5-CENT10 / EA 1.04, rủi ro 10% số dư) chỉ khi đủ bằng chứng kiểm thật.
# Tách riêng khỏi start-wave3-demo.ps1 (H50, giữ nguyên). Lưu UTF-8 có BOM để Windows PowerShell 5.1 đọc đúng chữ Việt.
#
# Chế độ:
#   -CheckOnly   Chỉ kiểm mã băm và biên nhận: cấu hình mẫu, mã nguồn trong repo, EX5 đã kiểm (terminal cent10),
#                EX5 H50 trong MT5 chính không đổi (chỉ đọc), biên nhận kiểm thật, cấu hình đã gắn tài khoản, bằng chứng.
#                Không ghi tệp nào, không nạp mt5-main.ps1, không chạm MT5 chính.
#   -PrepareOnly Kiểm như trên rồi CHỈ ghi preset/ini riêng vào local\wave3-cent10-65\deploy\.
#                Không ghi gì vào thư mục dữ liệu MT5 chính: preset MQL5\Presets\wave3_demo_auto_v5_cent10.set chỉ được
#                ghi ở chế độ triển khai, SAU KHI MT5 chính đã dừng, để chuẩn bị không bao giờ đổi thứ terminal đang chạy có thể nạp.
#   (mặc định)   Triển khai: kiểm như trên; PREFLIGHT bằng run-wave3-demo-recovery-cent10.ps1 (terminal riêng, không lệnh;
#                ảnh chụp vị thế là lần đọc sàn cuối cùng trước khi dừng);
#                từ chối nếu H50 còn lệnh/đang chờ lệnh, có lệnh chờ XAU, hoặc có vị thế XAU không phải của CENT10;
#                dừng MT5 chính; ĐỌC LẠI trạng thái H50 (đã ổn định sau OnDeinit): H50 vừa vào lệnh thì không mở CENT10
#                và báo chạy ngay bộ quay lại H50; chép EX5 CENT10 (tên mới, EX5 H50 không đụng) và preset;
#                mở lại MT5 chính với ini CENT10; chờ tối đa 60 giây (kiểm mỗi 5 giây) cho sức khỏe CENT10 OK.
#                Lỗi: dừng bản vừa mở và in cách quay lại H50 — TRỪ KHI bản CENT10 vừa mở đang chạy và đang giữ
#                lệnh XAU (active/pending): khi đó để MT5 chạy cho EA quản lệnh tiếp, báo lỗi và thoát mã khác 0.
#                Nếu đã phải dừng mà trạng thái CENT10 (đọc lại sau khi dừng) vẫn giữ lệnh: in cảnh báo và lệnh chạy lại.
#   (mặc định, CENT10 đang chạy) CENT10 khỏe: không làm gì. CENT10 đang giữ lệnh mà sức khỏe lỗi: KHÔNG dừng
#                MT5 chính (EA vẫn quản lệnh), in lỗi, thoát mã 3; chủ dự án kiểm tay rồi mới dùng -Restart.
#   -Restart     Triển khai lại kể cả khi CENT10 đang chạy.
# Đọc tệp sống (vòng 65e): EA thay demo_health.json / execution_state.json bằng ghi tạm + FileMove; Windows từ chối
# thay tệp khi CÓ BẤT KỲ handle nào đang mở nó (đo bằng Wave3DemoCent10ReplaceProbe: lỗi 5004, kể cả handle chia sẻ
# ReadWrite|Delete). Nên: đọc một lần thật nhanh (chép byte rồi đóng, sau đó mới phân tích), thử lại khi gặp lỗi chia sẻ;
# khi EA đang chạy chỉ đọc demo_health.json của nó (không mở execution_state.json); H50 (mã khóa, không thử lại khi
# ghi) chỉ đọc nhịp tim khi đang chạy; tệp trạng thái chỉ đọc sau khi MT5 chính đã dừng.
param([switch]$CheckOnly,[switch]$PrepareOnly,[switch]$Restart)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
if(([int]$CheckOnly.IsPresent+[int]$PrepareOnly.IsPresent+[int]$Restart.IsPresent) -gt 1){throw 'Chỉ chọn một trong -CheckOnly, -PrepareOnly, -Restart.'}
$version='WAVE3-SETUP1-DEMO-5-CENT10'
$repo=Split-Path $PSScriptRoot -Parent
$base=Join-Path $repo 'local\wave3-cent10-65'
$templatePath=Join-Path $repo 'lab\wave3_demo_auto_v5_cent10.json'
$readyPath=Join-Path $repo 'lab\wave3_demo_auto_v5_cent10_ready.json'
$buildPath=Join-Path $repo 'docs\research\65-wave3-cent10-build.json'
$isolatedEx5=Join-Path $base 'terminal\MQL5\Experts\BotVang\Wave3DemoCent10Executor.ex5'
$mainData=if($env:BOTVANG_MT5_DATA){$env:BOTVANG_MT5_DATA}else{Join-Path $env:APPDATA 'MetaQuotes\Terminal\D0E8209F77C8CF37AD8BF550E51FF075'}
$common=Join-Path $env:APPDATA 'MetaQuotes\Terminal\Common\Files'
$rollbackRunner=Join-Path $base 'rollback\run-h50-rollback.ps1'

function Get-Sha([string]$Path){ return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLower() }
# Live files are replaced by the EA (write tmp + FileMove). Windows refuses that replace while ANY handle is open on the
# target, even one shared ReadWrite|Delete (round-65e probe: MT5 error 5004), and the EA then turns unhealthy. So the bytes
# are copied in one short read and the file is closed before parsing; a sharing error (EA replacing it now) is retried.
function Read-LiveJson([string]$Path){
    $bytes=$null
    for($i=1;$i -le 10 -and $null -eq $bytes;$i++){
        try { $bytes=[IO.File]::ReadAllBytes($Path) } catch { if($i -ge 10){throw}; Start-Sleep -Milliseconds 50 }
    }
    $text=[Text.Encoding]::UTF8.GetString($bytes)
    if($text.Length -gt 0 -and $text[0] -eq [char]0xFEFF){$text=$text.Substring(1)}
    return ($text | ConvertFrom-Json)
}
# Heartbeat of a running EA: written less than 30 s ago and alive=1 (OnDeinit writes alive=0). $null otherwise.
# While an EA runs, its heartbeat (active, pending, account_key, position_id) is read instead of execution_state.json.
function Get-LiveHealth([string]$Folder){
    $path=Join-Path $Folder 'demo_health.json'
    if(-not (Test-Path -LiteralPath $path)){return $null}
    $h=Read-LiveJson $path
    $age=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()-[long]$h.utc_ms
    if($h.alive -eq 1 -and $age -ge 0 -and $age -le 30000){return $h}
    return $null
}
# A state or heartbeat that holds an XAU position or has saved a request (pending) before OrderSend.
function Test-Holds($View){ return ($null -ne $View) -and ([long]$View.active -ne 0 -or [long]$View.pending -ne 0) }
function Write-RollbackHelp {
    Write-Host 'Quay lại H50 (chỉ khi CENT10 không còn lệnh):'
    Write-Host "  powershell -NoProfile -ExecutionPolicy Bypass -File `"$rollbackRunner`" -CheckOnly"
    Write-Host "  powershell -NoProfile -ExecutionPolicy Bypass -File `"$rollbackRunner`""
    Write-Host '  Bộ này đọc scripts\start-wave3-demo.ps1 dạng UTF-8 rồi mới chạy. Không chạy thẳng tệp đó bằng PowerShell 5.1:'
    Write-Host '  tệp không có BOM nên chữ Việt bị đọc sai và báo lỗi cú pháp.'
}

# 1) Cấu hình mẫu, gắn với bản ghi build 65.
$build=Get-Content -Raw -LiteralPath $buildPath | ConvertFrom-Json
if($build.version -ne $version){throw 'Bản ghi build 65 không phải CENT10.'}
if((Get-Sha $templatePath) -ne $build.config_template.sha256){throw 'Cấu hình mẫu lab\wave3_demo_auto_v5_cent10.json đã đổi so với bản ghi build 65.'}
if((Get-Sha (Join-Path $base 'candidate-build.json')) -ne $build.candidate_build.sha256){throw 'candidate-build.json đã đổi so với bản ghi build 65.'}
$template=Get-Content -Raw -LiteralPath $templatePath | ConvertFrom-Json
$cfg=$template.config
if($cfg.version -ne $version -or $cfg.symbol -ne 'XAUUSDm' -or $cfg.period -ne 'M5' -or $cfg.mode -ne 'DEMO_AUTO' -or [double]$cfg.risk_percent -ne 10 -or [double]$cfg.max_risk_percent -ne 10 -or $cfg.max_baskets -ne 1 -or $cfg.max_per_day -ne 5 -or $cfg.management -ne 'H50_OR_WHOLE_1STEP' -or [double]$cfg.partial_fraction -ne 0.5 -or [double]$cfg.runner_fraction -ne 0.5 -or [double]$cfg.min_total_lot -ne 0.01 -or $cfg.folder -ne "Wave3/demo/$version" -or $cfg.expert -ne 'Experts/BotVang/Wave3DemoCent10Executor.ex5' -or $cfg.qualification -ne "Wave3/demo/$version/qualification.json"){throw 'Cấu hình mẫu không đúng bản CENT10 10%.'}
# 2) Mã nguồn trong repo và EX5 đã kiểm.
foreach($file in $template.source_files.PSObject.Properties){
    if((Get-Sha (Join-Path $repo $file.Name)) -ne $file.Value){throw "Mã đã đổi: $($file.Name)"}
}
if((Get-Sha $isolatedEx5) -ne $template.binary_sha256){throw 'EX5 CENT10 trong terminal riêng khác bản đã kiểm.'}
$h50Bundle=Get-Content -Raw -LiteralPath (Join-Path $repo 'lab\wave3_demo_auto_v4_h50.json') | ConvertFrom-Json
$h50Ex5=Join-Path $mainData 'MQL5\Experts\BotVang\Wave3DemoExecutor.ex5'
if((Get-Sha $h50Ex5) -ne $h50Bundle.binary_sha256){throw 'EX5 H50 trong MT5 chính đã đổi; dừng để kiểm tay.'}
# 3) Biên nhận kiểm thật trên demo.
$receiptPath=Join-Path $common $cfg.qualification.Replace('/','\')
if(-not (Test-Path -LiteralPath $receiptPath)){throw "Thiếu biên nhận kiểm thật trên demo (missing live qualification receipt): $receiptPath. Cần chạy các ca kiểm có kiểm soát rồi prepare-wave3-demo-enable-cent10.py."}
if(-not (Test-Path -LiteralPath $readyPath)){throw 'Thiếu cấu hình đã gắn tài khoản lab\wave3_demo_auto_v5_cent10_ready.json (do prepare-wave3-demo-enable-cent10.py tạo).'}
$ready=Get-Content -Raw -LiteralPath $readyPath | ConvertFrom-Json
$key=[string]$ready.config.account_key
if($key -notmatch '\A[0-9a-f]{64}\z'){throw 'Cấu hình đã gắn chưa có account_key hợp lệ.'}
foreach($p in $cfg.PSObject.Properties){
    if($p.Name -ne 'account_key' -and [string]$ready.config.($p.Name) -ne [string]$p.Value){throw "Cấu hình đã gắn khác mẫu ở $($p.Name)."}
}
if(@($ready.config.PSObject.Properties).Count -ne @($cfg.PSObject.Properties).Count){throw 'Cấu hình đã gắn có trường lạ.'}
foreach($file in $template.source_files.PSObject.Properties){ if($ready.source_files.($file.Name) -ne $file.Value){throw 'Danh sách mã của cấu hình đã gắn khác mẫu.'} }
if($ready.binary_sha256 -ne $template.binary_sha256 -or $ready.template_sha256 -ne (Get-Sha $templatePath) -or $ready.receipt_sha256 -ne (Get-Sha $receiptPath)){throw 'Cấu hình đã gắn không khớp mẫu/EX5/biên nhận.'}
$configHash=(& python -B -X utf8 -c "import json,hashlib,sys;d=json.load(open(sys.argv[1],encoding='utf-8-sig'));print(hashlib.sha256(json.dumps(d['config'],sort_keys=True,separators=(',',':')).encode()).hexdigest())" $readyPath | Out-String).Trim()
if($LASTEXITCODE -ne 0 -or $configHash -ne $ready.config_hash){throw 'config_hash không khớp nội dung cấu hình đã gắn.'}
$receipt=Get-Content -Raw -LiteralPath $receiptPath | ConvertFrom-Json
if($receipt.passed -ne $true -or $receipt.version -ne $version -or $receipt.dataset_kind -ne 'LIVE_DEMO_TEST' -or $receipt.account_key -ne $key -or $receipt.source_hash -ne $cfg.source_hash -or $receipt.symbol -ne 'BTCUSDm' -or $receipt.target_symbol -ne 'XAUUSDm' -or $receipt.user_authorized_btc_mechanical_test -ne $true -or [double]$receipt.risk_percent -ne 10){throw 'Biên nhận kiểm thật không khớp bản/tài khoản/nguồn.'}
foreach($case in @('restart_A','restart_B','restart_C','restart_D','restart_W','whole_target','reconnect','missing_local','missing_broker','volume_mismatch','sl_mismatch','real_guard')){
    if($receipt.$case -ne $true){throw "Ca kiểm chưa đạt: $case"}
}
foreach($proof in $receipt.evidence_sha256.PSObject.Properties){
    if((Get-Sha (Join-Path $receipt.evidence_root $proof.Name.Replace('/','\'))) -ne $proof.Value){throw "Bằng chứng đã đổi: $($proof.Name)"}
}
if($CheckOnly){Write-Host 'Đủ điều kiện về mã, EX5, cấu hình và biên nhận. Chỉ kiểm: không ghi tệp nào, không chạm MT5 chính.';exit 0}

# 4) Preset và ini riêng (chỉ trong local\wave3-cent10-65\deploy).
$deployDir=Join-Path $base 'deploy'
New-Item -ItemType Directory -Force -Path $deployDir | Out-Null
$utf16=New-Object Text.UnicodeEncoding($false,$true)
$presetName='wave3_demo_auto_v5_cent10.set'
$presetText=(@('ExecutionMode=1','RiskPercent=10.0','MaxConcurrentBasket=1','MaxNewBasketPerDay=5',
    ('InpFolder='+$cfg.folder.Replace('/','\')),('InpSeed='+$cfg.seed.Replace('/','\')),('InpSourceHash='+$cfg.source_hash),
    ('InpConfigHash='+$ready.config_hash),('InpQualification='+$cfg.qualification.Replace('/','\'))) -join "`r`n")+"`r`n"
# Same profile as H50: its saved charts hold no EA (StartUp experts are not saved); checked again after the stop.
$iniText=(@('[Common]','ProxyEnable=0','[Charts]','ProfileLast=Wave3Demo53Controlled','[Experts]','Enabled=1','AllowLiveTrading=1','AllowDllImport=0','Profile=1','Account=1',
    '[StartUp]','Expert=BotVang\Wave3DemoCent10Executor',"ExpertParameters=$presetName",'Symbol=XAUUSDm','Period=M5') -join "`r`n")+"`r`n"
$presetCopy=Join-Path $deployDir $presetName
$iniPath=Join-Path $deployDir 'demo-auto-cent10.ini'
[IO.File]::WriteAllText($presetCopy,$presetText,$utf16)
[IO.File]::WriteAllText($iniPath,$iniText,$utf16)
if($PrepareOnly){Write-Host "Đã chuẩn bị preset/ini trong $deployDir; chưa ghi gì vào MT5 chính, chưa bật.";exit 0}

# 5) Triển khai.
. (Join-Path $PSScriptRoot 'mt5-main.ps1')
if($Mt5Data -ne $mainData){throw 'Thư mục dữ liệu MT5 chính không thống nhất.'}
$cent10Folder=Join-Path $common $cfg.folder.Replace('/','\')
$h50Folder=Join-Path $common 'Wave3\demo\WAVE3-SETUP1-DEMO-4-H50'
$cent10Meta=Join-Path $cent10Folder 'demo_metadata.json'
$cent10StatePath=Join-Path $cent10Folder 'broker\execution_state.json'
$checker=Join-Path $PSScriptRoot 'check-wave3-demo-health-cent10.py'
# CENT10 saves its request (pending) before OrderSend: active=0 and pending=0 means it holds and sends nothing.
# A running CENT10 is read through its heartbeat; its state file only when it is not running (stable after OnDeinit).
function Get-Cent10View {
    $live=Get-LiveHealth $cent10Folder
    if($live){
        if($live.version -ne $version){throw 'Nhịp tim CENT10 sai bản; dừng để kiểm tay.'}
        return $live
    }
    if(-not (Test-Path -LiteralPath $cent10StatePath)){return $null}
    $s=Read-LiveJson $cent10StatePath
    if($s.version -ne $version -or $s.complete -ne $true){throw 'Không đọc được trạng thái CENT10 (sai bản hoặc tệp chưa đủ); dừng để kiểm tay.'}
    return $s
}
function Write-Cent10HoldsHelp {
    Write-Host 'CHÚ Ý: CENT10 đang giữ lệnh XAU (hoặc đã lưu lệnh định gửi) mà MT5 chính đã tắt: không ai chốt +2R, không ai đóng theo 24 giờ; chỉ còn dừng lỗ nằm ở sàn.'
    Write-Host 'Không quay lại H50 khi CENT10 còn lệnh. Chạy NGAY lại bộ bật CENT10: nó chỉ nhận đúng vị thế CENT10 đã lưu và để MT5 chạy khi CENT10 giữ lệnh.'
    Write-Host "  powershell -NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    Write-Host "Sau đó kiểm sức khỏe: python -B -X utf8 `"$checker`""
}
# 5a) CENT10 đang chạy: khỏe thì thôi; đang giữ lệnh mà sức khỏe lỗi thì KHÔNG dừng MT5 chính (EA vẫn quản lệnh).
$cent10Live=$null
if(Get-MainTerminal){$cent10Live=Get-LiveHealth $cent10Folder}
if(-not $Restart -and $cent10Live){
    $meta=Read-LiveJson $cent10Meta
    if($meta.version -ne $version -or $meta.source_hash -ne $cfg.source_hash -or $meta.config_hash -ne $ready.config_hash){throw 'Bản đang chạy khác nguồn hoặc cấu hình đã kiểm.'}
    & python -B -X utf8 $checker --root $cent10Folder
    if($LASTEXITCODE -eq 0){Write-Host 'CENT10 đúng bản đang chạy; không gắn thêm hoặc khởi động lại.';exit 0}
    if(Test-Holds $cent10Live){
        Write-Host 'CENT10 đang chạy và đang giữ lệnh XAU (hoặc đang gửi lệnh) nhưng sức khỏe chưa OK (lỗi ở trên).'
        Write-Host 'KHÔNG dừng MT5 chính: EA vẫn quản lệnh (dừng lỗ ở sàn, chốt +2R, đóng theo 24 giờ). Dừng lúc này sẽ để lệnh không ai quản.'
        Write-Host 'Kiểm tay trên MT5 chính và bằng bộ theo dõi; chỉ khi chủ dự án muốn khởi động lại thì chạy lại với -Restart.'
        exit 3
    }
}
$h50StatePath=Join-Path $h50Folder 'broker\execution_state.json'
# H50 saves its request (pending) before OrderSend: active=0 and pending=0 means H50 holds and sends nothing.
# While H50 runs only its heartbeat is read: H50 is hash-locked and does not retry its own file replace, so its
# execution_state.json is opened only after the stop (then it is final).
function Test-H50Flat {
    $live=Get-LiveHealth $h50Folder
    if($live){
        if($live.version -ne 'WAVE3-SETUP1-DEMO-4-H50'){throw 'Nhịp tim H50 sai bản; dừng để kiểm tay.'}
        return -not (Test-Holds $live)
    }
    if(-not (Test-Path -LiteralPath $h50StatePath)){return $true}
    $s=Read-LiveJson $h50StatePath
    if($s.version -ne 'WAVE3-SETUP1-DEMO-4-H50' -or $s.complete -ne $true){throw 'Không đọc được trạng thái H50 (sai bản hoặc tệp chưa đủ); dừng để kiểm tay.'}
    return -not (Test-Holds $s)
}
if(-not (Test-H50Flat)){throw 'H50 đang giữ lệnh hoặc đang chờ lệnh; đợi H50 không còn lệnh rồi mới đổi sang CENT10.'}
# Read the actual account and all positions again from the isolated cent10 terminal (trading OFF there).
$probeRoot='Wave3\demo_live_tests\enable65_'+[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
& (Join-Path $PSScriptRoot 'run-wave3-demo-recovery-cent10.ps1') -Action PREFLIGHT -Symbol XAUUSDm -Root $probeRoot -AccountKey $key
$probe=Get-Content -Raw -LiteralPath (Join-Path $common "$probeRoot\preflight.json") | ConvertFrom-Json
if($probe.connected -ne 1 -or $probe.snapshot_ok -ne 1 -or $probe.account_demo -ne 1 -or $probe.account_key -ne $key -or $probe.xau_orders -ne 0 -or $probe.other_experts -ne 0){throw 'Tài khoản, kết nối hoặc lệnh chờ XAU chưa đủ điều kiện bật.'}
$hasDataset=Test-Path -LiteralPath $cent10Meta
if(-not $hasDataset -and $probe.all_positions -ne 0){throw 'Lần bật CENT10 đầu tiên cần tài khoản không có vị thế nào.'}
if($probe.xau_positions -gt 0){
    # The only XAU position accepted is the one CENT10 itself saved (same position id); H50 shares magic 520301.
    $saved=if($hasDataset){Get-Cent10View}else{$null}
    if(-not $saved -or $saved.account_key -ne $key -or $saved.active -ne 1 -or $probe.xau_positions -ne 1 -or $probe.owned_positions -ne 1 -or $probe.position_id -ne $saved.position_id){
        throw 'Có vị thế XAU không phải của CENT10 (có thể của H50 hoặc người dùng); không bật CENT10, không tự nhận vị thế.'
    }
}
$budgetPath=Join-Path $common "$probeRoot\preflight_budget.json"
if(Test-Path -LiteralPath $budgetPath){
    $budget=Get-Content -Raw -LiteralPath $budgetPath | ConvertFrom-Json
    if($budget.passed -eq $true -and [double]$budget.risk_budget -lt [double]$budget.risk_at_minimum){Write-Warning 'Với dừng lỗ cấu trúc hiện tại, 10% số dư chưa đủ cho 0,01 lot: CENT10 sẽ bỏ các tín hiệu có dừng lỗ xa (LOT_BELOW_ONE_STEP).'}
}
$profileDir=Join-Path $mainData 'MQL5\Profiles\Charts\Wave3Demo53Controlled'
function Get-ProfileExperts { @(Get-ChildItem -LiteralPath $profileDir -Filter '*.chr' -ErrorAction SilentlyContinue | Where-Object { [IO.File]::ReadAllText($_.FullName,[Text.Encoding]::Unicode) -match '(?m)^<expert>' }) }
if((Get-ProfileExperts).Count -gt 0){throw 'Hồ sơ biểu đồ Wave3Demo53Controlled đang lưu EA gắn sẵn; không mở để tránh chạy chung H50 và CENT10.'}
$target=Join-Path $mainData 'MQL5\Experts\BotVang\Wave3DemoCent10Executor.ex5'
if((Test-Path -LiteralPath $target) -and (Get-Sha $target) -ne $template.binary_sha256){throw 'MT5 chính đã có Wave3DemoCent10Executor.ex5 khác bản đã kiểm; kiểm tay, không ghi đè.'}
$stopped=$false
$activated=$false
$h50Holds=$false
$h50Started=$false
$launchedView=$null
try {
    [void](Stop-MainTerminal)
    $stopped=$true
    # The checks and the PREFLIGHT above ran while H50 could still trade. H50 has now finished OnDeinit,
    # so its saved state is final: read it again before anything is copied or launched.
    if(-not (Test-H50Flat)){
        $h50Holds=$true
        throw 'H50 vừa vào lệnh hoặc đang chờ lệnh trong lúc chuẩn bị (sau lần kiểm trước). Không mở CENT10.'
    }
    if((Get-ProfileExperts).Count -gt 0){throw 'Sau khi dừng, hồ sơ biểu đồ lưu EA gắn sẵn; không mở CENT10 để tránh chạy chung với H50.'}
    if(-not (Test-Path -LiteralPath $target)){Copy-Item -LiteralPath $isolatedEx5 -Destination $target}
    if((Get-Sha $target) -ne $template.binary_sha256){throw 'EX5 CENT10 chép vào MT5 chính sai mã băm.'}
    if((Get-Sha $h50Ex5) -ne $h50Bundle.binary_sha256){throw 'EX5 H50 bị đổi; dừng.'}
    [IO.File]::WriteAllText((Join-Path $mainData "MQL5\Presets\$presetName"),$presetText,$utf16)
    $launched=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
    Start-Process -FilePath $Mt5Terminal -ArgumentList "/config:`"$iniPath`"" -WindowStyle Hidden | Out-Null
    # Every 5 s for 60 s: each poll reads the two heartbeats once (short reads, never a state file).
    for($i=0;$i -lt 12 -and -not $activated;$i++){
        Start-Sleep -Seconds 5
        $h50Now=$null;$health=$null
        # Any H50 heartbeat written after this launch (alive or not) means H50 started in the main MT5 too.
        $h50Path=Join-Path $h50Folder 'demo_health.json'
        try { if(Test-Path -LiteralPath $h50Path){$h50Now=Read-LiveJson $h50Path} } catch { }
        if($h50Now -and [long]$h50Now.utc_ms -ge $launched+1000){$h50Started=$true;throw 'H50 cũng vừa chạy trong MT5 chính; dừng để không chạy chung.'}
        try { $health=Get-LiveHealth $cent10Folder } catch { continue }
        if(-not $health -or [long]$health.utc_ms -lt $launched-1000){continue}
        $launchedView=$health
        if($health.demo_auto_enabled -eq 1 -and $health.synchronized -eq 1 -and $health.blocked -eq 0){
            & python -B -X utf8 $checker --root $cent10Folder --json-out (Join-Path $deployDir 'enabled-health.json')
            if($LASTEXITCODE -eq 0){$activated=$true}
        }
    }
    if(-not $activated){throw 'Chưa xác nhận CENT10 khỏe trong 60 giây.'}
    Write-Host 'DEMO_AUTO CENT10 đã bật: tài khoản demo, XAUUSDm/M5, rủi ro 10% số dư, lot 0,01 đóng hết ở +2R.'
} finally {
    if($stopped -and -not $activated){
        # The CENT10 just launched holds (or is sending) an XAU order: stopping it would leave that order with only its
        # broker stop (no +2R close, no 24 h timeout). Keep it running and report, unless H50 also started.
        if($launchedView -and -not $h50Started -and (Test-Holds $launchedView)){
            Write-Host 'CENT10 vừa mở đang chạy và đang giữ lệnh XAU, nhưng chưa xác nhận khỏe trong 60 giây.'
            Write-Host 'KHÔNG dừng MT5 chính: EA tiếp tục quản lệnh (chốt +2R, đóng theo 24 giờ, dừng lỗ ở sàn). Lỗi sức khỏe hiện tại:'
            & python -B -X utf8 $checker --root $cent10Folder --json-out (Join-Path $deployDir 'enabled-health.json')
            Write-Host 'Kiểm tay trên MT5 chính. Không chạy bộ quay lại H50 khi CENT10 còn lệnh.'
        }else{
            [void](Stop-MainTerminal)
            Write-Host 'Đã dừng MT5 chính (bản CENT10 chưa xác nhận). Dữ liệu H50/CENT10 được giữ nguyên.'
            if($h50Holds){
                Write-Host 'CHÚ Ý: H50 đang giữ lệnh mà MT5 chính đã tắt, nên không ai quản lệnh đó (dừng lỗ vẫn nằm ở sàn).'
                Write-Host 'Chạy NGAY bộ quay lại H50 bên dưới (không cần thêm công tắc) để H50 tiếp tục quản lệnh.'
            }
            # CENT10 has stopped too: its saved state is final now.
            $cent10After=$null
            try { $cent10After=Get-Cent10View } catch { Write-Host "Không đọc được trạng thái CENT10 sau khi dừng: $($_.Exception.Message)" }
            if(Test-Holds $cent10After){Write-Cent10HoldsHelp}else{Write-RollbackHelp}
        }
    }
}
