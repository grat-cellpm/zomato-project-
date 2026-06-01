import pandas as pd
import pytest

from config.settings import Settings
from models.preferences import BudgetTier, UserPreferences
from models.restaurant import RestaurantRecord


@pytest.fixture
def test_settings(tmp_path) -> Settings:
    return Settings(
        processed_data_path=tmp_path / "restaurants.parquet",
        budget_low_max=400,
        budget_medium_max=800,
        llm_max_candidates=3,
        llm_top_k=5,
        city_aliases={
            "bengaluru": "Bangalore",
            "bangalore": "Bangalore",
        },
    )


@pytest.fixture
def sample_restaurants() -> list[RestaurantRecord]:
    """Diverse records for filter tests."""
    return [
        RestaurantRecord(
            id="r1",
            name="Truffles",
            location="St Marks Road",
            city="Bangalore",
            cuisines=["Italian", "Cafe"],
            rating=4.5,
            cost_for_two=1500,
            budget_tier="high",
            highlights=["family-friendly"],
        ),
        RestaurantRecord(
            id="r2",
            name="Meghana Foods",
            location="Rajajinagar",
            city="Bangalore",
            cuisines=["North Indian", "Biryani"],
            rating=4.6,
            cost_for_two=800,
            budget_tier="medium",
            highlights=["quick service"],
        ),
        RestaurantRecord(
            id="r3",
            name="Budget Cafe",
            location="Koramangala",
            city="Bangalore",
            cuisines=["Cafe"],
            rating=3.8,
            cost_for_two=300,
            budget_tier="low",
            highlights=[],
        ),
        RestaurantRecord(
            id="r4",
            name="Delhi Diner",
            location="Connaught Place",
            city="Delhi",
            cuisines=["North Indian"],
            rating=4.2,
            cost_for_two=600,
            budget_tier="medium",
            highlights=["family-friendly"],
        ),
        RestaurantRecord(
            id="r5",
            name="Unknown Budget Spot",
            location="Indiranagar",
            city="Bangalore",
            cuisines=["Chinese"],
            rating=4.0,
            cost_for_two=None,
            budget_tier="unknown",
            highlights=[],
        ),
        RestaurantRecord(
            id="r6",
            name="New Place",
            location="Whitefield",
            city="Bangalore",
            cuisines=["Italian"],
            rating=None,
            cost_for_two=500,
            budget_tier="medium",
            highlights=[],
        ),
        RestaurantRecord(
            id="r7",
            name="Fine Dining Delhi",
            location="South Extension",
            city="Delhi",
            cuisines=["Italian", "French"],
            rating=4.9,
            cost_for_two=2000,
            budget_tier="high",
            highlights=["fine dining"],
        ),
    ]


@pytest.fixture
def bangalore_medium_prefs() -> UserPreferences:
    return UserPreferences(
        location="Bangalore",
        budget=BudgetTier.MEDIUM,
        cuisines=["North Indian"],
        min_rating=4.0,
    )


@pytest.fixture
def sample_raw_df() -> pd.DataFrame:
    """Minimal raw rows matching Kaggle/Zomato column names."""
    return pd.DataFrame(
        [
            {
                "name": "Truffles",
                "address": "12 St Mark's Road, Bangalore",
                "location": "St Marks Road",
                "listed_in(city)": "Bangalore",
                "cuisines": "Italian, Cafe, Bakery",
                "rate": "4.5/5",
                "approx_cost(for two people)": "1500",
                "online_order": "Yes",
                "book_table": "Yes",
                "rest_type": "Casual Dining",
                "dish_liked": "family dining",
            },
            {
                "name": "Meghana Foods",
                "address": "44 Rajajinagar, Bangalore",
                "location": "Rajajinagar",
                "listed_in(city)": "Bengaluru",
                "cuisines": "North Indian, Biryani",
                "rate": "4.6",
                "approx_cost(for two people)": "800,900",
                "online_order": "Yes",
                "book_table": "No",
                "rest_type": "Quick Bites",
                "dish_liked": "fast delivery",
            },
            {
                "name": "",
                "address": "Nowhere",
                "location": "X",
                "listed_in(city)": "Bangalore",
                "cuisines": "Cafe",
                "rate": "NEW",
                "approx_cost(for two people)": "",
            },
            {
                "name": "No City Cafe",
                "address": "1 Road",
                "location": "",
                "listed_in(city)": "",
                "cuisines": "Cafe",
                "rate": "3.0",
                "approx_cost(for two people)": "300",
            },
        ]
    )
