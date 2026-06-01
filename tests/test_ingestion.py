"""Phase 1 ingestion and repository tests."""

from pathlib import Path

import pandas as pd
import pytest

from config.settings import Settings
from data.ingestion import (
    ingest,
    normalize_dataframe,
    parse_cost,
    parse_cuisines,
    parse_rating,
    records_to_dataframe,
    resolve_columns,
    stable_restaurant_id,
    write_parquet_atomic,
)
from data.repository import RestaurantRepository
from models.restaurant import RestaurantRecord


class TestParsers:
    def test_parse_rating_valid(self):
        assert parse_rating("4.5/5") == 4.5
        assert parse_rating(4.2) == 4.2

    def test_parse_rating_invalid(self):
        assert parse_rating("NEW") is None
        assert parse_rating(None) is None

    def test_parse_cost_single(self):
        assert parse_cost("800") == 800

    def test_parse_cost_range(self):
        assert parse_cost("800,900") == 850

    def test_parse_cuisines(self):
        assert parse_cuisines("Italian, Cafe, Bakery") == ["Italian", "Cafe", "Bakery"]


class TestNormalize:
    def test_resolve_columns(self, sample_raw_df):
        cols = resolve_columns(sample_raw_df)
        assert cols["name"] == "name"
        assert cols["city"] is not None
        assert cols["cost"] is not None

    def test_normalize_keeps_valid_rows(self, sample_raw_df, test_settings):
        records, stats = normalize_dataframe(sample_raw_df, test_settings)
        assert stats["kept"] == 2
        assert stats["skipped_no_name"] == 1
        assert stats["skipped_no_city"] == 1

    def test_normalize_city_alias(self, sample_raw_df, test_settings):
        records, _ = normalize_dataframe(sample_raw_df, test_settings)
        cities = {r.name: r.city for r in records}
        assert cities["Meghana Foods"] == "Bangalore"

    def test_stable_id_deterministic(self):
        a = stable_restaurant_id("A", "Addr", 1)
        b = stable_restaurant_id("A", "Addr", 1)
        assert a == b
        assert len(a) == 16

    def test_record_schema(self, sample_raw_df, test_settings):
        records, _ = normalize_dataframe(sample_raw_df, test_settings)
        for r in records:
            RestaurantRecord.model_validate(r.model_dump())


class TestIngestionIO:
    def test_write_and_load_parquet(self, sample_raw_df, test_settings, tmp_path):
        records, _ = normalize_dataframe(sample_raw_df, test_settings)
        out = tmp_path / "restaurants.parquet"
        write_parquet_atomic(records_to_dataframe(records), out)
        assert out.exists()

        repo = RestaurantRepository()
        count = repo.load(out, test_settings)
        assert count == 2
        assert repo.is_loaded
        assert repo.count == 2

    def test_get_by_id(self, sample_raw_df, test_settings, tmp_path):
        records, _ = normalize_dataframe(sample_raw_df, test_settings)
        out = tmp_path / "restaurants.parquet"
        write_parquet_atomic(records_to_dataframe(records), out)

        repo = RestaurantRepository()
        repo.load(out, test_settings)
        first_id = records[0].id
        found = repo.get_by_id(first_id)
        assert found is not None
        assert found.name == records[0].name
        assert repo.get_by_id("nonexistent") is None

    def test_get_all_copy(self, sample_raw_df, test_settings, tmp_path):
        records, _ = normalize_dataframe(sample_raw_df, test_settings)
        out = tmp_path / "restaurants.parquet"
        write_parquet_atomic(records_to_dataframe(records), out)

        repo = RestaurantRepository()
        repo.load(out, test_settings)
        all_recs = repo.get_all()
        assert len(all_recs) == 2
        all_recs.clear()
        assert repo.count == 2

    def test_load_missing_file_raises(self, test_settings):
        repo = RestaurantRepository()
        with pytest.raises(FileNotFoundError, match="Processed data not found"):
            repo.load(Path("/nonexistent/restaurants.parquet"), test_settings)

    def test_cache_skip_when_exists(self, sample_raw_df, test_settings, tmp_path, monkeypatch):
        records, _ = normalize_dataframe(sample_raw_df, test_settings)
        out = tmp_path / "restaurants.parquet"
        write_parquet_atomic(records_to_dataframe(records), out)

        test_settings.processed_data_path = out

        def fail_load(*_args, **_kwargs):
            raise RuntimeError("Should not download when cache exists")

        monkeypatch.setattr("data.ingestion.load_raw_dataset", fail_load)
        result = ingest(settings=test_settings, force=False)
        assert result == out


class TestRestaurantRecord:
    def test_budget_tier_values(self):
        r = RestaurantRecord(
            id="abc",
            name="Test",
            city="Delhi",
            budget_tier="medium",
        )
        assert r.budget_tier == "medium"
