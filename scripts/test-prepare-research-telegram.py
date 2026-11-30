"""Focused report tests. No Telegram requests or trading orders."""

import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("reports", Path(__file__).with_name("prepare-research-telegram.py"))
reports = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reports)
STUDY = reports.ROOT / "local/luxalgo-research-20261009/reversal123-stop-v1/results-v1"
THREE_BAR = reports.ROOT / "local/luxalgo-research-20261009/exit-transfer-batch-v4/results-v1"
SESSION = reports.ROOT / "local/luxalgo-research-20261009/session-authored-levels-v1/results-v1"
RECLAIMED = reports.ROOT / "local/luxalgo-research-20261009/reclaimed-ob-v1/results-v1"
RETEST_BREAK = reports.ROOT / "local/luxalgo-research-20261010/retest-break-v1/results-v1"
TRAP = reports.ROOT / "local/luxalgo-research-20261010/institutional-trap-v1/results-v1"
NR = reports.ROOT / "local/luxalgo-research-20261010/nr4-nr7-v1/results-v1"
HTF = reports.ROOT / "local/luxalgo-research-20261010/htf-sweep-v1/results-v1"
STRUCTURE_FIB = reports.ROOT / "local/luxalgo-research-20261010/structure-fib-v1/results-v1"
CHANNEL = reports.ROOT / "local/luxalgo-research-20261010/channel-continuation-v1/results-v1"
FLAG = reports.ROOT / "local/luxalgo-research-20261010/bull-bear-flag-v1/results-v1"
GIMMEE = reports.ROOT / "local/luxalgo-research-20261010/classic-bar-setups-v1/results-gimmee-v1"
EIGHTY = reports.ROOT / "local/luxalgo-research-20261010/eighty-percent-v1/results-v1"


class ReportTests(unittest.TestCase):
    def sample(self):
        trades = [{"side": side, "entry_price": entry, "exit_price": exit_price, "exit_index": index}
                  for side, entry, exit_price, index in [(1, 100, 110, 1), (-1, 100, 110, 2),
                                                        (1, 100, 100, 3), (-1, 100, None, None)]]
        money = {"closed_trades": 3, "open_trades": 1, "realized_pnl_usd": 0, "lot": .01}
        return {"trades": trades}, money

    def test_win_loss_flat_excludes_open(self):
        case, money = self.sample()
        self.assertEqual(reports.wins(case, money, 100), (1, 1, 1))

    def test_empty_is_not_zero_percent_wins(self):
        self.assertEqual(reports.wins({"trades": []}, {"lot": .01, "closed_trades": 0, "open_trades": 0, "realized_pnl_usd": 0}, 1), (0, 0, 0))

    def test_wrong_cash_is_rejected(self):
        case, money = self.sample()
        money["realized_pnl_usd"] = 10
        with self.assertRaisesRegex(ValueError, "CLOSED_CASH_MISMATCH"):
            reports.wins(case, money, 100)

    def test_wrong_count_is_rejected(self):
        case, money = self.sample()
        money["closed_trades"] = 4
        with self.assertRaisesRegex(ValueError, "CLOSED_COUNT_MISMATCH"):
            reports.wins(case, money, 100)

    def test_nonfinite_is_not_printed(self):
        with self.assertRaisesRegex(ValueError, "NONFINITE_MONEY"):
            reports.cash(float("nan"))

    def test_assessment_uses_cash_drawdown_and_both_periods_only(self):
        money = {"equity_change_usd": 24, "capital_usd": 200, "closed_trades": 21,
                 "open_trades": 0, "minimum_equity_usd": 199, "max_drawdown_usd": 12,
                 "fixed_leverage_funding_bound_passed": True}
        training = {"equity_change_usd": 11, "fixed_leverage_funding_bound_passed": True}
        self.assertEqual(reports.assessment(money, training), "Khá")
        self.assertEqual(reports.assessment({**money, "max_drawdown_usd": 39}, training), "Lãi yếu")
        self.assertEqual(reports.assessment(money, {**training, "equity_change_usd": 0}), "Chưa rõ")
        self.assertEqual(reports.assessment({**money, "equity_change_usd": -39}, training), "Lỗ")
        self.assertEqual(reports.assessment({**money, "equity_change_usd": -200}, training), "Lỗ lớn")
        self.assertEqual(reports.assessment({**money, "minimum_equity_usd": 5}, training), "Sụt lớn")
        self.assertEqual(reports.assessment({**money, "max_drawdown_usd": 201}, training), "Sụt lớn")
        self.assertEqual(reports.assessment({**money, "fixed_leverage_funding_bound_passed": False}, training), "Thiếu")
        self.assertEqual(reports.assessment({**money, "closed_trades": 0, "equity_change_usd": 0}, training), "Trống")

    @unittest.skipUnless(STUDY.exists(), "finished study not available on this machine")
    def test_real_selected_cases_both_markets_and_losses(self):
        payload = reports.prepare(STUDY / "summary.json", STUDY / "independent-money-verification.json", "1-2-3 Reversal")
        self.assertEqual([m["market"] for m in payload["messages"]], ["BTC", "Vàng"])
        btc, gold = (m["text"] for m in payload["messages"])
        self.assertIn("57.1%", btc)
        self.assertIn("+42.52", btc)
        self.assertIn("-156.22", btc)
        self.assertIn("+137.90", gold)
        self.assertIn("từng còn 1.93 USD", gold)
        self.assertIn("Ít lệnh", gold)
        self.assertIn("06/2026", btc)
        self.assertIn("gồm lệnh mở", btc)
        self.assertIn("chốt thử", btc)
        self.assertTrue(all(m["parse_mode"] == "HTML" for m in payload["messages"]))
        self.assertTrue(all(len(m["text"].splitlines()) <= 15 for m in payload["messages"]))
        self.assertTrue(all(len(line) <= 42 for message in payload["messages"] for line in message["text"].splitlines() if line.startswith("│")))
        self.assertTrue(all(len(m["text"].encode("utf-16-le")) // 2 <= 4096 for m in payload["messages"]))

    @unittest.skipUnless(STUDY.exists(), "finished study not available on this machine")
    def test_tampered_audit_or_case_blocks_preparation(self):
        with tempfile.TemporaryDirectory(prefix="research-telegram-test-") as temp:
            folder = Path(temp)
            summary = copy.deepcopy(reports.read(STUDY / "summary.json"))
            audit = reports.read(STUDY / "independent-money-verification.json")
            audit["status"] = "NOT_PASSED"
            for filename, document in (("summary.json", summary), ("audit.json", audit)):
                (folder / filename).write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "MONEY_NOT_INDEPENDENTLY_VERIFIED"):
                reports.prepare(folder / "summary.json", folder / "audit.json", "test")
            audit["status"] = "ALL_AUTHORED_P1_TARGET_PRICE_AND_MONEY_CHECKS_MATCH"
            audit["cases"] = 1
            audit["files_sha256"] = {"case.json": "0" * 64}
            (folder / "audit.json").write_text(json.dumps(audit), encoding="utf-8")
            (folder / "case.json").write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "EVIDENCE_HASH_MISMATCH"):
                reports.prepare(folder / "summary.json", folder / "audit.json", "test")

    def test_parent_traversal_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "EVIDENCE_PATH_NOT_A_FILENAME"):
            reports.checked_file(Path("."), "../not-evidence.json", "0" * 64)

    @unittest.skipUnless((THREE_BAR / "independent-money-verification.json").exists(), "finished three-bar audit not available")
    def test_three_bar_trial_reports_both_added_exits_and_losses(self):
        payload = reports.prepare(THREE_BAR / "summary.json", THREE_BAR / "independent-money-verification.json", "Đảo chiều 3 nến", "three-bar-reversal")
        btc, gold = (m["text"] for m in payload["messages"])
        self.assertIn("-153.11", btc)
        self.assertIn("+12.42", btc)
        self.assertIn("+227.98", gold)
        self.assertIn("+128.94", gold)
        self.assertIn("Dừng/chốt thử", gold)
        self.assertTrue(all(len(m["text"].splitlines()) <= 15 for m in payload["messages"]))

    @unittest.skipUnless((SESSION / "independent-money-verification.json").exists(), "finished original-level audit not available")
    def test_original_levels_are_not_labeled_as_borrowed_exits(self):
        payload = reports.prepare(SESSION / "summary.json", SESSION / "independent-money-verification.json", "Quét phiên + iFVG", "session-sweep-visual")
        btc, gold = (m["text"] for m in payload["messages"])
        self.assertIn("+8.95", btc)
        self.assertIn("-166.36", gold)
        self.assertIn("Mốc giá gốc", gold)
        self.assertIn("Cờ báo điểm vào gốc luôn tắt", gold)
        self.assertNotIn("Dừng/chốt thử", gold)
        self.assertTrue(all(len(m["text"].splitlines()) <= 15 for m in payload["messages"]))

    @unittest.skipUnless((RECLAIMED / "independent-money-verification.json").exists(), "finished reclaimed-zone audit not available")
    def test_reclaimed_trial_keeps_losses_and_no_trade_rows(self):
        payload = reports.prepare(RECLAIMED / "summary.json", RECLAIMED / "independent-money-verification.json", "Reclaimed Order Block", "reclaimed-order-block")
        btc, gold = (m["text"] for m in payload["messages"])
        self.assertIn("-4.07", btc)
        self.assertIn("+27.27", btc)
        self.assertIn("-67.20", gold)
        self.assertIn("Dừng/chốt thử", gold)
        self.assertIn("Dừng/chốt khác 1ph: +9.83/tháng; chọn sau đo", gold)
        self.assertNotIn("Dừng/chốt khác", btc)
        self.assertIn("1giờ: 0 lệnh", btc)
        self.assertIn("1giờ: 0 lệnh", gold)
        for message in payload["messages"]:
            lines = message["text"].splitlines()
            for label, value in (("Thắng", "-"), ("Tháng", "+0.00"), ("Ngày", "+0.00")):
                line = next(line for line in lines if line.startswith("│" + label))
                self.assertEqual(line.rstrip("│").split("│")[-1].strip(), value)
            self.assertIn("Trống", message["text"])
        self.assertTrue(all(len(m["text"].splitlines()) <= 15 for m in payload["messages"]))

    @unittest.skipUnless((RETEST_BREAK / "independent-money-verification.json").exists(), "finished retest-break audit not available")
    def test_retest_break_keeps_primary_and_prejune_retained_alternative(self):
        payload = reports.prepare(RETEST_BREAK / "summary.json", RETEST_BREAK / "independent-money-verification.json", "Retest & Break Setup", "retest-break-setup")
        btc, gold = (m["text"] for m in payload["messages"])
        self.assertIn("+6.65", btc)
        self.assertIn("-42.86", btc)
        self.assertIn("15ph chốt 3×dừng: +25.68/tháng (giữ 05)", btc)
        self.assertIn("+40.09", gold)
        self.assertIn("-88.30", gold)
        self.assertIn("1giờ: 2 lệnh", gold)
        self.assertNotIn("chốt 3×dừng", gold)
        self.assertTrue(all("Nguồn ra 19/06; đo lại kỳ cũ" in m["text"] for m in payload["messages"]))
        self.assertTrue(all(len(m["text"].splitlines()) <= 15 for m in payload["messages"]))

    @unittest.skipUnless((RETEST_BREAK / "independent-money-verification.json").exists(), "finished retest-break audit not available")
    def test_retest_break_alternative_is_not_added_when_not_retained(self):
        from unittest.mock import patch
        original_read = reports.read

        def without_alternative(path):
            value = original_read(path)
            if path.name == "selection-before-june.json":
                value = copy.deepcopy(value)
                for row in value["selection"]:
                    if row["symbol"] == "BTCUSDm" and row["minutes"] == 15:
                        row["funded_may_positive_templates_at_001"].remove("GOLD_TP3")
            return value

        with patch.object(reports, "read", side_effect=without_alternative):
            payload = reports.prepare(RETEST_BREAK / "summary.json", RETEST_BREAK / "independent-money-verification.json", "Retest & Break Setup", "retest-break-setup")
        btc = payload["messages"][0]["text"]
        self.assertIn("+6.65", btc)
        self.assertNotIn("chốt 3×dừng", btc)

    @unittest.skipUnless((TRAP / "independent-money-verification.json").exists(), "finished trap audit not available")
    def test_trap_keeps_unfunded_loss_and_prior_low_capital_warnings(self):
        payload = reports.prepare(TRAP / "summary.json", TRAP / "independent-money-verification.json", "3-Step Institutional Trap", "institutional-trap")
        btc, gold = (m["text"] for m in payload["messages"])
        self.assertIn("-178.47", btc)
        self.assertIn("từng còn 13.48 USD", btc)
        self.assertIn("-419.87", gold)
        self.assertIn("+115.70", gold)
        self.assertIn("+48.25", gold)
        self.assertIn("Không đủ vốn: 1ph", gold)
        self.assertIn("từng còn 4.86 USD", gold)
        self.assertIn("Dừng/chốt thử", gold)
        self.assertTrue(all(len(m["text"].splitlines()) <= 15 for m in payload["messages"]))

    @unittest.skipUnless((NR / "independent-money-verification.json").exists(), "finished daily-NR audit not available")
    def test_daily_nr_reports_profitable_gold_m1_and_preserves_other_losses(self):
        payload = reports.prepare(NR / "summary.json", NR / "independent-money-verification.json", "NR4/NR7 · vùng ngày", "nr4-nr7")
        btc, gold = (m["text"] for m in payload["messages"])
        self.assertIn("+17.12", btc)
        self.assertIn("-4.56", btc)
        self.assertIn("+31.16", gold)
        self.assertIn("63.2%", gold)
        self.assertIn("-48.57", gold)
        self.assertIn("-77.52", gold)
        self.assertIn("1ph: 19 lệnh", gold)
        self.assertIn("Dừng/chốt thử", gold)
        self.assertTrue(all(len(m["text"].splitlines()) <= 15 for m in payload["messages"]))

    @unittest.skipUnless((HTF / "independent-money-verification.json").exists(), "finished H4 sweep audit not available")
    def test_h4_sweep_preserves_btc_losses_gold_primary_and_publication_limit(self):
        payload = reports.prepare(HTF / "summary.json", HTF / "independent-money-verification.json", "HTF Sweep Signals", "htf-sweep")
        btc, gold = (m["text"] for m in payload["messages"])
        for value in ("-11.77", "-74.14", "-71.06", "-127.32"):
            self.assertIn(value, btc)
        for value in ("-59.63", "-1.04", "-10.29", "+106.01", "94.24"):
            self.assertIn(value, gold)
        self.assertTrue(all("Nguồn ra 03/07; đo lại kỳ cũ" in m["text"] for m in payload["messages"]))
        self.assertTrue(all("Dừng/chốt thử" in m["text"] for m in payload["messages"]))
        self.assertTrue(all(len(m["text"].splitlines()) <= 15 for m in payload["messages"]))

    @unittest.skipUnless((STRUCTURE_FIB / "independent-money-verification.json").exists(), "finished structure-Fib authored-level audit not available")
    def test_structure_fib_keeps_original_levels_and_no_session_alert_warning(self):
        payload = reports.prepare(STRUCTURE_FIB / "summary.json", STRUCTURE_FIB / "independent-money-verification.json", "Cấu trúc + Fibonacci", "structure-fib-rr")
        for message in payload["messages"]:
            self.assertIn("Mốc giá gốc; giả lập khớp lệnh", message["text"])
            self.assertIn("Nguồn ra 06/07; đo lại kỳ cũ", message["text"])
            self.assertIn("Chưa phải kết quả tài khoản gốc", message["text"])
            self.assertNotIn("Cờ báo điểm vào gốc luôn tắt", message["text"])
            self.assertNotIn("Dừng/chốt thử", message["text"])
            self.assertLessEqual(len(message["text"].splitlines()), 15)


    @unittest.skipUnless((CHANNEL / "independent-money-verification.json").exists(), "finished channel audit not available")
    def test_channel_keeps_authored_exits_losses_and_separate_added_stop(self):
        payload = reports.prepare(CHANNEL / "summary.json", CHANNEL / "independent-money-verification.json", "Channel Continuation", "channel-continuation")
        btc, gold = (m["text"] for m in payload["messages"])
        for value in ("+23.98", "66.7%", "+1.27", "-4.92"):
            self.assertIn(value, btc)
        for value in ("-38.97", "+23.10", "-10.60", "212.45"):
            self.assertIn(value, gold)
        self.assertIn("không thêm dừng lỗ", btc)
        self.assertIn("15ph thêm dừng thử", gold)
        self.assertIn("5ph: 2 lệnh", gold)
        self.assertIn("1giờ: 0 lệnh", gold)
        self.assertIn("Kết quả", btc)
        self.assertIn("Khá", btc)
        self.assertIn("Lãi yếu", btc)
        self.assertIn("Chưa rõ", btc)
        self.assertIn("Sụt lớn", gold)
        for message in payload["messages"]:
            self.assertIn("Nguồn ra 24/07; đo lại kỳ cũ", message["text"])
            self.assertIn("Chưa phải kết quả tài khoản gốc", message["text"])
            self.assertLessEqual(len(message["text"].splitlines()), 15)

    @unittest.skipUnless((CHANNEL / "independent-money-verification.json").exists(), "finished channel audit not available")
    def test_channel_rejects_mislabelled_extra_stop(self):
        from unittest.mock import patch
        original_read = reports.read

        def changed_stop(path):
            value = original_read(path)
            if path.name == "channel-continuation_BTCUSDm_m1_AUTHOR_MOVE_validation.json":
                value = copy.deepcopy(value)
                value["extra_stop"] = 1.0
            return value

        with patch.object(reports, "read", side_effect=changed_stop):
            with self.assertRaisesRegex(ValueError, "CHANNEL_EXTRA_STOP_MISMATCH"):
                reports.prepare(CHANNEL / "summary.json", CHANNEL / "independent-money-verification.json", "Channel Continuation", "channel-continuation")

    @unittest.skipUnless((CHANNEL / "independent-money-verification.json").exists(), "finished channel audit not available")
    def test_channel_rejects_wrong_original_target_kind(self):
        from unittest.mock import patch
        original_read = reports.read

        def changed_target(path):
            value = original_read(path)
            if path.name == "channel-continuation_BTCUSDm_m1_AUTHOR_MOVE_validation.json":
                value = copy.deepcopy(value)
                value["trades"][0]["author_target_kind"] = "width"
            return value

        with patch.object(reports, "read", side_effect=changed_target):
            with self.assertRaisesRegex(ValueError, "CHANNEL_TARGET_OR_STOP_MISMATCH"):
                reports.prepare(CHANNEL / "summary.json", CHANNEL / "independent-money-verification.json", "Channel Continuation", "channel-continuation")


    @unittest.skipUnless((FLAG / "independent-money-verification.json").exists(), "finished flag audit not available")
    def test_flag_original_close_warning_is_not_a_borrowed_hard_stop(self):
        payload = reports.prepare(FLAG / "summary.json", FLAG / "independent-money-verification.json", "Bull/bear Flag", "bull-bear-flag")
        self.assertEqual([m["market"] for m in payload["messages"]], ["BTC", "Vàng"])
        for message in payload["messages"]:
            self.assertIn("Mốc gốc; dừng theo cảnh báo nến đóng", message["text"])
            self.assertIn("Nguồn14/06; đo cũ, chưa phải kết quả tài khoản gốc", message["text"])
            self.assertIn("Kết quả", message["text"])
            self.assertNotIn("Dừng/chốt thử", message["text"])
            self.assertLessEqual(len(message["text"].splitlines()), 15)
        btc, gold = (m["text"] for m in payload["messages"])
        for value in ("-147.72", "+42.71", "-16.82", "+4.86", "Lỗ", "Chưa rõ"):
            self.assertIn(value, btc)
        for value in ("-504.24", "-190.23", "+155.21", "-179.41", "Lỗ lớn", "Sụt lớn", "Lãi yếu"):
            self.assertIn(value, gold)
        self.assertIn("Không đủ vốn: 1ph, 5ph, 1giờ", gold)
        self.assertIn("15ph: 18 lệnh", gold)
        self.assertIn("1giờ: 5 lệnh", gold)

    @unittest.skipUnless((FLAG / "independent-money-verification.json").exists(), "finished flag audit not available")
    def test_flag_added_exit_policy_blocks_reporting(self):
        from unittest.mock import patch
        original_read = reports.read

        def changed_exit(path):
            value = original_read(path)
            if path.name.startswith("bull-bear-flag_BTCUSDm_m1_") and path.name.endswith("_validation.json"):
                value = copy.deepcopy(value)
                value["additional_stop_or_target"] = True
            return value

        with patch.object(reports, "read", side_effect=changed_exit):
            with self.assertRaisesRegex(ValueError, "FLAG_CASE_POLICY_MISMATCH"):
                reports.prepare(FLAG / "summary.json", FLAG / "independent-money-verification.json", "Bull/bear Flag", "bull-bear-flag")


    @unittest.skipUnless((GIMMEE / "independent-money-verification.json").exists(), "finished Gimmee audit not available")
    def test_gimmee_labels_only_target_transfer_and_original_working_stop(self):
        payload = reports.prepare(GIMMEE / "summary.json", GIMMEE / "independent-money-verification.json", "Gimmee", "gimmee-original-stop")
        self.assertEqual([m["market"] for m in payload["messages"]], ["BTC", "Vàng"])
        for message in payload["messages"]:
            self.assertIn("Lệnh chờ/dừng gốc; chốt thử", message["text"])
            self.assertIn("Nguồn24/05; đo cũ, chưa kiểm sàn", message["text"])
            self.assertIn("Kết quả", message["text"])
            self.assertNotIn("Dừng/chốt thử", message["text"])
            self.assertLessEqual(len(message["text"].splitlines()), 15)

    @unittest.skipUnless((GIMMEE / "independent-money-verification.json").exists(), "finished Gimmee audit not available")
    def test_gimmee_changed_authored_stop_policy_blocks_reporting(self):
        from unittest.mock import patch
        original_read = reports.read
        def changed(path):
            value = original_read(path)
            if path.name.startswith("gimmee-original-stop_BTCUSDm_m1_") and path.name.endswith("_validation.json"):
                value = copy.deepcopy(value); value["original_entry_and_stop_preserved"] = False
            return value
        with patch.object(reports, "read", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "GIMMEE_CASE_POLICY_MISMATCH"):
                reports.prepare(GIMMEE / "summary.json", GIMMEE / "independent-money-verification.json", "Gimmee", "gimmee-original-stop")


    @unittest.skipUnless((EIGHTY / "independent-money-verification.json").exists(), "finished 80% Rule audit not available")
    def test_eighty_keeps_losses_and_small_closed_observation_scope(self):
        payload = reports.prepare(EIGHTY / "summary.json", EIGHTY / "independent-money-verification.json", "80% Rule", "eighty-percent-rule")
        self.assertEqual([m["market"] for m in payload["messages"]], ["BTC", "Vàng"])
        for message in payload["messages"]:
            self.assertIn("Đích gốc; thoát theo cảnh báo nến đóng", message["text"])
            self.assertIn("Ít lệnh ở cả 4 khung", message["text"])
            self.assertIn("Chỉ đo dấu nến đóng; chưa kiểm giữa nến", message["text"])
            self.assertIn("Chưa kiểm sàn; trọng số là số báo giá", message["text"])
            self.assertNotIn("Dừng/chốt thử", message["text"])
            self.assertLessEqual(len(message["text"].splitlines()), 15)
        for value in ("-3.10", "-5.28", "-4.12", "-12.54", "Lỗ"):
            self.assertIn(value, payload["messages"][0]["text"])
        for value in ("+52.74", "+31.55", "+33.85", "+112.40", "Chưa rõ"):
            self.assertIn(value, payload["messages"][1]["text"])

    @unittest.skipUnless((EIGHTY / "independent-money-verification.json").exists(), "finished 80% Rule audit not available")
    def test_eighty_blocks_added_exit_policy(self):
        from unittest.mock import patch
        original_read = reports.read
        def changed(path):
            value = original_read(path)
            if path.name.startswith("eighty-percent-rule_BTCUSDm_m1_") and path.name.endswith("_validation.json"):
                value = copy.deepcopy(value); value["additional_stop_or_target"] = True
            return value
        with patch.object(reports, "read", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "EIGHTY_CASE_POLICY_MISMATCH"):
                reports.prepare(EIGHTY / "summary.json", EIGHTY / "independent-money-verification.json", "80% Rule", "eighty-percent-rule")

    @unittest.skipUnless((EIGHTY / "independent-money-verification.json").exists(), "finished 80% Rule audit not available")
    def test_eighty_warning_cannot_be_labelled_a_price_stop(self):
        from unittest.mock import patch
        original_read = reports.read
        def changed(path):
            value = original_read(path)
            if path.name.startswith("eighty-percent-rule_BTCUSDm_m1_") and path.name.endswith("_validation.json"):
                value = copy.deepcopy(value); value["trades"][0]["stop"] = 100.
            return value
        with patch.object(reports, "read", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "EIGHTY_ADDED_PRICE_STOP"):
                reports.prepare(EIGHTY / "summary.json", EIGHTY / "independent-money-verification.json", "80% Rule", "eighty-percent-rule")

    @unittest.skipUnless((EIGHTY / "independent-money-verification.json").exists(), "finished 80% Rule audit not available")
    def test_eighty_wrong_indicator_cannot_use_the_new_audit(self):
        with self.assertRaisesRegex(ValueError, "EIGHTY_INDICATOR_MISMATCH"):
            reports.prepare(EIGHTY / "summary.json", EIGHTY / "independent-money-verification.json", "80% Rule", "three-bar-reversal")


if __name__ == "__main__":
    unittest.main(verbosity=2)
