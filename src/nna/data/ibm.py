"""Loading and normalisation of the IBM AMLworld transaction datasets.

Raw files (Kaggle: ealtman2019/ibm-transactions-for-anti-money-laundering-aml):
  <split>_Trans.csv     one row per transaction
  <split>_Patterns.txt  laundering attempts, delimited by BEGIN/END LAUNDERING ATTEMPT lines

The processed table has one row per transaction, sorted by time, with columns
  t          int64   minutes since the first transaction
  src, dst   int32   dense account ids (bank id + account number)
  amount_usd float64 paid amount converted to USD with rates estimated from the data
  currency   cat     payment currency
  fmt        cat     payment format (ACH, Cheque, ...)
  label      int8    Is Laundering
  pattern    cat     laundering typology for labelled rows that belong to an attempt, else null
  attempt    int32   attempt id (-1 if none)
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import polars as pl

RAW_COLUMNS = [
    "timestamp", "from_bank", "from_account", "to_bank", "to_account",
    "amount_received", "receiving_currency", "amount_paid", "payment_currency",
    "payment_format", "is_laundering",
]

_BEGIN = re.compile(r"BEGIN LAUNDERING ATTEMPT - ([A-Z\-]+)")


def read_raw_transactions(path: Path) -> pl.DataFrame:
    return pl.read_csv(
        path,
        has_header=True,
        new_columns=RAW_COLUMNS,
        schema_overrides={"from_bank": pl.Utf8, "to_bank": pl.Utf8},
    )


def parse_patterns(path: Path) -> pl.DataFrame:
    """Return one row per laundering transaction listed in the patterns file."""
    rows: list[list[str]] = []
    pattern, attempt = None, -1
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            m = _BEGIN.match(line)
            if m:
                pattern, attempt = m.group(1), attempt + 1
                continue
            if line.startswith("END LAUNDERING ATTEMPT"):
                pattern = None
                continue
            if pattern is not None:
                rows.append(line.split(",") + [pattern, str(attempt)])
    df = pl.DataFrame(rows, schema=RAW_COLUMNS + ["pattern", "attempt"], orient="row")
    return df.select(
        "timestamp", "from_bank", "from_account", "to_bank", "to_account",
        pl.col("amount_paid").cast(pl.Float64),
        "payment_currency",
        "pattern",
        pl.col("attempt").cast(pl.Int32),
    ).unique(subset=["timestamp", "from_bank", "from_account", "to_bank", "to_account",
                     "amount_paid", "payment_currency"], keep="first")


def estimate_usd_rates(df: pl.DataFrame, base: str = "US Dollar") -> dict[str, float]:
    """USD value of one unit of each currency, from cross-currency transactions.

    For a transaction paying X in currency A and receiving Y in currency B, the
    implied rate is Y/X (B per A). The median over transactions is robust to the
    few noisy rows. Rates are chained through USD.
    """
    cross = (
        df.filter(pl.col("payment_currency") != pl.col("receiving_currency"))
        .filter((pl.col("amount_paid") > 0) & (pl.col("amount_received") > 0))
        .with_columns((pl.col("amount_received") / pl.col("amount_paid")).alias("r"))
        .group_by("payment_currency", "receiving_currency")
        .agg(pl.col("r").median())
    )
    pair = {(a, b): r for a, b, r in cross.iter_rows()}
    rates = {base: 1.0}
    currencies = set(df["payment_currency"].unique()) | set(df["receiving_currency"].unique())
    for c in currencies:
        if c in rates:
            continue
        if (c, base) in pair:
            rates[c] = pair[(c, base)]
        elif (base, c) in pair:
            rates[c] = 1.0 / pair[(base, c)]
    missing = currencies - rates.keys()
    if missing:
        raise ValueError(f"no USD rate for {sorted(missing)}")
    return rates


def prepare(split: str, raw_dir: Path, out_dir: Path) -> pl.DataFrame:
    return prepare_ibm_schema(raw_dir / f"{split}_Trans.csv", out_dir, f"ibm_{split}",
                              patterns_path=raw_dir / f"{split}_Patterns.txt")


def prepare_ibm_schema(trans_path: Path, out_dir: Path, name: str, *, patterns_path: Path | None = None,
                       ts_format: str = "%Y/%m/%d %H:%M", base_currency: str = "US Dollar") -> pl.DataFrame:
    """Normalise any transaction file in the IBM AMLworld column layout (also used by TransXion)."""
    raw = read_raw_transactions(trans_path)
    rates = estimate_usd_rates(raw, base_currency)

    df = raw.with_columns(
        pl.col("timestamp").str.strptime(pl.Datetime, ts_format).alias("ts"),
        (pl.col("from_bank") + ":" + pl.col("from_account")).alias("src_key"),
        (pl.col("to_bank") + ":" + pl.col("to_account")).alias("dst_key"),
        (pl.col("amount_paid") * pl.col("payment_currency").replace_strict(rates)).alias("amount_usd"),
    )

    keys = pl.concat([df["src_key"], df["dst_key"]]).unique().sort()
    key_to_id = pl.DataFrame({"key": keys, "id": np.arange(len(keys), dtype=np.int32)})

    if patterns_path is not None:
        patterns = parse_patterns(patterns_path)
        df = df.join(
            patterns,
            on=["timestamp", "from_bank", "from_account", "to_bank", "to_account",
                "amount_paid", "payment_currency"],
            how="left",
        )
    else:
        df = df.with_columns(pl.lit(None, dtype=pl.Utf8).alias("pattern"), pl.lit(None, dtype=pl.Int32).alias("attempt"))

    t0 = df["ts"].min()
    out = (
        df.join(key_to_id.rename({"key": "src_key", "id": "src"}), on="src_key")
        .join(key_to_id.rename({"key": "dst_key", "id": "dst"}), on="dst_key")
        .select(
            ((pl.col("ts") - t0).dt.total_minutes()).cast(pl.Int64).alias("t"),
            "src", "dst", "amount_usd",
            pl.col("payment_currency").cast(pl.Categorical).alias("currency"),
            pl.col("payment_format").cast(pl.Categorical).alias("fmt"),
            pl.col("is_laundering").cast(pl.Int8).alias("label"),
            pl.col("pattern").cast(pl.Categorical),
            pl.col("attempt").fill_null(-1).cast(pl.Int32),
        )
        .sort("t", maintain_order=True)
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    out.write_parquet(out_dir / f"{name}.parquet", compression="zstd")
    key_to_id.write_parquet(out_dir / f"{name}_accounts.parquet", compression="zstd")
    pl.DataFrame({"currency": list(rates), "usd_per_unit": list(rates.values())}).write_csv(
        out_dir / f"{name}_fx.csv"
    )
    return out


def prepare_ibm_schema_lazy(trans_path: Path, out_dir: Path, name: str, *, patterns_path: Path | None = None,
                            ts_format: str = "%Y/%m/%d %H:%M", base_currency: str = "US Dollar",
                            sort_output: bool = True) -> None:
    """Memory-bounded variant of prepare_ibm_schema for the 30M+ row splits (streaming engine).

    sort_output=False keeps <name>.unsorted.parquet instead of sorting all rows in memory (the 180M-row
    Large splits are sorted per time segment later, see scripts/v3/segment_large.py)."""
    lf = pl.scan_csv(trans_path, has_header=True, new_columns=RAW_COLUMNS,
                     schema_overrides={"from_bank": pl.Utf8, "to_bank": pl.Utf8})
    cross = (lf.filter(pl.col("payment_currency") != pl.col("receiving_currency"))
             .filter((pl.col("amount_paid") > 0) & (pl.col("amount_received") > 0))
             .select("payment_currency", "receiving_currency",
                     (pl.col("amount_received") / pl.col("amount_paid")).alias("r"))
             .group_by("payment_currency", "receiving_currency").agg(pl.col("r").median())
             .collect(engine="streaming"))
    currencies = lf.select(pl.col("payment_currency").unique()).collect(engine="streaming")["payment_currency"]
    probe = pl.DataFrame({"payment_currency": cross["payment_currency"], "receiving_currency": cross["receiving_currency"],
                          "amount_paid": 1.0, "amount_received": cross["r"]})
    rates = estimate_usd_rates(probe.vstack(pl.DataFrame({"payment_currency": currencies, "receiving_currency": currencies,
                                                          "amount_paid": 1.0, "amount_received": 1.0})), base_currency)

    keyed = lf.with_columns((pl.col("from_bank") + ":" + pl.col("from_account")).alias("src_key"),
                            (pl.col("to_bank") + ":" + pl.col("to_account")).alias("dst_key"))
    keys = (pl.concat([keyed.select(pl.col("src_key").alias("key")), keyed.select(pl.col("dst_key").alias("key"))])
            .unique().collect(engine="streaming")["key"].sort())
    k2i = pl.DataFrame({"key": keys, "id": np.arange(len(keys), dtype=np.int32)})
    t0 = lf.select(pl.col("timestamp").str.strptime(pl.Datetime, ts_format).min()).collect()[0, 0]

    out = keyed
    if patterns_path is not None:
        out = out.join(parse_patterns(patterns_path).lazy(),
                       on=["timestamp", "from_bank", "from_account", "to_bank", "to_account",
                           "amount_paid", "payment_currency"], how="left")
    else:
        out = out.with_columns(pl.lit(None, dtype=pl.Utf8).alias("pattern"), pl.lit(None, dtype=pl.Int32).alias("attempt"))
    out = (out.join(k2i.lazy().rename({"key": "src_key", "id": "src"}), on="src_key")
           .join(k2i.lazy().rename({"key": "dst_key", "id": "dst"}), on="dst_key")
           .select(((pl.col("timestamp").str.strptime(pl.Datetime, ts_format) - t0).dt.total_minutes()).cast(pl.Int64).alias("t"),
                   "src", "dst",
                   (pl.col("amount_paid") * pl.col("payment_currency").replace_strict(rates, return_dtype=pl.Float64)).alias("amount_usd"),
                   pl.col("payment_currency").cast(pl.Categorical).alias("currency"),
                   pl.col("payment_format").cast(pl.Categorical).alias("fmt"),
                   pl.col("is_laundering").cast(pl.Int8).alias("label"),
                   pl.col("pattern").cast(pl.Categorical), pl.col("attempt").fill_null(-1).cast(pl.Int32)))
    tmp = out_dir / f"{name}.unsorted.parquet"
    out.sink_parquet(tmp, compression="zstd")
    if sort_output:
        pl.read_parquet(tmp).sort("t", maintain_order=True).write_parquet(out_dir / f"{name}.parquet", compression="zstd")
        tmp.unlink()
    k2i.write_parquet(out_dir / f"{name}_accounts.parquet", compression="zstd")
    pl.DataFrame({"currency": list(rates), "usd_per_unit": list(rates.values())}).write_csv(out_dir / f"{name}_fx.csv")


def load(split: str, processed_dir: Path) -> pl.DataFrame:
    return pl.read_parquet(processed_dir / f"ibm_{split}.parquet")
