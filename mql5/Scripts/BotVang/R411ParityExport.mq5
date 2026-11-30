// R411ParityExport.mq5 — chạy detector M1 R411 trên dữ liệu nghiên cứu và xuất CSV để so parity với Python causal-v2.
// Nguồn luật: SPEC R411 mục 36, 43.9. Chỉ đọc dữ liệu; không gửi lệnh.
// Chạy: powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run-script.ps1 -Script BotVang\R411ParityExport -Params 'InpRunName=m1_parity_v1' -TimeoutMin 40
#property script_show_inputs

#include <BotVang\R411Detector.mqh>

input string InpRunName       = "";      // bắt buộc; thư mục Common\Files\R411\<InpRunName>\ không được tồn tại
input bool   InpCloseTerminal = false;   // run-script.ps1 tự đặt true

CR411Intrabar g_m1;
CR411Detector g_det;
string        g_dir;

int OpenOut(string name)
  {
   int h = FileOpen(g_dir + "\\" + name, FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON, 0, CP_UTF8);
   if(h == INVALID_HANDLE)
      PrintFormat("[R411Parity] không mở được %s lỗi=%d", name, GetLastError());
   return h;
  }

void W(int h, string line) { FileWriteString(h, line + "\n"); }

bool LoadAll()
  {
   R411Bar bars[];
   string m1files[] = {"BotVang\\bars_XAUUSDm_M1_20230102.csv", "BotVang\\bars_XAUUSDm_M1_20260105.csv"};
   g_m1.Clear();
   for(int f = 0; f < ArraySize(m1files); f++)
     {
      int n = R411LoadCsvBars(m1files[f], true, 60, false, 0, false, bars);
      if(n <= 0)
         return false;
      for(int i = 0; i < n; i++)
         g_m1.Append(bars[i]);
     }
   PrintFormat("[R411Parity] M1 %d nến", g_m1.Size());
   g_det.Init(GetPointer(g_m1));
   for(int tf = R411_TF_M15; tf < R411_TF_COUNT; tf++)
     {
      string path = "R411\\candles_XAUUSDm_" + R411TfName(tf) + ".csv";
      int n = R411LoadCsvBars(path, true, R411TfSeconds(tf), true, 0, false, bars);
      if(n <= 0)
         return false;
      g_det.SetInput(tf, bars, n);
      PrintFormat("[R411Parity] %s %d nến %s -> %s", R411TfName(tf), n, R411TimeStr(bars[0].t), R411TimeStr(bars[n - 1].t));
     }
   return true;
  }

void WriteSnapshot(int h, datetime cp)
  {
   R411Zone z;
   for(int tf = R411_TF_M30; tf <= R411_TF_D1; tf++)
     {
      CR411ZoneBook *zb = g_det.Zones(tf);
      for(int i = 0; i < zb.Count(); i++)
        {
         zb.GetZone(i, z);
         if(z.known_at > cp)
            continue;
         W(h, R411TimeStr(cp) + ";" + z.id + ";" + IntegerToString(z.epoch) + ";" + R411RoleName(z.role) + ";"
           + R411ZoneStateName(z.state) + ";" + IntegerToString(z.touches));
        }
     }
  }

void WriteZonesAndEvents(int hz, int he)
  {
   R411Zone z;
   R411ZoneEvent e;
   for(int tf = R411_TF_M30; tf < R411_TF_COUNT; tf++)
     {
      CR411ZoneBook *zb = g_det.Zones(tf);
      for(int i = 0; i < zb.Count(); i++)
        {
         zb.GetZone(i, z);
         bool gap = z.has_ul;
         W(hz, z.id + ";" + R411TfName(z.tf) + ";" + R411FamilyName(z.family) + ";" + R411RoleName(z.role0) + ";"
           + R411Px(z.bottom) + ";" + R411Px(z.top) + ";" + R411Px(z.level) + ";"
           + (gap ? R411Px(z.ul) : "") + ";" + (gap ? R411Px(z.ll) : "") + ";"
           + R411TimeStr(z.origin_time) + ";" + R411TimeStr(z.known_at) + ";" + R411Num6(z.atr) + ";" + R411Num6(z.strength) + ";"
           + IntegerToString(z.version) + ";" + (z.members > 0 ? IntegerToString(z.members) : "") + ";"
           + (z.has_aux ? R411Px(z.aux) : "") + ";" + (gap ? (z.true_gap ? "1" : "0") : ""));
        }
      for(int k = 0; k < zb.EventCount(); k++)
        {
         zb.GetEvent(k, e);
         W(he, zb.ZoneId(e.zone) + ";" + R411TimeStr(e.time) + ";" + R411ZoneEventName(e.event) + ";" + IntegerToString(e.epoch) + ";"
           + R411RoleName(e.role) + ";" + R411ZoneStateName(e.state));
        }
     }
  }

string BarTime(CR411Series *s, int idx) { return idx >= 0 ? R411TimeStr(s.T(idx)) : ""; }
string M1Time(datetime t) { return t > 0 ? R411TimeStr(t) : ""; }

void WritePivotsAndSetups(int hp, int hs)
  {
   R411PivotRow r;
   R411Setup s;
   for(int tf = R411_TF_M15; tf <= R411_TF_D1; tf++)
     {
      CR411DoubleBreak *db = g_det.Setups(tf);
      CR411Series *ser = g_det.Series(tf);
      for(int i = 0; i < db.PivotCount(); i++)
        {
         db.GetPivot(i, r);
         W(hp, R411TfName(tf) + ";" + (r.side > 0 ? "H" : "L") + ";" + R411TimeStr(ser.T(r.index)) + ";" + R411Px(r.price) + ";"
           + R411TimeStr(r.known_at) + ";" + R411OrderName(r.order));
        }
      for(int i = 0; i < db.SetupCount(); i++)
        {
         db.GetSetup(i, s);
         W(hs, s.id + ";" + R411TfName(tf) + ";" + (s.dir > 0 ? "BUY" : "SELL") + ";" + R411Px(s.a.price) + ";" + R411Px(s.p1.price) + ";"
           + R411Px(s.b.price) + ";" + R411Px(s.p2.price) + ";" + R411TimeStr(s.ready_at) + ";" + R411SetupStateName(s.state) + ";"
           + BarTime(ser, s.break1) + ";" + BarTime(ser, s.break2) + ";" + BarTime(ser, s.touch) + ";"
           + M1Time(s.break1_m1) + ";" + M1Time(s.break2_m1) + ";" + M1Time(s.touch_m1) + ";" + R411AmbName(s.amb) + ";"
           + (s.order_flag ? "1" : "0") + ";" + BarTime(ser, s.pre_touch) + ";" + BarTime(ser, s.p2_exceeded) + ";"
           + M1Time(s.fresh_at) + ";" + M1Time(s.amb_at));
        }
     }
  }

void Finish(int code)
  {
   if(InpCloseTerminal)
      TerminalClose(code);
  }

void OnStart()
  {
   ulong t0 = GetMicrosecondCount();
   if(InpRunName == "")
     {
      Print("[R411Parity] thiếu InpRunName");
      Finish(1);
      return;
     }
   g_dir = "R411\\" + InpRunName;
   if(FileIsExist(g_dir + "\\zones.csv", FILE_COMMON) || FileIsExist(g_dir + "\\summary.txt", FILE_COMMON))
     {
      PrintFormat("[R411Parity] lượt chạy %s đã tồn tại, không ghi đè", InpRunName);
      Finish(1);
      return;
     }
   if(!FolderCreate(g_dir, FILE_COMMON))
     {
      PrintFormat("[R411Parity] không tạo được thư mục %s lỗi=%d", g_dir, GetLastError());
      Finish(1);
      return;
     }
   if(!LoadAll())
     {
      Print("[R411Parity] nạp dữ liệu lỗi");
      Finish(1);
      return;
     }
   int hsn = OpenOut("zone_snapshots.csv");
   if(hsn == INVALID_HANDLE)
     {
      Finish(1);
      return;
     }
   W(hsn, "checkpoint;zone_id;epoch;role;state;touch_count");
   datetime cps[];
   int ncp = 0;
   for(int y = 2023; y <= 2026; y++)
      for(int m = 1; m <= 10; m += 3)
        {
         datetime cp = StringToTime(StringFormat("%04d.%02d.01 00:00:00", y, m));
         if(cp < D'2023.04.01' || cp > D'2026.07.01')
            continue;
         ArrayResize(cps, ncp + 1);
         cps[ncp++] = cp;
        }
   ArrayResize(cps, ncp + 1);
   cps[ncp++] = D'2026.09.25 00:00:00';
   int processed = 0;
   for(int i = 0; i < ncp; i++)
     {
      processed += g_det.ProcessUntil(cps[i]);
      WriteSnapshot(hsn, cps[i]);
     }
   processed += g_det.ProcessUntil(D'2030.01.01 00:00:00');
   FileClose(hsn);
   int hz = OpenOut("zones.csv"), he = OpenOut("zone_events.csv"), hp = OpenOut("pivots.csv"), hs = OpenOut("setups.csv");
   if(hz == INVALID_HANDLE || he == INVALID_HANDLE || hp == INVALID_HANDLE || hs == INVALID_HANDLE)
     {
      Finish(1);
      return;
     }
   W(hz, "zone_id;tf;family;role0;bottom;top;level;ul;ll;origin_time;known_at;atr;strength;version;members;aux;true_gap");
   W(he, "zone_id;time;event;epoch;role;state");
   W(hp, "tf;side;bar_time;price;known_at;order");
   W(hs, "setup_id;tf;side;A;p1;B;p2;ready_at;state;break1_bar;break2_bar;touch_bar;break1_m1;break2_m1;touch_m1;ambiguous_reason;order_flag;pre_break2_touch_bar;p2_exceeded_bar;fresh_at;ambiguous_at");
   WriteZonesAndEvents(hz, he);
   WritePivotsAndSetups(hp, hs);
   FileClose(hz);
   FileClose(he);
   FileClose(hp);
   FileClose(hs);
   int hsum = OpenOut("summary.txt");
   if(hsum != INVALID_HANDLE)
     {
      W(hsum, "spec_version=" + R411_SPEC_VERSION);
      W(hsum, "run=" + InpRunName);
      W(hsum, "server_time=UTC+0 (quan sát), giờ trong file là giờ máy chủ");
      W(hsum, "bars_processed=" + IntegerToString(processed));
      W(hsum, "m1_bars=" + IntegerToString(g_m1.Size()));
      for(int tf = R411_TF_M15; tf < R411_TF_COUNT; tf++)
        {
         string line = R411TfName(tf) + ": bars=" + IntegerToString(g_det.Series(tf).Size());
         if(CR411Detector::IsZoneTf(tf))
            line += " zones=" + IntegerToString(g_det.Zones(tf).Count()) + " events=" + IntegerToString(g_det.Zones(tf).EventCount());
         if(CR411Detector::Is411Tf(tf))
            line += " pivots=" + IntegerToString(g_det.Setups(tf).PivotCount()) + " setups=" + IntegerToString(g_det.Setups(tf).SetupCount());
         W(hsum, line);
        }
      W(hsum, StringFormat("seconds=%.1f", (GetMicrosecondCount() - t0) / 1e6));
      FileClose(hsum);
     }
   PrintFormat("[R411Parity] xong %s: %d nến, %.1f giây", InpRunName, processed, (GetMicrosecondCount() - t0) / 1e6);
   Finish(0);
  }
