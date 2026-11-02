"""Adapters from raw benchmark files to the unified schema of nna.data.registry."""
from __future__ import annotations

import pickle
from pathlib import Path

import numpy as np
import polars as pl

from nna.data.registry import PROCESSED

RAW = PROCESSED.parent / "raw"

# Approximate USD value of SAML-D currencies (2022-23 averages). SAML-D has a single amount
# column, so rates cannot be estimated from the data as for IBM-style files.
SAMLD_USD = {"UK pounds": 1.24, "Euro": 1.06, "US dollar": 1.0, "Dirham": 0.272, "Albanian lek": 0.0096,
             "Indian rupee": 0.0121, "Mexican Peso": 0.056, "Moroccan dirham": 0.098, "Naira": 0.0018,
             "Pakistani rupee": 0.0039, "Swiss franc": 1.08, "Turkish lira": 0.044, "Yen": 0.0072}


# Approximate 2025 USD rates for ISO codes used by Tide (BSD, BMD, BZD, BBD, XCD are pegs).
ISO_USD = {"USD": 1.0, "EUR": 1.08, "GBP": 1.27, "CHF": 1.13, "JPY": 0.0066, "HKD": 0.128, "SGD": 0.74,
           "AED": 0.272, "BSD": 1.0, "BMD": 1.0, "BZD": 0.5, "BBD": 0.5, "XCD": 0.37, "SCR": 0.072, "VUV": 0.0084}


def finalize(df: pl.DataFrame, name: str, account_labels: pl.DataFrame | None = None) -> pl.DataFrame:
    """df needs: t (minutes, any origin), src_key, dst_key, amount_usd, fmt, label, pattern (optional: attempt)."""
    keys = pl.concat([df["src_key"].cast(pl.Utf8), df["dst_key"].cast(pl.Utf8)]).unique().sort()
    k2i = pl.DataFrame({"key": keys, "id": np.arange(len(keys), dtype=np.int32)})
    out = (
        df.with_columns(pl.col("src_key").cast(pl.Utf8), pl.col("dst_key").cast(pl.Utf8))
        .join(k2i.rename({"key": "src_key", "id": "src"}), on="src_key")
        .join(k2i.rename({"key": "dst_key", "id": "dst"}), on="dst_key")
        .with_columns((pl.col("t") - pl.col("t").min()).alias("t"))
        .select(pl.col("t").cast(pl.Int64), "src", "dst", pl.col("amount_usd").cast(pl.Float64),
                pl.col("fmt").cast(pl.Utf8).cast(pl.Categorical), pl.col("label").cast(pl.Int8),
                pl.col("pattern").cast(pl.Utf8).cast(pl.Categorical),
                pl.col("attempt").cast(pl.Int32) if "attempt" in df.columns else pl.lit(-1, dtype=pl.Int32).alias("attempt"))
        .sort("t", maintain_order=True)
    )
    PROCESSED.mkdir(parents=True, exist_ok=True)
    out.write_parquet(PROCESSED / f"{name}.parquet", compression="zstd")
    k2i.write_parquet(PROCESSED / f"{name}_accounts.parquet", compression="zstd")
    if account_labels is not None:
        (account_labels.with_columns(pl.col("key").cast(pl.Utf8)).join(k2i, on="key")
         .select("id", pl.col("label").cast(pl.Int8)).write_parquet(PROCESSED / f"{name}_account_labels.parquet"))
    return out


def _minutes(ts: pl.Expr) -> pl.Expr:
    return (ts.dt.epoch("s") // 60).cast(pl.Int64)


def samld() -> pl.DataFrame:
    raw = pl.read_csv(RAW / "samld" / "SAML-D.csv", schema_overrides={"Sender_account": pl.Utf8,
                                                                     "Receiver_account": pl.Utf8})
    missing = set(raw["Payment_currency"].unique()) - SAMLD_USD.keys()
    if missing:
        raise ValueError(f"no USD rate for {sorted(missing)}")
    df = raw.select(
        _minutes((pl.col("Date") + " " + pl.col("Time")).str.strptime(pl.Datetime, "%Y-%m-%d %H:%M:%S")).alias("t"),
        pl.col("Sender_account").alias("src_key"), pl.col("Receiver_account").alias("dst_key"),
        (pl.col("Amount") * pl.col("Payment_currency").replace_strict(SAMLD_USD)).alias("amount_usd"),
        pl.col("Payment_type").alias("fmt"), pl.col("Is_laundering").alias("label"),
        pl.when(pl.col("Is_laundering") == 1).then(pl.col("Laundering_type")).alias("pattern"),
    )
    return finalize(df, "samld")


def paysim() -> pl.DataFrame:
    raw = pl.read_csv(next((RAW / "paysim").glob("*.csv")))
    df = raw.select(  # balance columns dropped: they leak the label (fraudulent rows are reverted)
        (pl.col("step") * 60).alias("t"), pl.col("nameOrig").alias("src_key"), pl.col("nameDest").alias("dst_key"),
        pl.col("amount").alias("amount_usd"), pl.col("type").alias("fmt"), pl.col("isFraud").alias("label"),
        pl.when(pl.col("isFraud") == 1).then(pl.lit("FRAUD")).alias("pattern"),
    )
    return finalize(df, "paysim")


def tide(variant: str) -> pl.DataFrame:
    raw = pl.read_csv(RAW / "tide" / f"generated_transactions_{variant}.csv", infer_schema_length=0)
    raw = raw.filter(pl.col("edge_type") == "transaction")
    missing = set(raw["currency"].unique()) - ISO_USD.keys()
    if missing:
        raise ValueError(f"no USD rate for {sorted(missing)}")
    df = raw.select(
        # a minority of rows carry microseconds; the first 19 characters are always "%Y-%m-%d %H:%M:%S"
        _minutes(pl.col("timestamp").str.slice(0, 19).str.strptime(pl.Datetime, "%Y-%m-%d %H:%M:%S")).alias("t"),
        pl.col("src").alias("src_key"), pl.col("dest").alias("dst_key"),
        (pl.col("amount").cast(pl.Float64) * pl.col("currency").replace_strict(ISO_USD)).alias("amount_usd"),
        pl.col("transaction_type").alias("fmt"), (pl.col("is_fraudulent") == "True").cast(pl.Int8).alias("label"),
        pl.when(pl.col("is_fraudulent") == "True").then(pl.lit("FRAUD")).alias("pattern"),
    )
    return finalize(df, f"tide_{variant}")


def elliptic() -> pl.DataFrame:
    base = RAW / "elliptic" / "elliptic_bitcoin_dataset"
    feats = (pl.scan_csv(base / "elliptic_txs_features.csv", has_header=False, infer_schema_length=0)
             .select(pl.nth(0).alias("tx"), pl.nth(1).cast(pl.Int64).alias("step")).collect())
    edges = pl.read_csv(base / "elliptic_txs_edgelist.csv", schema_overrides={"txId1": pl.Utf8, "txId2": pl.Utf8})
    cls = pl.read_csv(base / "elliptic_txs_classes.csv", schema_overrides={"txId": pl.Utf8, "class": pl.Utf8})
    step = feats.select(pl.col("tx").cast(pl.Utf8), "step")
    df = (edges.join(step.rename({"tx": "txId1"}), on="txId1")
          # one Elliptic time step (~2 weeks, edges have no finer time) is mapped to one "day"
          .select(((pl.col("step") - 1) * 1440).alias("t"), pl.col("txId1").alias("src_key"),
                  pl.col("txId2").alias("dst_key"), pl.lit(float("nan")).alias("amount_usd"),
                  pl.lit("btc").alias("fmt"), pl.lit(0).alias("label"), pl.lit(None, dtype=pl.Utf8).alias("pattern")))
    acc = cls.select(pl.col("txId").alias("key"), (pl.col("class") == "1").cast(pl.Int8).alias("label"))
    return finalize(df, "elliptic", account_labels=acc)


def eth_phishing() -> pl.DataFrame:
    """XBlock MultiDiGraph pickle -> edge list; node attribute isp = 1 for phishing addresses."""
    path = next((RAW / "eth_phishing").rglob("MulDiGraph.pkl"))
    with open(path, "rb") as f:
        g = pickle.load(f)
    src, dst, amt, ts = [], [], [], []
    for u, v, data in g.edges(data=True):
        src.append(u); dst.append(v); amt.append(float(data.get("amount", np.nan))); ts.append(int(data["timestamp"]))
    labels = [(n, int(a.get("isp", 0))) for n, a in g.nodes(data=True)]
    del g
    df = pl.DataFrame({"t": np.array(ts, dtype=np.int64) // 60, "src_key": src, "dst_key": dst, "amount_usd": amt,
                       "fmt": "eth", "label": 0, "pattern": None})
    acc = pl.DataFrame({"key": [n for n, _ in labels], "label": [y for _, y in labels]})
    return finalize(df, "eth_phishing", account_labels=acc)


# AMLSim / AMLGentex alert type ids (modelType of SAR transactions)
AMLGENTEX_TYPES = {1: "FAN-OUT", 2: "FAN-IN", 3: "CYCLE", 4: "BIPARTITE", 5: "STACK", 6: "RANDOM",
                   7: "SCATTER-GATHER", 8: "GATHER-SCATTER"}


def amlgentex(name: str, order: str = "generator", out_name: str | None = None) -> pl.DataFrame:
    """AMLGentex transaction log (data/raw/amlgentex/<name>/tx_log.parquet), account-to-account transfers only.

    Income from outside the bank ('source') and spending outside it ('sink') are single pseudo-accounts
    in the log and are dropped, as are the initial balances. The log has daily steps; transactions of a
    step are spread uniformly over its 1440 minutes in generator order, which keeps causal order.
    order="shuffled" (E1, docs/PLAN_v4.md) uses a random order within each step instead; the generator writes
    the alert transactions after all normal ones of the step, so its order can place them late in the day.
    """
    if order not in ("generator", "shuffled"):
        raise ValueError(order)
    raw = pl.read_parquet(RAW / "amlgentex" / name / "tx_log.parquet")
    d = raw.filter((pl.col("type") != "INITALBALANCE") & (pl.col("nameOrig") >= 0) & (pl.col("nameDest") >= 0)
                   & (pl.col("bankOrig") != "source") & (pl.col("bankDest") != "sink"))
    rank = pl.int_range(pl.len()).shuffle(seed=0) if order == "shuffled" else pl.int_range(pl.len())
    d = d.with_columns(rank.over("step").alias("_i"), pl.len().over("step").alias("_n"))
    sar = pl.col("isSAR") == 1
    df = d.select(
        (pl.col("step").cast(pl.Int64) * 1440 + (pl.col("_i") * 1440 // pl.col("_n"))).alias("t"),
        pl.col("nameOrig").cast(pl.Utf8).alias("src_key"), pl.col("nameDest").cast(pl.Utf8).alias("dst_key"),
        pl.col("amount").alias("amount_usd"), pl.col("type").cast(pl.Utf8).alias("fmt"),
        pl.col("isSAR").alias("label"),
        pl.when(sar).then(pl.col("modelType").replace_strict(AMLGENTEX_TYPES, default=None)).alias("pattern"),
        pl.when(sar).then(pl.col("patternID")).otherwise(-1).alias("attempt"),
    )
    return finalize(df, f"amlgentex_{out_name or name}")
