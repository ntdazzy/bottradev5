# Generate native Pine checks from the exact methods in the indicator.
# No MT5 calls, no trading and no source modification.
param(
    [string]$OutFile = 'local/msnr-indicator-20261006/BotVang_MSNR_Check.pine',
    [string]$FixtureCsv = ''
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$source = Join-Path $repo 'docs/pine/BotVang_MSNR_Zones.pine'
$code = Get-Content -Raw -LiteralPath $source -Encoding UTF8
$typeStart = $code.IndexOf('type Zone')
$typeEnd = $code.IndexOf('varip array<Zone> zones')
$methodStart = $code.IndexOf('method observeClosed')
$methodEnd = $code.IndexOf('f_tf(string tf)')
if ($typeStart -lt 0 -or $typeEnd -le $typeStart -or $methodStart -lt 0 -or $methodEnd -le $methodStart) { throw 'Cannot find exact source sections.' }
$types = $code.Substring($typeStart, $typeEnd - $typeStart)
$methods = $code.Substring($methodStart, $methodEnd - $methodStart)
$packetReturn = [regex]::Match($code, '(?m)^    \[time_close\[1\].*\]$').Value
if (-not $packetReturn) { throw 'Missing closed source packet.' }
$packetText = $packetReturn.Trim()
$fields = $packetText.Substring(1, $packetText.Length - 2).Split(',')
if ($fields.Count -ne 14) { throw 'Unexpected source packet size.' }
foreach ($field in $fields) { if ($field.Trim() -notmatch '\[[12]\]$') { throw "Unshifted source field: $field" } }
if ([regex]::Matches($code, 'request.security\(').Count -ne 5) { throw 'Expected three normal data paths and two one-time context seeds.' }
if ($code -match 'strategy\.(entry|order|exit)|offset\s*=\s*-') { throw 'Unexpected order path or backdated signal.' }
$beforePath = Join-Path $repo 'local/msnr-indicator-20261006/before-visual-v2.pine'
if (Test-Path -LiteralPath $beforePath) {
    $beforeCode = (Get-Content -Raw -LiteralPath $beforePath -Encoding UTF8).Replace("`r`n","`n")
    $afterCode = $code.Replace("`r`n","`n")
    foreach ($bounds in ,@('// Counters use CLOSED chart bars','[k0, o0')) {
        $old = $beforeCode.Substring($beforeCode.IndexOf($bounds[0]),$beforeCode.IndexOf($bounds[1])-$beforeCode.IndexOf($bounds[0]))
        $new = $afterCode.Substring($afterCode.IndexOf($bounds[0]),$afterCode.IndexOf($bounds[1])-$afterCode.IndexOf($bounds[0]))
        if ($old -cne $new) { throw "Decision block changed: $($bounds[0])" }
    }
    $oldPacket = $beforeCode.Substring($beforeCode.IndexOf('f_packet() =>'),$beforeCode.IndexOf('f_add(string kind')-$beforeCode.IndexOf('f_packet() =>')).Trim()
    $newPacket = $afterCode.Substring($afterCode.IndexOf('f_packet() =>'),$afterCode.IndexOf('// Bounded source history')-$afterCode.IndexOf('f_packet() =>')).Trim()
    if ($oldPacket -cne $newPacket) { throw 'Normal source packet changed.' }
    foreach ($name in @('observeClosed','observePrice','observeBreak','f_fib')) {
        $pattern = '(?ms)^(?:method )?' + $name + '\([^\n]*\) =>\n.*?(?=^[A-Za-z_/]|\z)'
        $old = [regex]::Match($beforeCode,$pattern).Value.Trim()
        $new = [regex]::Match($afterCode,$pattern).Value.Trim()
        if (-not $old -or $old -cne $new) { throw "Decision method changed: $name" }
    }
    'UNCHANGED_CALCULATIONS PASS: normal packet, closed counters and reaction mechanics; unknown-count safety intentionally added'
}
$suite = @'
//@version=6
indicator("BotVang - native mechanics checks", overlay=true)
'@ + "`n" + $types + "`n" + $methods + @'

f_check(bool result, string name) =>
    if not result
        runtime.error("FAIL: " + name)
    1

var int passed = 0
if barstate.isfirst
    Zone z = Zone.new("buy", "A/V", "5", 1, 100.0, 101.0, 2.0, 0, 0)
    z.observeClosed(100.8, 100.2, 100.6, 0.5)
    passed += f_check(z.touches == 0, "creation is not a retest")
    z.observeClosed(104.0, 102.0, 103.0, 0.5)
    passed += f_check(z.armed, "arm after departure")
    z.observeClosed(103.0, 100.5, 102.0, 0.5)
    passed += f_check(z.touches == 1 and z.visiting, "first visit")
    z.observeClosed(103.5, 100.4, 102.5, 0.5)
    passed += f_check(z.touches == 1, "adjacent touch bars count once")
    z.observeClosed(104.0, 101.2, 101.4, 0.5)
    passed += f_check(z.visiting and not z.armed, "small move does not rearm")
    z.observeClosed(105.0, 102.0, 104.0, 0.5)
    passed += f_check(z.armed and not z.visiting, "separate departure ends visit")
    z.observeClosed(107.0, 104.0, 106.0, 0.5)
    passed += f_check(math.abs(z.excursion - 2.5) < 0.000001, "keep measuring after departure")
    z.observeClosed(104.0, 100.8, 102.8, 0.5)
    passed += f_check(z.touches == 2 and math.abs(z.lastBounce - 2.5) < 0.000001, "second visit stores first bounce")
    z.observeClosed(104.0, 102.0, 103.0, 0.5)
    z.observeClosed(102.0, 100.6, 101.5, 0.5)
    passed += f_check(z.touches == 3 and z.lastBounce < z.priorBounce, "weaker completed bounce")

    Zone s = Zone.new("sell", "A/V", "5", -1, 100.0, 101.0, 2.0, 0, 0)
    s.observeClosed(99.0, 97.0, 98.0, 0.5)
    s.observeClosed(100.6, 97.0, 99.0, 0.5)
    passed += f_check(s.touches == 1 and s.visiting, "sell visit mirror")
    s.observeClosed(100.5, 98.0, 99.0, 0.5)
    passed += f_check(s.touches == 1, "sell adjacent bars count once")

    Zone live = Zone.new("live", "A/V", "5", 1, 100.0, 101.0, 2.0, 0, 0)
    passed += f_check(not live.observePrice(102.0, 1.0), "no observed touch no probe")
    passed += f_check(not live.observePrice(100.8, 1.0), "touch alone no probe")
    passed += f_check(not live.observePrice(100.3, 1.0), "deeper price alone no probe")
    passed += f_check(not live.observePrice(101.1, 1.0), "insufficient rebound")
    passed += f_check(live.observePrice(101.4, 1.0), "observed rebound probe")
    live.liveFired := true
    passed += f_check(not live.observePrice(102.0, 1.0), "same visit no duplicate")
    live.observeClosed(105.0, 102.0, 104.0, 0.5)
    passed += f_check(not live.liveFired and not live.liveTouched, "new visit resets probe lock")
    passed += f_check(not live.observePrice(103.0, 1.0), "reset needs a new touch")

    Zone gap = Zone.new("gap", "A/V", "5", 1, 100.0, 101.0, 2.0, 0, 0)
    gap.observePrice(99.0, 1.0)
    passed += f_check(not gap.observePrice(102.0, 1.0), "unobserved gap crossing not invented")
    Zone shortLive = Zone.new("short", "A/V", "5", -1, 100.0, 101.0, 2.0, 0, 0)
    shortLive.observePrice(100.7, 1.0)
    passed += f_check(shortLive.observePrice(99.5, 1.0), "sell rebound mirror")

    passed += f_check(math.abs(f_fib(80.0, 100.0, 1, 0.62) - 87.6) < 0.000001, "bull OTE 62")
    passed += f_check(math.abs(f_fib(80.0, 100.0, 1, 0.79) - 84.2) < 0.000001, "bull OTE 79")
    passed += f_check(math.abs(f_fib(80.0, 100.0, -1, 0.62) - 92.4) < 0.000001, "bear OTE 62")
    passed += f_check(math.abs(f_fib(80.0, 100.0, -1, 0.79) - 95.8) < 0.000001, "bear OTE 79")
    passed += f_check(f_fib(80.0, 100.0, 1, 0.0) == 100.0 and f_fib(80.0, 100.0, 1, 1.0) == 80.0, "bull anchors")
    passed += f_check(f_fib(80.0, 100.0, -1, 0.0) == 80.0 and f_fib(80.0, 100.0, -1, 1.0) == 100.0, "bear anchors")

    BreakTracker bt = BreakTracker.new()
    bt.observeBreak(110.0, na, 105.0)
    bt.observeBreak(na, 100.0, 105.0)
    passed += f_check(bt.observeBreak(na, na, 111.0) == 1, "first up break")
    passed += f_check(bt.observeBreak(na, na, 112.0) == 0, "same high no duplicate")
    passed += f_check(bt.observeBreak(na, na, 99.0) == -2, "opposite break is CHoCH")
    bt.observeBreak(na, 95.0, 97.0)
    passed += f_check(bt.observeBreak(na, na, 94.0) == -1, "same direction is BOS")

    Zone capProbe = Zone.new("cap", "A/V", "5", 1, 100.0, 101.0, 2.0, 0, 0)
    passed += f_check(capProbe.probeAllowed(), "first visit allowed")
    capProbe.touches := 2
    passed += f_check(capProbe.probeAllowed(), "third upcoming visit allowed")
    capProbe.touches := 3
    capProbe.visiting := true
    passed += f_check(capProbe.probeAllowed(), "third ongoing visit allowed")
    capProbe.visiting := false
    passed += f_check(not capProbe.probeAllowed(), "fourth upcoming visit blocked")
    capProbe.touches := 4
    capProbe.visiting := true
    passed += f_check(not capProbe.probeAllowed(), "fourth ongoing visit blocked")

    Zone inherited = Zone.new("inherited", "A/V", "5", 1, 100.0, 101.0, 2.0, 0, 0)
    inherited.touches := 2
    inherited.observeClosed(104,102,103,0.5)
    passed += f_check(inherited.excursion==0 and inherited.roleTouches==0,"inherited count does not invent role bounce")
    inherited.observeClosed(103,100.5,102,0.5)
    passed += f_check(inherited.touches==3 and inherited.roleTouches==1,"first new-role touch keeps total count")
    passed += f_check(na(inherited.lastBounce) and na(inherited.priorBounce),"no comparison against opposite role")
    inherited.observeClosed(105,102,104,0.5)
    inherited.observeClosed(103,100.5,102,0.5)
    passed += f_check(inherited.touches==4 and inherited.roleTouches==2 and math.abs(inherited.lastBounce-1.5)<0.000001,"new-role bounce measured separately")
    passed += f_check(not inherited.probeAllowed(),"inherited fourth total touch blocked")
    Zone unknown = Zone.new("unknown", "A/V", "240", 1, 100, 101, 2, 0, 0)
    unknown.countKnown := false
    passed += f_check(not unknown.probeAllowed(), "unknown count never receives a fresh three-visit budget")
    unknown.visiting := true
    passed += f_check(not unknown.probeAllowed(), "unknown ongoing visit still cannot probe")
    passed += f_check(unknown.viewAllowed(102) and str.contains(f_count(unknown),"?"), "unknown region visible with explicit unknown count")

var table result = table.new(position.middle_center, 1, 2, bgcolor=color.white)
if barstate.islast
    table.cell(result, 0, 0, "BOTVANG: " + str.tostring(passed) + " / 44 PASS", text_color=color.green, text_size=size.large)
    table.cell(result, 0, 1, "Actual Pine methods; synthetic cases. Not profit evidence.", text_color=color.black)
plot(passed, "Passed", display=display.data_window)
'@
$destination = [IO.Path]::GetFullPath((Join-Path $repo $OutFile))
$allowed = [IO.Path]::GetFullPath((Join-Path $repo 'local')) + [IO.Path]::DirectorySeparatorChar
if (-not $destination.StartsWith($allowed, [StringComparison]::OrdinalIgnoreCase)) { throw 'Output must stay under repo/local.' }
[IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($destination)) | Out-Null
[IO.File]::WriteAllText($destination, $suite, [Text.UTF8Encoding]::new($false))
$hash = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash
"SOURCE_SHA256 $hash"
"STATIC_CONTRACT PASS: 14 shifted normal fields, 3 normal requests + 2 one-time seeds, no order/backdate path"
"NATIVE_SUITE $destination"
"Native cases NOT RUN by this script. Compile and read the result in TradingView."

$flowStart = $code.IndexOf('f_add(string kind')
$flowEnd = $code.IndexOf('// Counters use CLOSED chart bars')
$flow = $code.Substring($flowStart, $flowEnd-$flowStart)
$ledger = "//@version=6`nindicator(`"BotVang - zone lifecycle checks`", overlay=true, calc_bars_count=20)`n" + $types + @'
varip array<Zone> zones = array.new<Zone>()
varip array<int> seen = array.new<int>(3,0)
varip array<float> fibValues = array.new<float>(3,na)
int keepPerFamily = 8
int lifeBars = 300
float leaveAtr = 0.5
float bandAtr = 0.05
bool useGap = true
bool useDoji = true
bool useFvg = true
bool useOte = true
float oteFrom = 0.62
float oteTo = 0.79

'@ + $methods + $flow + @'
f_verify(bool result, string name) =>
    if not result
        runtime.error("FAIL: " + name)
    1
varip int stage = -1
varip int checked = 0
if barstate.isnew
    stage += 1
    if stage == 0
        bool changed = f_ingest(0,"5",time,time[1],102,2,1,100,0,0,0,na,na,0,na,na)
        checked += f_verify(changed and array.size(zones)==1,"source received and one A/V created")
        Zone first = array.get(zones,0)
        checked += f_verify(first.kind=="A/V" and first.side==1,"A/V side")
        checked += f_verify(math.abs(first.lo-99.9)<0.000001 and math.abs(first.hi-100.1)<0.000001,"A/V band")
        checked += f_verify(first.known==time,"actual reception time")
        bool duplicate = f_ingest(0,"5",time,time[1],102,2,1,100,0,0,0,na,na,0,na,na)
        checked += f_verify(not duplicate and array.size(zones)==1,"same source close no duplicate")
        first.touches := 2
        first.roleTouches := 2
    if stage == 1
        f_ingest(0,"5",time,time[1],98,2,0,0,0,0,0,na,na,0,na,na)
        checked += f_verify(array.get(zones,0).status==1,"support ends on closed-source break")
        checked += f_verify(array.size(zones)==2,"one flip only")
        Zone flipped = array.get(zones,1)
        checked += f_verify(flipped.kind!="A/V" and flipped.side==-1,"flip becomes resistance")
        checked += f_verify(flipped.lo==array.get(zones,0).lo and flipped.hi==array.get(zones,0).hi,"flip preserves original bounds")
        checked += f_verify(flipped.known==time and flipped.ended==na,"flip is a new active region")
        checked += f_verify(flipped.touches==2 and flipped.roleTouches==0,"flip keeps total count not opposite-role bounce")
    if stage == 2
        f_ingest(0,"5",time,time[1],102,2,0,0,0,0,0,na,na,0,na,na)
        checked += f_verify(array.get(zones,1).status==1,"flip can end")
        checked += f_verify(array.size(zones)==2,"broken flip is not flipped again")
    if stage == 3
        f_ingest(0,"5",time,time[1],90,2,0,0,0,0,0,na,na,1,80,100)
        checked += f_verify(array.size(zones)==3,"valid OTE created")
        Zone ote = array.get(zones,2)
        checked += f_verify(ote.kind=="OTE" and math.abs(ote.lo-84.2)<0.000001 and math.abs(ote.hi-87.6)<0.000001,"OTE bounds")
    if stage == 4
        f_ingest(0,"5",time,time[1],100,2,0,0,0,0,0,na,na,1,90,110)
        checked += f_verify(array.get(zones,2).status==2,"old OTE ends when leg changes")
        checked += f_verify(array.size(zones)==4 and array.get(zones,3).known==time,"new OTE is not backdated")
        checked += f_verify(math.abs(array.get(zones,2).lo-84.2)<0.000001,"old OTE not reanchored")
    if stage == 5
        f_ingest(0,"5",time,time[1],83,2,0,0,0,0,0,na,na,1,80,100)
        checked += f_verify(array.size(zones)==4,"already crossed OTE rejected")
        checked += f_verify(array.get(zones,3).status==1,"prior OTE closes on break")
    if stage == 6
        for j=0 to 8
            f_add("CAP","5",1,100+j,101+j,2,time-j*300000)
        int count=0
        bool oldest=false
        for z in zones
            if z.kind=="CAP"
                count += 1
                oldest := oldest or z.lo==100
        checked += f_verify(count==9,"all active regions retained beyond display/history cap")
        checked += f_verify(oldest,"active untouched oldest is not evicted")
    if stage == 7
        lifeBars := 0
        f_ingest(0,"5",time,time[1],1000,2,0,0,0,0,0,na,na,0,na,na)
        int expired=0
        for z in zones
            if z.kind=="CAP" and z.status==3
                expired += 1
        checked += f_verify(expired==8,"source age expiration")
    if stage == 8
        int before=array.size(zones)
        bool future=f_ingest(1,"60",time+300000,time,100,2,1,100,0,0,0,na,na,0,na,na)
        checked += f_verify(not future and array.size(zones)==before,"future source packet ignored")
    if stage == 9
        int before=array.size(zones)
        f_ingest(1,"60",time,time[1],112,2,2,110,1,109,1,108,109,0,na,na)
        checked += f_verify(array.size(zones)==before+3,"GAP Doji FVG received separately")
        checked += f_verify(array.get(zones,before).kind=="GAP" and array.get(zones,before).tf=="60","source timeframe kept")
        checked += f_verify(array.get(zones,before+1).kind=="DOJI","Doji is not GAP")
        checked += f_verify(array.get(zones,before+2).kind=="FVG" and array.get(zones,before+2).lo==108 and array.get(zones,before+2).hi==109,"FVG bounds kept")
        Zone gapZone=array.get(zones,before)
        gapZone.touches := 1
        gapZone.roleTouches := 1
        f_add("A/V","60",1,gapZone.lo,gapZone.hi,2,time[1])
        Zone sameRegion=array.get(zones,array.size(zones)-1)
        sameRegion.touches := 3
        sameRegion.roleTouches := 3
    if stage == 10
        f_ingest(1,"60",time,time[1],106,2,0,0,0,0,0,na,na,0,na,na)
        int shared=0
        bool preserved=false
        bool blocked=false
        for z in zones
            if z.kind!="A/V" and z.kind!="GAP" and z.kind!="DOJI" and z.kind!="FVG" and z.tf=="60" and math.abs(z.lo-109.9)<0.000001 and z.status==0
                shared += 1
                preserved := z.touches==3 and z.roleTouches==0
                blocked := not z.probeAllowed()
        checked += f_verify(shared==1 and preserved,"duplicate flip keeps largest inherited count")
        checked += f_verify(blocked,"flip does not receive three extra probe visits")
    if stage == 11
        array.clear(zones)
        f_add("A/V","5",1,100,101,2,time[1])
        Zone original=array.get(zones,0)
        original.touches := 3
        original.roleTouches := 3
        original.liveFired := true
        int originalKnown=original.known
        f_add("A/V","5",1,100,101,2,time)
        checked += f_verify(array.size(zones)==1,"same active bounds do not create a fresh record")
        checked += f_verify(original.touches==3 and original.liveFired and original.known==originalKnown and original.origin==time[1],"count lock and identity preserved")
        f_add("A/V","5",1,100,102,2,time)
        checked += f_verify(array.size(zones)==2,"different upper bound not merged")
        f_add("A/V","60",1,100,101,2,time)
        checked += f_verify(array.size(zones)==3,"different timeframe not merged")
        f_add("A/V","5",-1,100,101,2,time)
        checked += f_verify(array.size(zones)==4,"opposite role not silently merged")
        f_add("FVG","5",1,100,101,2,time)
        checked += f_verify(array.size(zones)==5,"different zone type not silently merged")
    if stage == 12
        array.clear(zones)
        array.fill(seen,0)
        for j=0 to 8
            f_add("CAP","5",1,100+j,101+j,2,time-j*300000)
            f_add("OTHER","5",1,100+j,101+j,2,time-j*300000)
            f_add("CAP","60",1,100+j,101+j,2,time-j*300000)
        checked += f_verify(array.size(zones)==27,"active regions all retained")
        lifeBars := 0
        f_ingest(0,"5",time,time[1],1000,2,0,0,0,0,0,na,na,0,na,na)
        int capEnded=0
        int otherEnded=0
        int largeActive=0
        for z in zones
            if z.tf=="5" and z.kind=="CAP" and z.status==3
                capEnded += 1
            if z.tf=="5" and z.kind=="OTHER" and z.status==3
                otherEnded += 1
            if z.tf=="60" and z.status==0
                largeActive += 1
        checked += f_verify(capEnded==8,"ended cap applies to first family")
        checked += f_verify(otherEnded==8,"ended cap applies separately to other family")
        checked += f_verify(largeActive==9,"cleanup never evicts other timeframe active regions")
    if stage == 13
        array.clear(zones)
        array.fill(seen,0)
        lifeBars := 300
        f_add("A/V","5",1,100,101,2,time[2])
        Zone original=array.get(zones,0)
        original.known := time[2]
        original.touches := 3
        // Existing flip from an earlier source time must inherit without being renewed.
        Zone prior=Zone.new("prior flip","\u0110\u1ed4I VAI","5",-1,100,101,2,time[1],time[2])
        array.push(zones,prior)
        f_ingest(0,"5",time,time[1],98,2,0,0,0,0,0,na,na,0,na,na)
        checked += f_verify(array.size(zones)==2,"same active flipped band reused across origins")
        checked += f_verify(prior.touches==3 and prior.origin==time[2],"reused flip inherits largest count without new identity")
        checked += f_verify(not prior.probeAllowed(),"reused flip at three is blocked")
    if stage == 14
        array.clear(zones)
        array.fill(seen,0)
        array<SeedLevel> seeds=array.new<SeedLevel>()
        array.push(seeds,SeedLevel.new(time-600000,time-900000,1,100,101,2,10))
        int added=f_restoreClassic("60",seeds,time-300000)
        checked += f_verify(added==1 and array.size(zones)==1,"old source region restored")
        Zone old=array.get(zones,0)
        checked += f_verify(old.age==10 and old.origin==time-900000 and old.known==time,"source age retained but reception never backdated")
        checked += f_verify(not old.countKnown and not old.probeAllowed(),"unknown visits block restored region")
        checked += f_verify(old.viewAllowed(102) and str.contains(f_count(old),"?"),"restored region drawn as unknown not zero")
        checked += f_verify(f_restoreClassic("60",seeds,time-300000)==0 and array.size(zones)==1,"reloading seed does not duplicate")
        // Next source close can break a seeded level even if its bar opened before import.
        f_ingest(1,"60",time,time-300000,98,2,0,0,0,0,0,na,na,0,na,na)
        checked += f_verify(old.status==1,"restored level breaks on next confirmed source close")
        Zone flip=array.get(zones,1)
        checked += f_verify(not flip.countKnown and not flip.probeAllowed(),"flip cannot renew unknown visit history")
    if stage == 15
        array.clear(zones)
        array<SeedLevel> bad=array.new<SeedLevel>()
        array.push(bad,SeedLevel.new(time+1,time,1,100,101,2,10))
        array.push(bad,SeedLevel.new(time-100000,time-200000,1,100,101,2,301))
        array.push(bad,SeedLevel.new(time-100000,time-200000,1,100,101,2,10))
        checked += f_verify(f_restoreClassic("60",bad,time-300000)==0,"future expired and chart-window levels are not restored")
        array<SeedLevel> empty=array.new<SeedLevel>()
        checked += f_verify(f_restoreClassic("60",empty,time)==0,"empty seed safe")
        checked += f_verify(f_restoreClassic("60",na,time)==0,"missing seed safe")
        f_add("A/V","60",1,100,101,2,time[1])
        Zone tracked=array.get(zones,0)
        tracked.touches := 2
        tracked.liveFired := true
        array<SeedLevel> same=array.new<SeedLevel>()
        array.push(same,SeedLevel.new(time-600000,time-900000,1,100,101,2,10))
        checked += f_verify(f_restoreClassic("60",same,time-300000)==0,"tracked active region takes precedence over seed")
        checked += f_verify(tracked.countKnown and tracked.touches==2 and tracked.liveFired,"tracked visit budget and lock remain intact")
var table proof=table.new(position.middle_center,1,2,bgcolor=color.white)
if barstate.islast
    table.cell(proof,0,0,"ZONE LIFECYCLE: " + str.tostring(checked) + "/55",text_color=color.green,text_size=size.large)
    table.cell(proof,0,1,"Exact Pine functions, staged cases; NOT live/profit proof",text_color=color.black)
plot(checked,"Checked",display=display.data_window)
'@
# Pine na is tested with na(), never equality.
$ledger = $ledger.Replace('flipped.ended==na', 'na(flipped.ended)')
$ledger = $ledger.Replace('\u0110\u1ed4I VAI', ([char]0x0110).ToString()+([char]0x1ed4).ToString()+'I VAI')
$ledgerPath = Join-Path ([IO.Path]::GetDirectoryName($destination)) 'BotVang_MSNR_Lifecycle_Check.pine'
[IO.File]::WriteAllText($ledgerPath,$ledger,[Text.UTF8Encoding]::new($false))
"LIFECYCLE_SUITE $ledgerPath"

# Selection/legend tests call the exact display helpers, not a Python copy.
$viewStart = $code.IndexOf('f_viewSelection(')
$viewEnd = $code.IndexOf('var array<box> boxes')
$viewHelpers = $code.Substring($viewStart,$viewEnd-$viewStart)
$tfStart = $code.IndexOf('f_tf(string tf)')
$tfEnd = $code.IndexOf('f_packet() =>')
$tfHelper = $code.Substring($tfStart,$tfEnd-$tfStart)
$viewCases = @'
f_check(bool result, string name) =>
    if not result
        runtime.error("FAIL: " + name)
    1
var int passed = 0
if barstate.isfirst
    array<Zone> sample = array.new<Zone>()
    passed += f_check(array.size(f_viewSelection(sample,105,"5","60","240",2))==0,"empty view")
    array.push(sample,Zone.new("near","A/V","5",1,100,101,2,0,0))
    array.push(sample,Zone.new("far","A/V","5",1,98,99,2,0,0))
    Zone exhausted = Zone.new("used","A/V","5",1,103,104,2,0,0)
    exhausted.touches := 3
    array.push(sample,exhausted)
    array.push(sample,Zone.new("short","A/V","5",-1,108,109,2,0,0))
    array.push(sample,Zone.new("h1","A/V","60",-1,120,122,2,0,0))
    array.push(sample,Zone.new("h4","A/V","240",1,90,92,2,0,0))
    array.push(sample,Zone.new("h4far","A/V","240",-1,150,155,2,0,0))
    array.push(sample,Zone.new("overlap","FVG","5",1,100.2,100.8,2,0,0))
    Zone broken = Zone.new("broken","A/V","5",1,101,102,2,0,0)
    broken.status := 1
    array.push(sample,broken)
    array.push(sample,Zone.new("wrongside","A/V","5",1,110,111,2,0,0))
    array.push(sample,Zone.new("ote","OTE","60",-1,121,123,2,0,0))
    array<int> chosen = f_viewSelection(sample,105,"5","60","240",2)
    passed += f_check(array.size(chosen)==5,"bounded context and local slots")
    passed += f_check(array.includes(chosen,4) and array.includes(chosen,5),"H1 H4 survive nearer M5")
    passed += f_check(not array.includes(chosen,6) and not array.includes(chosen,10),"one slot per context timeframe")
    passed += f_check(array.includes(chosen,0) and array.includes(chosen,1) and array.includes(chosen,3),"local buy sell retained")
    passed += f_check(not array.includes(chosen,2),"exhausted does not consume display slot")
    passed += f_check(not array.includes(chosen,7),"same-timeframe overlap deduplicated")
    passed += f_check(not array.includes(chosen,8) and not array.includes(chosen,9),"broken and wrongside excluded")
    passed += f_check(exhausted.touches==3 and broken.status==1,"display does not mutate state")
    string details = f_zoneDetails(array.get(sample,4),sample,105)
    passed += f_check(str.contains(details,"A/V 1h") and str.contains(details,"OTE 1h"),"type and timeframe retained separately")
    passed += f_check(not str.contains(details,"OTE 5m"),"no false timeframe merge")
    passed += f_check(array.size(f_viewSelection(sample,105,"5","60","60",2))==4,"duplicate context input skipped")
    array<int> onH1 = f_viewSelection(sample,105,"60","","240",2)
    passed += f_check(array.size(onH1)==2 and array.includes(onH1,4) and array.includes(onH1,5),"H1 chart excludes M5 view")
    exhausted.visiting := true
    chosen := f_viewSelection(sample,105,"5","60","240",2)
    passed += f_check(array.includes(chosen,2),"ongoing third visit remains visible")
    exhausted.visiting := false
    chosen := f_viewSelection(sample,105,"5","60","240",2)
    passed += f_check(not array.includes(chosen,2),"departed third visit no longer shown as tradable")
    passed += f_check(array.get(sample,0).distanceTo(100.5)==0 and array.get(sample,0).distanceTo(105)==4,"distance uses actual band")
    array<Zone> nested = array.new<Zone>()
    array.push(nested,Zone.new("parent","FVG","240",1,90,110,2,0,0))
    array.push(nested,Zone.new("child","A/V","5",1,100,101,2,0,0))
    passed += f_check(array.size(f_viewSelection(nested,105,"5","240","",2))==2,"parent does not hide smaller child")
var table proof=table.new(position.middle_center,1,2,bgcolor=color.white)
if barstate.islast
    table.cell(proof,0,0,"DISPLAY HELPERS: " + str.tostring(passed) + "/17",text_color=color.green,text_size=size.large)
    table.cell(proof,0,1,"Exact Pine selection/legend methods; still requires visual QA",text_color=color.black)
plot(passed,"Checked",display=display.data_window)
'@
$view = "//@version=6`nindicator(`"BotVang - display selection checks`",overlay=true)`n" + $types + $methods + $tfHelper + $viewHelpers + $viewCases
$viewPath = Join-Path ([IO.Path]::GetDirectoryName($destination)) 'BotVang_MSNR_Display_Check.pine'
[IO.File]::WriteAllText($viewPath,$view,[Text.UTF8Encoding]::new($false))
"DISPLAY_SUITE $viewPath"

# Customer-expectation repair checks; separate connected regions remain allowed.
# The source realtime arbiter runs unchanged except explicit clock/price inputs.
$probeStart = $code.IndexOf('int buyCandidate = -1')
$probeEnd = $code.IndexOf('f_state(Zone z)')
$probe = $code.Substring($probeStart,$probeEnd-$probeStart)
$probe = $probe.Replace('barstate.isrealtime','runProbeStep')
foreach ($pair in @(@('bar_index','probeStepBar'),@('timenow','probeStepNow'),@('time','probeStepTime'),@('close','probeStepPrice'))) {
    $probe = [regex]::Replace($probe,'\b'+$pair[0]+'\b',$pair[1])
}
$globalsStart = $code.IndexOf('varip array<Zone> zones')
$globalsEnd = $code.IndexOf('// This method is also executed')
$globals = $code.Substring($globalsStart,$globalsEnd-$globalsStart)
$expectation = "//@version=6`nindicator(`"BotVang - expectation repair checks`",overlay=true,calc_bars_count=20)`n" + $types + $globals + @'
int keepPerFamily = 8
int lifeBars = 300
float leaveAtr = 0.5
float bandAtr = 0.05
bool useGap = true
bool useDoji = true
bool useFvg = true
bool useOte = true
float oteFrom = 0.62
float oteTo = 0.79
bool liveAlerts = false

'@ + $methods + $tfHelper + $flow + @'
varip int startupSameBar = -1
varip int startupNextBar = -1
varip int renewedCount = -1
varip int renewedProbes = -1
varip int chainedProbes = -1
varip int unseenProbes = -1
varip int touchOnlyProbes = -1
varip bool oldValidRetained = true
if barstate.isfirst
    for scenario = 0 to 5
        array.clear(zones)
        lastClusterLo := na
        lastClusterHi := na
        clusterLeave := na
        clusterArmed := true
        probeSide := 0
        array<float> prices = array.new<float>()
        if scenario == 0 or scenario >= 3
            Zone ready = Zone.new("ready","A/V","5",1,100,101,2,time-300000,time-600000)
            ready.armed := true
            array.push(zones,ready)
            prices := scenario == 4 ? array.from(102.0,103.0) : scenario == 5 ? array.from(100.5,100.8) : array.from(100.5,102.0,102.5)
            if scenario == 0
                startupSameBar := 0
            if scenario == 3
                startupNextBar := 0
            if scenario == 4
                unseenProbes := 0
            if scenario == 5
                touchOnlyProbes := 0
        if scenario == 1
            Zone used = Zone.new("used","A/V","5",1,100,101,2,time-300000,time-600000)
            used.touches := 3
            used.roleTouches := 3
            used.armed := true
            array.push(zones,used)
            f_add("A/V","5",1,100,101,2,time)
            Zone freshRecord = array.get(zones,array.size(zones)-1)
            freshRecord.armed := true
            renewedCount := freshRecord.touches
            prices := array.from(100.5,102.0)
            renewedProbes := 0
        if scenario == 2
            Zone a = Zone.new("A","A/V","5",1,100,102,2,time-300000,time-600000)
            Zone b = Zone.new("B","FVG","5",1,101,106,2,time-300000,time-600000)
            Zone c = Zone.new("C","OTE","60",1,105,110,2,time-300000,time-600000)
            a.armed := true
            b.armed := true
            c.armed := true
            array.push(zones,a)
            array.push(zones,b)
            array.push(zones,c)
            prices := array.from(101.5,103.5,105.5,111.0)
            chainedProbes := 0
        for [step, value] in prices
            bool runProbeStep = true
            int probeStepBar = scenario == 0 ? 0 : 1
            int probeStepTime = time
            int probeStepNow = time + step
            float probeStepPrice = value
            float reactionDistance = 1.0
            bool probeNow = false
'@
# Indent the exact arbiter into the per-price carrier loop.
$expectation += "`n" + (($probe.TrimEnd() -split "`n" | ForEach-Object { '            ' + $_.TrimEnd("`r") }) -join "`n") + @'

            if probeNow
                if scenario == 0
                    startupSameBar += 1
                if scenario == 3
                    startupNextBar += 1
                if scenario == 1
                    renewedProbes += 1
                if scenario == 2
                    chainedProbes += 1
                if scenario == 4
                    unseenProbes += 1
                if scenario == 5
                    touchOnlyProbes += 1
    array.clear(zones)
    for i = 0 to 8
        f_add("A/V","5",1,100+i,101+i,2,time-i*300000)
    oldValidRetained := false
    for z in zones
        oldValidRetained := oldValidRetained or (z.lo==100 and z.status==0 and z.touches==0)
    // Assert repaired expectations, including no fabricated touch and no duplicate.
    if startupSameBar!=1 or startupNextBar!=1 or renewedCount!=3 or renewedProbes!=0 or not oldValidRetained or array.size(zones)!=9 or unseenProbes!=0 or touchOnlyProbes!=0 or chainedProbes!=2
        runtime.error("Repair expectation failed; do not report PASS")
var table proof=table.new(position.middle_center,3,7,bgcolor=color.white,border_width=1)
if barstate.islast
    table.cell(proof,0,0,"REPAIR CHECKS",text_color=color.black)
    table.cell(proof,1,0,"Expected",text_color=color.black)
    table.cell(proof,2,0,"Actual",text_color=color.black)
    table.cell(proof,0,1,"React after observed touch on load bar",text_color=color.black)
    table.cell(proof,1,1,"1 probe",text_color=color.black)
    table.cell(proof,2,1,str.tostring(startupSameBar)+" probe",text_color=color.green)
    table.cell(proof,0,2,"Control: next bar same price sequence",text_color=color.black)
    table.cell(proof,1,2,"1 probe",text_color=color.black)
    table.cell(proof,2,2,str.tostring(startupNextBar)+" probe",text_color=color.green)
    table.cell(proof,0,3,"Same band after 3 visits: new record",text_color=color.black)
    table.cell(proof,1,3,"Keep 3; no probe",text_color=color.black)
    table.cell(proof,2,3,"Count "+str.tostring(renewedCount)+"; probes "+str.tostring(renewedProbes),text_color=color.green)
    table.cell(proof,0,4,"A overlaps B; B overlaps C",text_color=color.black)
    table.cell(proof,1,4,"Separate regions allowed",text_color=color.black)
    table.cell(proof,2,4,str.tostring(chainedProbes)+" probes; separate regions",text_color=color.green)
    table.cell(proof,0,5,"First active untouched band after 9 creates",text_color=color.black)
    table.cell(proof,1,5,"Not discard solely by count",text_color=color.black)
    table.cell(proof,2,5,oldValidRetained ? "Kept; 9 active" : "FAIL",text_color=color.green)
    table.cell(proof,0,6,"No observed touch / touch only / same visit duplicate: checked. Not live/profit proof.",text_color=color.black)
plot(renewedProbes,"Probes despite old band at 3",display=display.data_window)
'@
$expectationPath = Join-Path ([IO.Path]::GetDirectoryName($destination)) 'BotVang_MSNR_Expectation_Check.pine'
# Give the diagnostic cells an opaque background so results do not mix with candles.
$expectation = [regex]::Replace($expectation,'(?m)^(    table\.cell\(proof,.*)\)$','$1,bgcolor=color.white)')
[IO.File]::WriteAllText($expectationPath,$expectation,[Text.UTF8Encoding]::new($false))
"EXPECTATION_REPAIRS $expectationPath"

if ($FixtureCsv) {
    $rows = @(Import-Csv -LiteralPath $FixtureCsv)
    if ($rows.Count -lt 30) { throw 'Too few real-price fixture rows.' }
    $packetStart = $code.IndexOf('f_packet() =>')
    $packetEnd = $code.IndexOf('f_add(string kind')
    $packet = $code.Substring($packetStart, $packetEnd - $packetStart)
    # Instrument ONLY the input series. Body rules and native Pine pivots remain.
    $packet = $packet.Replace('ta.atr(14)', 'ta.rma(caseTrueRange, 14)')
    $packet = $packet.Replace('time_close', 'caseTimeClose')
    foreach ($name in @('open', 'high', 'low', 'close', 'time')) {
        $alias = 'case' + [char]::ToUpper($name[0]) + $name.Substring(1)
        $packet = [regex]::Replace($packet, "\b$name\b", $alias)
    }
    $fixture = "//@version=6`nindicator(`"BotVang - real-price formula checks`", overlay=true, calc_bars_count=500)`nfloat dojiRatio = 0.10`nint pivotLen = 3`n"
    $columns = @('open','high','low','close','atr','pair','doji','gap','gap_lo','gap_hi','side','leg_lo','leg_hi','ph','pl')
    foreach ($column in $columns) {
        $values = foreach ($row in $rows) {
            $value = [string]$row.$column
            if ($value -eq '' -or $value -eq 'nan') { 'float(na)' }
            elseif ($value -match '^-?\d+$') { $value + '.0' }
            else { $value }
        }
        $fixture += "var array<float> a_$column = array.from(" + ($values -join ',') + ")`n"
    }
    $times = foreach ($row in $rows) { ([DateTimeOffset]::Parse($row.time, [Globalization.CultureInfo]::InvariantCulture)).ToUnixTimeMilliseconds() }
    $fixture += 'var array<int> a_time = array.from(' + ($times -join ',') + ")`n"
    $fixture += @'
varip int ix = -1
if barstate.isnew
    ix += 1
f_get(array<float> values) =>
    ix < array.size(values) ? array.get(values, ix) : na
float caseOpen = f_get(a_open)
float caseHigh = f_get(a_high)
float caseLow = f_get(a_low)
float caseClose = f_get(a_close)
int caseTime = ix < array.size(a_time) ? array.get(a_time, ix) : na
int caseTimeClose = caseTime + 300000
float caseTrueRange = na(caseClose[1]) ? caseHigh-caseLow : math.max(caseHigh-caseLow, math.max(math.abs(caseHigh-caseClose[1]),math.abs(caseLow-caseClose[1])))

'@ + $packet + @'
f_same(float actual, float expected) =>
    (na(actual) and na(expected)) or (not na(actual) and not na(expected) and math.abs(actual-expected) < 0.000001)
f_assert(float actual, float expected, string field) =>
    if not f_same(actual, expected)
        runtime.error("Row " + str.tostring(ix) + " " + field + ": actual=" + str.tostring(actual) + " expected=" + str.tostring(expected))
    1
[k, o, c, a, p, lv, d, dl, g, gl, gh, s, ll, lh] = f_packet()
float phCheck = ta.pivothigh(caseHigh, 3, 3)
float plCheck = ta.pivotlow(caseLow, 3, 3)
varip int checks = 0
if barstate.isnew and ix < array.size(a_time)
    checks += f_assert(phCheck, array.get(a_ph,ix), "pivot high")
    checks += f_assert(plCheck, array.get(a_pl,ix), "pivot low")
    if ix > 0
        int j = ix-1
        checks += f_assert(k, array.get(a_time,j)+300000, "known")
        checks += f_assert(o, array.get(a_time,j), "origin")
        checks += f_assert(c, array.get(a_close,j), "close")
        checks += f_assert(a, array.get(a_atr,j), "ATR")
        checks += f_assert(p, array.get(a_pair,j), "MSNR pair")
        checks += f_assert(lv, ix > 1 ? array.get(a_close,ix-2) : na, "MSNR level")
        checks += f_assert(d, array.get(a_doji,j), "doji")
        checks += f_assert(dl, array.get(a_open,j), "doji level")
        checks += f_assert(g, array.get(a_gap,j), "FVG")
        checks += f_assert(gl, array.get(a_gap_lo,j), "FVG low")
        checks += f_assert(gh, array.get(a_gap_hi,j), "FVG high")
        checks += f_assert(s, array.get(a_side,j), "OTE side")
        checks += f_assert(ll, array.get(a_leg_lo,j), "OTE bottom")
        checks += f_assert(lh, array.get(a_leg_hi,j), "OTE top")
var table proof = table.new(position.middle_center,1,2,bgcolor=color.white)
if barstate.islast
    table.cell(proof,0,0,"REAL PRICE FORMULAS: " + str.tostring(checks) + "/" + str.tostring(array.size(a_time)*16-14),text_color=color.green,text_size=size.large)
    table.cell(proof,0,1,"Native Pine + real OHLC fixture; NOT full MTF/live/profit proof",text_color=color.black)
plot(checks,"Checked",display=display.data_window)
'@
    $fixturePath = Join-Path ([IO.Path]::GetDirectoryName($destination)) 'BotVang_MSNR_RealPrice_Check.pine'
    [IO.File]::WriteAllText($fixturePath, $fixture, [Text.UTF8Encoding]::new($false))
    "REAL_PRICE_FIXTURE $fixturePath"
    "Input-only instrumentation: source ATR receives synthetic TR; source price/time receive real CSV series. No orders."
}
