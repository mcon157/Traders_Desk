from desk.importers.robinhood_csv import link_plans, parse_activity_csv
from desk.models import DecisionRecord, OrderTicket

# Format of Robinhood's account activity report (newest first, trailing disclaimer line).
# Values are made up for the test.
CSV = '''"Activity Date","Process Date","Settle Date","Instrument","Description","Trans Code","Quantity","Price","Amount"
"12/2/2026","12/2/2026","12/3/2026","MP","MP Materials","Sell","50","$61.20","$3,060.00"
"12/2/2026","12/2/2026","12/3/2026","MP","MP Materials","Buy","50","$60.00","($3,000.00)"
"12/1/2026","12/1/2026","12/1/2026","","Interest Payment","INT","","","$0.12"
"12/1/2026","12/1/2026","12/2/2026","OKLO","OKLO 12/19/2026 Call $80.00","BTO","2","$3.10","($620.00)"
"12/1/2026","12/1/2026","12/2/2026","OKLO","OKLO 12/19/2026 Call $80.00","STC","2","$2.60","$520.00"
"","","","","The data provided is for informational purposes only.","","","",""
'''


def test_parse(tmp_path):
    p = tmp_path / "activity.csv"
    p.write_text(CSV)
    fills = parse_activity_csv(p)
    assert [f.side for f in fills] == ["STC", "BTO", "buy", "sell"]  # chronological, non-trades dropped
    buy = fills[2]
    assert buy.symbol == "MP" and buy.qty == 50 and buy.price == 60.0
    assert fills[0].asset_type == "option" and "Call" in fills[0].contract
    again = parse_activity_csv(p)
    assert [f.fill_id for f in fills] == [f.fill_id for f in again]  # stable ids -> re-import dedupes


def test_link_plan(tmp_path):
    p = tmp_path / "activity.csv"
    p.write_text(CSV)
    fills = parse_activity_csv(p)
    plan = OrderTicket(symbol="MP", side="buy", qty=50, entry_type="market", entry_price=60, stop_price=59,
                       target_price=63, source="human", decision=DecisionRecord(setup="x", thesis="y"),
                       created_at="2026-12-02T09:31:00")
    assert link_plans(fills, [plan]) == 1
    assert fills[2].ticket_id == plan.id
