# Project Context: AI-Powered Restaurant Recommendation System

This document captures the full context from `docs/problemstatement.txt` for use in development, planning, and AI-assisted work on this repository.

## Overview

Build an **AI-powered restaurant recommendation service** inspired by **Zomato**. The system combines **structured restaurant data** with a **Large Language Model (LLM)** to produce personalized, human-like suggestions from user preferences.

## Primary Objective

Design and implement an application that:

1. Accepts user preferences (location, budget, cuisine, ratings, and more)
2. Uses a real-world restaurant dataset
3. Leverages an LLM for personalized, natural-language recommendations
4. Presents clear, useful results to the user

## System Workflow

### 1. Data Ingestion

- Load and preprocess the Zomato dataset from Hugging Face:
  - **Dataset URL:** https://huggingface.co/datasets/ManikaSaini/zomato-restaurant-recommendation
- Extract relevant fields, including (non-exhaustive):
  - Restaurant name
  - Location
  - Cuisine
  - Cost
  - Rating
  - Other fields as needed for filtering and display

### 2. User Input

Collect preferences from the user:

| Preference | Examples / Notes |
|------------|------------------|
| **Location** | Delhi, Bangalore, etc. |
| **Budget** | low, medium, high |
| **Cuisine** | Italian, Chinese, etc. |
| **Minimum rating** | Numeric or threshold filter |
| **Additional preferences** | family-friendly, quick service, etc. |

### 3. Integration Layer

- Filter and prepare restaurant records that match user input
- Pass structured, filtered results into an LLM prompt
- Design prompts so the LLM can **reason** and **rank** options effectively

### 4. Recommendation Engine (LLM)

The LLM should:

- **Rank** restaurants by fit for the user
- **Explain** why each recommendation matches preferences
- **Optionally** summarize the overall set of choices

### 5. Output Display

Present top recommendations in a user-friendly format. Each result should include:

- Restaurant name
- Cuisine
- Rating
- Estimated cost
- **AI-generated explanation** (why it was recommended)

## Technical Implications

| Area | Expectation |
|------|-------------|
| **Data source** | Hugging Face dataset (preprocessing + field mapping required) |
| **Filtering** | Rule-based or query layer before LLM (location, budget, cuisine, rating, extras) |
| **LLM role** | Ranking, explanation, optional summary—not sole source of raw data |
| **UX** | Readable list of top picks with structured fields + natural-language rationale |

## Success Criteria (Derived)

- User can specify preferences and receive relevant restaurant suggestions
- Recommendations are grounded in the real dataset (not hallucinated-only listings)
- LLM output is explainable and aligned with stated preferences
- Output is easy to scan (name, cuisine, rating, cost, explanation)

## Out of Scope (Unless Extended Later)

The problem statement does not specify:

- Deployment platform (web, CLI, API)
- Specific LLM provider or API
- Authentication or user accounts
- Real-time Zomato API integration (dataset-only)

These can be decided during implementation.

## Source

Full original wording: `docs/problemstatement.txt`
