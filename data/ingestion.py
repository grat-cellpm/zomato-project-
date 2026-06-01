"""
Data ingestion: Hugging Face Zomato dataset -> normalized Parquet snapshot.

Raw dataset schema (ManikaSaini/zomato-restaurant-recommendation, Kaggle-style CSV):
  url, address, name, online_order, book_table, rate, votes, phone, location,
  rest_type, dish_liked, cuisines, approx_cost(for two people), reviews_list,
  menu_item, listed_in(type), listed_in(city)
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import re
import tempfile
from pathlib import Path
from typing import Any

import pandas as pd

from config.logging_config import get_logger, setup_logging
from config.settings import PROJECT_ROOT, Settings, get_settings
from models.restaurant import BudgetTierValue, RestaurantRecord

logger = get_logger(__name__)

# Canonical field -> possible raw column name fragments (matched case-insensitively)
COLUMN_HINTS: dict[str, list[str]] = {
    "name": ["name"],
    "address": ["address"],
    "location": ["location"],
    "city": ["listed_in(city)", "listed_in (city)", "city", "listed_in_city"],
    "cuisines": ["cuisines"],
    "rate": ["rate", "rating"],
    "cost": [
        "approx_cost(for two people)",
        "approx cost(for two people)",
        "approx_cost",
        "cost_for_two",
        "average_cost",
    ],
    "online_order": ["online_order", "online order"],
    "book_table": ["book_table", "book table"],
    "rest_type": ["rest_type", "rest type"],
    "dish_liked": ["dish_liked", "dish liked"],
    "reviews_list": ["reviews_list", "reviews list"],
}

HIGHLIGHT_KEYWORDS = {
    "family-friendly": ["family", "kids", "child"],
    "quick service": ["quick", "fast", "delivery"],
    "fine dining": ["fine dining", "luxury", "premium"],
    "nightlife": ["bar", "pub", "brewery", "night"],
    "outdoor seating": ["outdoor", "rooftop", "terrace"],
}


def _normalize_col_name(col: str) -> str:
    return re.sub(r"\s+", " ", col.strip().lower())


def resolve_columns(df: pd.DataFrame) -> dict[str, str | None]:
    """Map canonical fields to actual dataframe column names."""
    normalized = {_normalize_col_name(c): c for c in df.columns}
    resolved: dict[str, str | None] = {}
    for field, hints in COLUMN_HINTS.items():
        found = None
        for hint in hints:
            key = _normalize_col_name(hint)
            if key in normalized:
                found = normalized[key]
                break
        if found is None:
            for ncol, original in normalized.items():
                if any(_normalize_col_name(h) in ncol for h in hints):
                    found = original
                    break
        resolved[field] = found
    return resolved


def parse_rating(value: Any) -> float | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    if not text or text.upper() in {"NEW", "NAN", "-", "NONE"}:
        return None
    match = re.search(r"(\d+(?:\.\d+)?)", text)
    if not match:
        return None
    rating = float(match.group(1))
    if rating > 5:
        rating = rating / 2  # e.g. "8.5/10" style edge case
    return min(max(rating, 0.0), 5.0)


def parse_cost(value: Any) -> int | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    if not text:
        return None
    numbers = re.findall(r"\d+", text.replace(",", ""))
    if not numbers:
        return None
    ints = [int(n) for n in numbers]
    return int(sum(ints) / len(ints)) if len(ints) > 1 else ints[0]


def parse_cuisines(value: Any) -> list[str]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    parts = re.split(r"[,/]", str(value))
    return [p.strip() for p in parts if p.strip()]


def normalize_city(value: Any, settings: Settings) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    city = str(value).strip()
    if not city:
        return ""
    key = city.lower().strip()
    return settings.city_aliases.get(key, city.title() if city.islower() else city)


def stable_restaurant_id(name: str, address: str, index: int) -> str:
    payload = f"{name}|{address}|{index}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def derive_highlights(row: dict[str, Any], cols: dict[str, str | None]) -> list[str]:
    highlights: list[str] = []
    text_parts: list[str] = []

    for key in ("online_order", "book_table", "rest_type", "dish_liked", "reviews_list"):
        col = cols.get(key)
        if col and row.get(col) is not None and not pd.isna(row.get(col)):
            text_parts.append(str(row[col]).lower())

    combined = " ".join(text_parts)
    for label, keywords in HIGHLIGHT_KEYWORDS.items():
        if any(kw in combined for kw in keywords):
            highlights.append(label)

    if cols.get("online_order"):
        val = str(row.get(cols["online_order"], "")).strip().lower()
        if val in {"yes", "true", "1"} and "quick service" not in highlights:
            highlights.append("online ordering")

    if cols.get("book_table"):
        val = str(row.get(cols["book_table"], "")).strip().lower()
        if val in {"yes", "true", "1"}:
            highlights.append("table booking")

    return list(dict.fromkeys(highlights))


def classify_budget_tiers(costs: pd.Series, settings: Settings) -> tuple[float | None, float | None]:
    """Return (low_max, medium_max) percentile thresholds or None to use fixed settings."""
    valid = costs.dropna()
    if len(valid) < 10:
        return None, None
    low_max = float(valid.quantile(0.33))
    medium_max = float(valid.quantile(0.66))
    if low_max >= medium_max:
        return None, None
    return low_max, medium_max


def cost_to_budget_tier(
    cost: int | None,
    low_max: float,
    medium_max: float,
) -> BudgetTierValue:
    if cost is None:
        return "unknown"
    if cost <= low_max:
        return "low"
    if cost <= medium_max:
        return "medium"
    return "high"


def normalize_dataframe(df: pd.DataFrame, settings: Settings) -> tuple[list[RestaurantRecord], dict[str, int]]:
    cols = resolve_columns(df)
    logger.info("Resolved column mapping: %s", cols)
    logger.info("Raw dataset columns: %s", list(df.columns))

    cost_series = pd.Series(dtype=float)
    if cols["cost"]:
        cost_series = df[cols["cost"]].map(parse_cost)

    percentile_low, percentile_medium = classify_budget_tiers(cost_series, settings)
    if percentile_low is not None and percentile_medium is not None:
        low_max, medium_max = percentile_low, percentile_medium
        logger.info("Budget thresholds from percentiles: low<=%s, medium<=%s", low_max, medium_max)
    else:
        low_max = float(settings.budget_low_max)
        medium_max = float(settings.budget_medium_max)
        logger.info("Budget thresholds from settings: low<=%s, medium<=%s", low_max, medium_max)

    stats = {"total": len(df), "kept": 0, "skipped_no_name": 0, "skipped_no_city": 0}

    records: list[RestaurantRecord] = []
    for idx, row in df.iterrows():
        row_dict = row.to_dict()
        name_col = cols["name"]
        if not name_col:
            stats["skipped_no_name"] += 1
            continue

        name = str(row_dict.get(name_col, "")).strip()
        if not name:
            stats["skipped_no_name"] += 1
            continue

        address = ""
        if cols["address"]:
            raw_addr = row_dict.get(cols["address"])
            if raw_addr is not None and not pd.isna(raw_addr):
                address = str(raw_addr).strip()

        location = ""
        if cols["location"]:
            raw_loc = row_dict.get(cols["location"])
            if raw_loc is not None and not pd.isna(raw_loc):
                location = str(raw_loc).strip()

        city = ""
        if cols["city"]:
            city = normalize_city(row_dict.get(cols["city"]), settings)
        if not city and location:
            city = location

        if not city:
            stats["skipped_no_city"] += 1
            continue

        cuisines: list[str] = []
        if cols["cuisines"]:
            cuisines = parse_cuisines(row_dict.get(cols["cuisines"]))

        rating = parse_rating(row_dict.get(cols["rate"])) if cols["rate"] else None
        cost = parse_cost(row_dict.get(cols["cost"])) if cols["cost"] else None
        budget_tier = cost_to_budget_tier(cost, low_max, medium_max)
        highlights = derive_highlights(row_dict, cols)

        record = RestaurantRecord(
            id=stable_restaurant_id(name, address, int(idx)),
            name=name,
            location=location,
            city=city,
            cuisines=cuisines,
            rating=rating,
            cost_for_two=cost,
            budget_tier=budget_tier,
            address=address,
            highlights=highlights,
        )
        records.append(record)
        stats["kept"] += 1

    return records, stats


def load_raw_dataset(dataset_id: str) -> pd.DataFrame:
    from datasets import load_dataset

    logger.info("Loading dataset from Hugging Face: %s", dataset_id)
    try:
        ds = load_dataset(dataset_id, split="train")
    except (ValueError, KeyError) as exc:
        logger.info("No 'train' split (%s); using first available split", exc)
        ds_dict = load_dataset(dataset_id)
        split_name = next(iter(ds_dict.keys()))
        logger.info("Using split: %s", split_name)
        ds = ds_dict[split_name]
    df = ds.to_pandas()
    logger.info("Loaded %d raw rows", len(df))
    return df


def records_to_dataframe(records: list[RestaurantRecord]) -> pd.DataFrame:
    return pd.DataFrame([r.model_dump() for r in records])


def write_parquet_atomic(df: pd.DataFrame, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        delete=False,
        suffix=".parquet",
        dir=output_path.parent,
    ) as tmp:
        tmp_path = Path(tmp.name)
    try:
        df.to_parquet(tmp_path, index=False)
        tmp_path.replace(output_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def ingest(settings: Settings | None = None, force: bool = False) -> Path:
    settings = settings or get_settings()
    output_path = Path(settings.processed_data_path)
    if not output_path.is_absolute():
        output_path = PROJECT_ROOT / output_path

    if output_path.exists() and not force and not settings.force_reingest:
        logger.info("Processed cache exists at %s — skipping download (use --force to re-ingest)", output_path)
        return output_path

    try:
        raw_df = load_raw_dataset(settings.dataset_id)
    except Exception as exc:
        if output_path.exists():
            logger.warning("HF load failed (%s); using existing cache at %s", exc, output_path)
            return output_path
        raise RuntimeError(
            f"Failed to load dataset '{settings.dataset_id}' and no cache at {output_path}. "
            "Check network or run again when Hugging Face is reachable."
        ) from exc

    records, stats = normalize_dataframe(raw_df, settings)
    logger.info(
        "Normalization stats: total=%d kept=%d skipped_no_name=%d skipped_no_city=%d",
        stats["total"],
        stats["kept"],
        stats["skipped_no_name"],
        stats["skipped_no_city"],
    )

    if not records:
        raise RuntimeError("No valid restaurant records after normalization.")

    if stats["kept"] / max(stats["total"], 1) < 0.5:
        logger.warning(
            "Less than 50%% of rows kept (%d/%d). Check column mapping.",
            stats["kept"],
            stats["total"],
        )

    with_rating = sum(1 for r in records if r.rating is not None)
    with_name_city = sum(1 for r in records if r.name and r.city)
    rating_pct = with_rating / len(records) * 100
    name_city_pct = with_name_city / len(records) * 100
    logger.info(
        "Quality: %.1f%% with parseable rating, %.1f%% with name+city",
        rating_pct,
        name_city_pct,
    )

    out_df = records_to_dataframe(records)
    write_parquet_atomic(out_df, output_path)
    logger.info("Wrote %d records to %s", len(records), output_path)
    return output_path


def main(argv: list[str] | None = None) -> None:
    setup_logging()
    parser = argparse.ArgumentParser(description="Ingest Zomato dataset from Hugging Face")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download and overwrite processed cache",
    )
    args = parser.parse_args(argv)
    path = ingest(force=args.force)
    print(f"Ingestion complete: {path}")


if __name__ == "__main__":
    main()
