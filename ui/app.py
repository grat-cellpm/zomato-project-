"""
Streamlit UI for Zomato AI Restaurant Recommendations (Phase 4).
Powered by FastAPI Backend (Phase 5).

Run: streamlit run ui/app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import httpx
import streamlit as st

from config.logging_config import setup_logging
from config.settings import get_settings
from data.repository import RestaurantRepository
from services.validation import PreferenceValidationError
from ui.helpers import (
    build_preferences,
    check_llm_ready,
    format_cost,
    format_cuisines,
    format_rating,
)

setup_logging()

st.set_page_config(
    page_title="Zomato AI Recommendations",
    page_icon="🍽️",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;700&display=swap');

<style>
    /* Global Typography */
    html, body, [class*="css"] {
        font-family: 'Outfit', sans-serif !important;
    }
    
    /* Background and Gradients */
    .stApp {
        background: radial-gradient(circle at 10% 20%, rgba(255, 240, 245, 0.4) 0%, rgba(235, 245, 255, 0.4) 100%);
    }

    /* Main Header */
    .main-header { 
        font-size: 3rem; 
        font-weight: 700; 
        margin-bottom: 0.1rem;
        background: linear-gradient(90deg, #FF416C 0%, #FF4B2B 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        animation: gradient-shift 5s ease infinite;
    }
    .sub-header { 
        color: #555; 
        font-size: 1.15rem;
        font-weight: 300;
        margin-bottom: 2.5rem; 
    }

    /* Recommendation Cards (Glassmorphism & Micro-animations) */
    .rec-card {
        background: rgba(255, 255, 255, 0.65);
        backdrop-filter: blur(16px);
        -webkit-backdrop-filter: blur(16px);
        border: 1px solid rgba(255, 255, 255, 0.8);
        border-radius: 20px;
        padding: 1.75rem;
        margin-bottom: 1.5rem;
        box-shadow: 0 10px 30px rgba(0,0,0,0.05);
        transition: all 0.3s cubic-bezier(0.25, 0.8, 0.25, 1);
        position: relative;
        overflow: hidden;
    }
    .rec-card:hover {
        transform: translateY(-8px);
        box-shadow: 0 15px 35px rgba(255, 75, 43, 0.15);
        border-color: rgba(255, 75, 43, 0.3);
    }
    
    /* Card Decorator Line */
    .rec-card::before {
        content: "";
        position: absolute;
        top: 0; left: 0; right: 0;
        height: 4px;
        background: linear-gradient(90deg, #FF416C 0%, #FF4B2B 100%);
        opacity: 0;
        transition: opacity 0.3s ease;
    }
    .rec-card:hover::before {
        opacity: 1;
    }

    .rec-rank {
        display: inline-block;
        font-size: 0.8rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 1px;
        color: #fff;
        background: linear-gradient(90deg, #FF416C 0%, #FF4B2B 100%);
        padding: 0.25rem 0.75rem;
        border-radius: 20px;
        margin-bottom: 0.75rem;
    }
    .rec-name { 
        font-size: 1.75rem; 
        font-weight: 700; 
        color: #111;
        margin-bottom: 0.5rem; 
    }
    .rec-meta { 
        color: #666; 
        font-size: 1rem; 
        margin-bottom: 1rem; 
        display: flex;
        gap: 1.5rem;
        flex-wrap: wrap;
    }
    .rec-meta span {
        display: flex;
        align-items: center;
        gap: 0.35rem;
    }
    .rec-explanation {
        font-size: 1.05rem;
        line-height: 1.6;
        color: #333;
        background: rgba(255, 65, 108, 0.04);
        border-radius: 12px;
        padding: 1rem 1.25rem;
        margin-top: 0.5rem;
        border-left: 4px solid #FF416C;
    }
    
    /* Summary Box */
    .summary-box {
        background: linear-gradient(135deg, rgba(255,65,108,0.1) 0%, rgba(255,75,43,0.05) 100%);
        border: 1px solid rgba(255, 65, 108, 0.2);
        border-radius: 16px;
        padding: 1.5rem;
        margin-bottom: 2.5rem;
        font-size: 1.15rem;
        color: #222;
        line-height: 1.5;
        box-shadow: 0 5px 15px rgba(0,0,0,0.03);
    }
    
    /* Buttons */
    .stButton>button {
        background: linear-gradient(90deg, #FF416C 0%, #FF4B2B 100%);
        color: white;
        border: none;
        border-radius: 12px;
        font-weight: 600;
        font-size: 1.1rem;
        height: 3rem;
        transition: all 0.2s ease;
        box-shadow: 0 4px 15px rgba(255, 65, 108, 0.3);
    }
    .stButton>button:hover {
        transform: scale(1.02);
        box-shadow: 0 6px 20px rgba(255, 65, 108, 0.4);
        color: white !important;
    }
    
    /* Form Inputs Overrides */
    div[data-baseweb="select"] > div, input, .stSlider {
        border-radius: 10px !important;
    }
    
</style>
"""

@st.cache_resource
def get_repository() -> RestaurantRepository:
    repo = RestaurantRepository()
    repo.load()
    return repo


@st.cache_data
def get_city_options(_repo: RestaurantRepository) -> list[str]:
    cities = sorted({r.city for r in _repo.get_all() if r.city})
    return cities if cities else ["Bangalore", "Delhi", "Mumbai"]


@st.cache_data
def get_cuisine_suggestions(_repo: RestaurantRepository) -> list[str]:
    seen: set[str] = set()
    for r in _repo.get_all():
        for c in r.cuisines:
            if c.strip():
                seen.add(c.strip())
    return sorted(seen)[:80]


def render_recommendation_card(item: dict) -> None:
    st.markdown(
        f"""
        <div class="rec-card">
            <div class="rec-rank">#{item.get('rank')} Pick</div>
            <div class="rec-name">{item.get('name')}</div>
            <div class="rec-meta">
                <span>🍽️ <strong>{format_cuisines(item.get('cuisines', []))}</strong></span>
                <span>⭐ <strong>{format_rating(item.get('rating', 0.0))}</strong></span>
                <span>💸 <strong>{format_cost(item.get('estimated_cost', 0))}</strong></span>
            </div>
            <div class="rec-explanation">{item.get('explanation')}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def main() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
    settings = get_settings()
    API_BASE_URL = "http://localhost:8000"

    st.markdown('<p class="main-header">🍽️ Zomato AI Concierge</p>', unsafe_allow_html=True)
    st.markdown(
        '<p class="sub-header">Premium personalized dining experiences, curated from authentic Zomato data and intelligently ranked by '
        f'<strong>Groq</strong> ({settings.llm_model}).</p>',
        unsafe_allow_html=True,
    )

    try:
        repo = get_repository()
    except FileNotFoundError:
        st.error(
            "Processed data not found. Run ingestion first:\n\n"
            "`python -m data.ingestion`"
        )
        st.stop()

    llm_ok, llm_err = check_llm_ready(settings)

    # --- Sidebar: config & data status ---
    with st.sidebar:
        st.header("⚙️ System Status")
        st.success(f"📦 Dataset loaded: **{repo.count:,}** restaurants")
        if llm_ok:
            st.success(f"🧠 LLM ready ({settings.llm_provider.upper()})")
        else:
            st.warning(llm_err)
        st.caption(
            "[Get a Groq API key](https://console.groq.com/) and set `GROQ_API_KEY` in `.env`"
        )
        st.divider()
        st.caption(f"**Model:** `{settings.llm_model}`")
        st.caption(f"**Max results:** {settings.llm_top_k}")
        st.caption(f"**API Endpoint:** `{API_BASE_URL}`")

    cities = get_city_options(repo)
    cuisine_hints = get_cuisine_suggestions(repo)

    # --- Preference form ---
    st.markdown("### ✨ Discover your perfect meal")
    
    with st.container():
        col1, col2 = st.columns(2)
        with col1:
            location = st.selectbox(
                "City / location *",
                options=cities,
                index=0 if "Bangalore" in cities else 0,
                help="Where you want to dine",
            )
            budget = st.selectbox(
                "Budget *",
                options=["low", "medium", "high"],
                index=1,
                help="Price range for two people",
            )
            min_rating = st.slider(
                "Minimum rating",
                min_value=0.0,
                max_value=5.0,
                value=0.0,
                step=0.5,
                help="0 = any rating",
            )
        with col2:
            cuisines_raw = st.text_input(
                "Cuisines (comma-separated)",
                placeholder="e.g. North Indian, Chinese, Italian",
                help="Leave empty to include any cuisine",
            )
            if cuisine_hints:
                st.caption(f"Examples: {', '.join(cuisine_hints[:8])}…")
            additional_raw = st.text_input(
                "Additional preferences",
                placeholder="e.g. family-friendly, quick service, rooftop",
            )
            top_k = st.number_input(
                "Number of recommendations",
                min_value=1,
                max_value=settings.llm_top_k,
                value=min(3, settings.llm_top_k),
                step=1,
            )

    st.markdown("<br>", unsafe_allow_html=True)
    submitted = st.button("Generate Recommendations", type="primary", use_container_width=True)

    if not submitted:
        return

    # --- Validation ---
    try:
        preferences = build_preferences(
            location=location,
            budget_label=budget,
            cuisines_raw=cuisines_raw,
            min_rating=min_rating,
            additional_raw=additional_raw,
            top_k=int(top_k),
        )
    except PreferenceValidationError as exc:
        st.error(str(exc))
        return

    if not llm_ok:
        st.error(llm_err)
        return

    # --- API Call ---
    with st.spinner("🧠 Analyzing thousands of restaurants to find your perfect match…"):
        try:
            with httpx.Client(timeout=45.0) as client:
                res = client.post(
                    f"{API_BASE_URL}/api/v1/recommendations",
                    json=preferences.model_dump()
                )
                
                if res.status_code == 404:
                    err_data = res.json().get("detail", {})
                    st.warning(err_data.get("detail", "No restaurants matched your filters."))
                    filters = err_data.get("filters_applied", [])
                    if filters:
                        st.caption(f"Filters applied: {', '.join(filters)}")
                    st.info("💡 Try a broader budget, different cuisine, or lower minimum rating.")
                    return
                elif res.status_code != 200:
                    st.error(f"API Error ({res.status_code}): {res.text}")
                    return
                
                response_data = res.json()
        except httpx.RequestError as exc:
            st.error(f"Failed to connect to backend API at {API_BASE_URL}. Is the FastAPI server running?")
            st.caption(str(exc))
            return
        except Exception as exc:
            st.error("Something went wrong.")
            st.caption(str(exc))
            return

    meta = response_data.get("meta", {})
    if meta.get("degraded"):
        st.warning(
            "⚠️ AI explanations are temporarily simplified — we still matched restaurants "
            "to your preferences."
        )

    summary = response_data.get("summary")
    if summary:
        st.markdown(
            f'<div class="summary-box"><strong>✨ Concierge Summary:</strong> {summary}</div>',
            unsafe_allow_html=True,
        )

    recommendations = response_data.get("recommendations", [])
    st.markdown(f"### 🏆 Top {len(recommendations)} Recommendations")
    if not recommendations:
        st.warning("No recommendations returned. Try adjusting your filters.")
        return

    for item in recommendations:
        render_recommendation_card(item)

    with st.expander("📊 Technical Details & Metadata"):
        st.json(meta)


if __name__ == "__main__":
    main()
