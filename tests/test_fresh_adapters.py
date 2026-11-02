import json
from datetime import datetime, timedelta

import polars as pl
import pytest

from nna.data import adapters


@pytest.fixture
def processed(tmp_path, monkeypatch):
    monkeypatch.setattr(adapters, "PROCESSED", tmp_path)
    return tmp_path


def test_seal_keeps_rows_aligned_and_removes_labels(processed):
    df = pl.DataFrame({"t": [1, 2, 3], "src": [0, 1, 2], "dst": [1, 2, 3], "amount_usd": [1.0, 2.0, 3.0], "fmt": ["a", "a", "a"], "label": [0, 1, 1],
                       "pattern": [None, "CYCLE", "CYCLE"], "attempt": [-1, 7, 7]}).with_columns(pl.col("label").cast(pl.Int8), pl.col("attempt").cast(pl.Int32),
                                                                                                  pl.col("pattern").cast(pl.Categorical))
    out = adapters.seal(df, "fresh_tx_x")
    assert out["label"].sum() == 0 and out["attempt"].to_list() == [-1, -1, -1] and out["pattern"].null_count() == 3
    assert pl.read_parquet(processed / "fresh_tx_x.parquet").equals(out)
    lab = pl.read_parquet(processed / "fresh_tx_x_labels.parquet")
    assert lab["label"].to_list() == [0, 1, 1] and lab["attempt"].to_list() == [-1, 7, 7]


def test_tide_generated_matches_attempts_and_seals(processed, tmp_path):
    d = tmp_path / "gen"
    d.mkdir()
    t0 = datetime(2025, 1, 1)
    rows = [("a", "b", "transaction", "10", "USD", "False", t0), ("c", "d", "transaction", "20", "USD", "True", t0 + timedelta(minutes=5)),
            ("d", "e", "transaction", "18", "EUR", "True", t0 + timedelta(minutes=9)), ("x", "y", "transaction", "5", "USD", "True", t0 + timedelta(minutes=11)),
            ("o", "p", "ownership", "", "", "False", t0)]
    pl.DataFrame({"src": [r[0] for r in rows], "dest": [r[1] for r in rows], "edge_type": [r[2] for r in rows], "amount": [r[3] for r in rows], "currency": [r[4] for r in rows],
                  "is_fraudulent": [r[5] for r in rows], "timestamp": [r[6].strftime("%Y-%m-%d %H:%M:%S") for r in rows], "transaction_type": ["T"] * 5}).write_csv(d / "generated_transactions.csv")
    tx = [{"src": "c", "dest": "d", "timestamp": (t0 + timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S.%f")}, {"src": "d", "dest": "e", "timestamp": (t0 + timedelta(minutes=9)).strftime("%Y-%m-%d %H:%M:%S")}]
    (d / "generated_patterns.json").write_text(json.dumps({"metadata": {}, "patterns": [{"pattern_type": "UTurn", "transactions": tx}]}))
    out = adapters.tide_generated("t", d)
    assert out.height == 4 and out["label"].sum() == 0
    lab = pl.read_parquet(processed / "fresh_tx_t_labels.parquet")
    assert lab["label"].to_list() == [0, 1, 1, 1]
    assert lab["attempt"].to_list() == [-1, 0, 0, -1]
    assert lab["pattern"].cast(pl.Utf8).to_list() == [None, "UTurn", "UTurn", "FRAUD"]


def test_eth_stream_filters_and_keeps_chain_order(processed, tmp_path):
    t = datetime(2019, 1, 1)
    day = pl.DataFrame({"block_number": [2, 1, 1, 3, 4], "transaction_index": [0, 1, 0, 0, 0], "block_timestamp": [t + timedelta(minutes=2), t, t, t + timedelta(minutes=3), t + timedelta(minutes=4)],
                        "from_address": ["0xA", "0xb", "0xc", "0xd", "0xe"], "to_address": ["0xB", "0xc", "0xd", "0xd", None], "value": [1e18, 2e18, 3e18, 4e18, 5e18], "receipt_status": [1, 1, 0, 1, 1],
                        "input": ["0x"] * 5})
    f = tmp_path / "d.parquet"
    day.write_parquet(f)
    out = adapters.eth_stream("c", [f])
    assert out["amount_usd"].to_list() == [2.0, 1.0]  # failed, self-loop and contract creation removed; block order kept
    assert out["label"].sum() == 0 and out["t"].to_list() == [0, 2]
    p = adapters.seal_account_labels("c", ["0XA ", "0xZZ"])
    acc = pl.read_parquet(processed / "fresh_eth_c_accounts.parquet")
    assert pl.read_parquet(p)["id"].to_list() == acc.filter(pl.col("key") == "0xa")["id"].to_list()


def _amlgentex_log(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    (raw / "amlgentex" / "n").mkdir(parents=True)
    monkeypatch.setattr(adapters, "RAW", raw)
    n = 2000
    pl.DataFrame({"step": [0] * n, "type": ["TRANSFER"] * n, "nameOrig": list(range(n)), "nameDest": list(range(1, n + 1)), "bankOrig": ["a"] * n, "bankDest": ["a"] * n, "amount": [1.0] * n,
                  "isSAR": [0] * (n - 100) + [1] * 100, "modelType": [10] * (n - 100) + [1] * 100, "patternID": [0] * (n - 100) + [5] * 100}).write_parquet(raw / "amlgentex" / "n" / "tx_log.parquet")


def test_amlgentex_generator_order_is_unchanged_and_late_in_the_day(processed, tmp_path, monkeypatch):
    _amlgentex_log(tmp_path, monkeypatch)
    d = adapters.amlgentex("n")
    assert d.filter(pl.col("label") == 1)["t"].min() >= 1368  # the alert rows come last, so they fall into the last hour


def test_amlgentex_fresh_spreads_the_alert_rows_over_the_day_and_seals(processed, tmp_path, monkeypatch):
    _amlgentex_log(tmp_path, monkeypatch)
    out = adapters.amlgentex_fresh("n")
    assert out["label"].sum() == 0
    lab = pl.read_parquet(processed / "fresh_tx_n_labels.parquet")
    pos_t = out["t"].filter(lab["label"] == 1)
    assert lab["label"].sum() == 100 and pos_t.min() < 300 and pos_t.max() > 1100
    assert out["t"].is_sorted()

