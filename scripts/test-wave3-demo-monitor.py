import copy
import unittest
from wave3_demo_monitor import health, summarize, metrics

def fixture():
    h=dict(complete=True,version="v",account_key="unit",utc_ms=100000,alive=1,account_demo=1,
           connected=1,runtime_healthy=1,state_healthy=1,log_healthy=1,synchronized=1,last_reconcile_ms=100000,
           blocked=0,xau_positions=0,xau_orders=0,demo_auto_enabled=1,active=0,broker_exists=0,market_open=0,quote_ms=0)
    m=dict(version="v",dataset_kind="FORWARD_DEMO",account_key="unit",mode="DEMO_AUTO",enabled_utc_ms=1000,forward_start_ms=1000)
    return dict(meta=m,heartbeat=h,events=[],baskets=[],sim=[],state={"active":0},test=False)

class MonitorTest(unittest.TestCase):
    def test_closed_market_healthy(self):
        self.assertEqual(health(fixture(),100001)["status"],"OK")
    def test_history_wait_not_reported_as_ready(self):
        d=fixture();d["heartbeat"]["data_status"]="WAITING_HISTORY"
        self.assertIn("HISTORY_OR_RUNTIME_NOT_READY",health(d,100001)["issues"])
    def test_real_account(self):
        d=fixture();d["heartbeat"]["account_demo"]=0
        self.assertIn("ACCOUNT_NOT_DEMO",health(d,100001)["issues"])
    def test_disabled_not_ok(self):
        d=fixture();d["heartbeat"]["demo_auto_enabled"]=0
        self.assertIn("DEMO_AUTO_NOT_ENABLED",health(d,100001)["issues"])
    def test_stale_reconciliation(self):
        d=fixture();d["heartbeat"]["last_reconcile_ms"]=0
        self.assertIn("RECONCILIATION_STALE",health(d,100001)["issues"])
    def test_unknown_position(self):
        d=fixture();d["heartbeat"]["broker_exists"]=1;d["heartbeat"]["xau_positions"]=1
        self.assertIn("UNTRACKED_POSITION",health(d,100001)["issues"])
    def test_stale_heartbeat(self):
        self.assertIn("HEARTBEAT_STALE",health(fixture(),200000)["issues"])
    def test_runner_stop_and_volume(self):
        d=fixture();h=d["heartbeat"]
        h.update(active=1,broker_exists=1,position_id=7,broker_id=7,broker_sl=0,state_sl=95,partial_done=1,broker_volume=.04,runner_volume=.03)
        issues=health(d,100001)["issues"]
        self.assertIn("STOP_MISMATCH",issues);self.assertIn("PARTIAL_VOLUME_MISMATCH",issues)
    def test_no_sample_not_zero_expectancy(self):
        r=summarize(fixture())
        self.assertIsNone(r["by_side"]["BUY"]["mean_R"])
        self.assertIsNone(r["by_side"]["SELL"]["DD"])
    def test_test_data_never_meets_milestone(self):
        d=fixture();d["test"]=True
        self.assertEqual(summarize(d)["conclusion"],"TEST_DATA_ONLY")
        self.assertFalse(any(summarize(d)["checkpoints"].values()))
    def test_drawdown_includes_first_loss(self):
        rows=[dict(signal_id=str(i),exit_ms=str(i),net_R=str(r)) for i,r in enumerate([-1,2,-3,1])]
        self.assertEqual(metrics(rows)["DD"],3)
    def test_order_reject_count_not_doubled(self):
        d=fixture();d["events"]=[dict(event="ORDER_REJECT",event_id="s|A1|RESPONSE"),dict(event="ORDER_REJECT",event_id="s|A1|FAIL")]
        self.assertEqual(summarize(d)["errors"]["ORDER_REJECT"],1)
    def opened(self):
        d=fixture()
        d["heartbeat"].update(active=1,broker_exists=1,xau_positions=1,position_id=7,broker_id=7,
                              broker_sl=95,state_sl=95,partial_done=0,broker_volume=.30,runner_volume=.09,pending=0)
        d["state"].update(active=1,side=1,hit2_ms=95000,partial_attempts=0,stop_attempts=0,desired_sl=95)
        return d
    def test_partial_retry_failure_survives_event_age(self):
        d=self.opened();d["state"]["partial_attempts"]=3
        d["events"]=[dict(event="PARTIAL_CLOSE_FAIL",utc_ms="1000")]
        self.assertIn("PARTIAL_RETRY_LIMIT",health(d,100001)["issues"])
    def test_stop_retry_failure_buy_and_sell(self):
        for side,desired in [(1,105),(-1,85)]:
            d=self.opened();d["heartbeat"].update(partial_done=1,broker_volume=.09)
            d["state"].update(side=side,desired_sl=desired,stop_attempts=3)
            self.assertIn("STOP_RETRY_LIMIT",health(d,100001)["issues"])
    def test_successful_partial_clears_failure(self):
        d=self.opened();d["state"]["partial_attempts"]=3
        d["heartbeat"].update(partial_done=1,broker_volume=.09)
        self.assertEqual(health(d,100001)["status"],"OK")
    def test_confirmed_stop_clears_failure(self):
        d=self.opened();d["state"].update(desired_sl=105,stop_attempts=3)
        d["heartbeat"].update(partial_done=1,broker_volume=.09,broker_sl=105,state_sl=105)
        self.assertEqual(health(d,100001)["status"],"OK")
    def test_execution_failure_is_separate_but_cash_is_not_lost(self):
        d=fixture();d["events"]=[dict(event="REAL_ENTRY",signal_id="bad",slippage_price="",spread=""),dict(event="REAL_EXIT",signal_id="bad",slippage_price="",spread="")]
        d["baskets"]=[dict(signal_id="bad",side="BUY",fill_ms="2000",exit_ms="3000",net_R="-0.4",net_money="-10",execution_issue="INVALID_FILLED_RISK_OR_H70")]
        r=summarize(d)
        self.assertEqual(r["completed"],0)
        self.assertEqual(r["completed_including_execution_issues"],1)
        self.assertEqual(r["cash_net_money"],-10)
        self.assertEqual(r["execution_issues"][0]["net_R"],"-0.4")
        self.assertEqual(r["all_execution_by_side"]["BUY"]["total_R"],-.4)
        self.assertEqual(r["cash_by_side"]["BUY"],-10)
        self.assertFalse(any(r["checkpoints"].values()))
    def test_legacy_complete_trade_is_still_counted(self):
        d=fixture();d["events"]=[dict(event="REAL_ENTRY",signal_id="ok",slippage_price="",spread=""),dict(event="REAL_EXIT",signal_id="ok",slippage_price="",spread="")]
        d["baskets"]=[dict(signal_id="ok",side="SELL",fill_ms="2000",exit_ms="3000",net_R="1.4",net_money="35")]
        r=summarize(d)
        self.assertEqual(r["completed"],1);self.assertEqual(r["cash_net_money"],35)
        self.assertEqual(r["execution_issues"],[])

if __name__=="__main__":
    unittest.main(verbosity=2)
