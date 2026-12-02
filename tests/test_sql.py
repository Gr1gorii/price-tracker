"""The SQL analysis (sql/) must agree with the Python checker and with the published numbers."""
import json
from pathlib import Path

import duckdb
import pytest

SQL = Path("sql")
NUMBERS = Path("docs/report_numbers.json")
pytestmark = pytest.mark.skipif(not NUMBERS.exists() or not any(Path("data/observations").glob("*/*.parquet")),
                                reason="needs the collected data and docs/report_numbers.json")


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect()
    c.execute((SQL / "00_views.sql").read_text())
    return c


@pytest.fixture(scope="module")
def published():
    return json.loads(NUMBERS.read_text())


def query(con, name):
    return con.execute((SQL / name).read_text()).df()


def test_daily_view_has_one_row_per_product_and_day(con):
    dup = con.execute("SELECT count(*) - count(DISTINCT url || '|' || day) FROM daily").fetchone()[0]
    assert dup == 0


def test_quality_checks_find_no_duplicates_or_bad_prices(con):
    q = query(con, "10_quality_checks.sql")
    assert (q.duplicate_url_run_rows == 0).all()
    assert (q.missing_or_non_positive_price == 0).all()


def test_scorecard_matches_the_report(con, published):
    card = query(con, "09_kpi_scorecard.sql").set_index("shop")
    view = published["shopper_view"]["black_friday"]
    for shop, row in card.iterrows():
        assert row.real_deal_rate_pct == pytest.approx(view[shop]["cheaper"], abs=0.05), shop
        if shop in published["claims"]:
            c = published["claims"][shop]
            assert row.labels_checked == c["labels"], shop
            assert row.label_integrity_pct == pytest.approx(100 - c["above_pct"], abs=0.05), shop


def test_black_friday_day_matches_the_report(con, published):
    days = query(con, "07_real_deals_by_day.sql")
    bf = days[days.day.astype(str).str.startswith("2026-11-27")].iloc[0]
    assert bf.products == published["shopper_view"]["black_friday"]["all"]["n"]
    assert bf.pct_cheaper == pytest.approx(published["shopper_view"]["black_friday"]["all"]["cheaper"], abs=0.05)


def test_label_table_matches_the_report(con, published):
    t = query(con, "03_black_week_labels.sql").set_index("shop")
    for shop in ["lookfantastic", "toyscenter", "notino", "tigota"]:
        c = published["claims"][shop]
        assert t.loc[shop, "labels"] == c["labels"]
        assert t.loc[shop, "median_real_pct"] == pytest.approx(c["real_median"], abs=0.05)
        assert t.loc[shop, "pct_above_30day_low"] == pytest.approx(c["above_pct"], abs=0.05)
