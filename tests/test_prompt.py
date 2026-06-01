from models.preferences import BudgetTier, UserPreferences
from services.prompt import build_messages


def test_build_messages_structure(sample_restaurants, bangalore_medium_prefs):
    candidates = sample_restaurants[:2]
    messages = build_messages(bangalore_medium_prefs, candidates, top_k=2)

    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"
    assert "ONLY restaurants" in messages[0]["content"]
    assert "Bangalore" in messages[1]["content"]
    assert "CANDIDATES" in messages[1]["content"]

    user_data = messages[1]["content"]
    assert '"restaurant_id": "r1"' in user_data or '"restaurant_id":"r1"' in user_data.replace(" ", "")


def test_build_messages_includes_preferences():
    prefs = UserPreferences(
        location="Delhi",
        budget=BudgetTier.HIGH,
        cuisines=["Italian"],
        min_rating=4.5,
        top_k=3,
    )
    messages = build_messages(prefs, [], top_k=3)
    assert "Delhi" in messages[1]["content"]
    assert '"budget": "high"' in messages[1]["content"] or '"budget":"high"' in messages[1]["content"].replace(" ", "")
