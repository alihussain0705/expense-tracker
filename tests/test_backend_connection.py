"""Tests for the live profile data wired up in Step 5."""

import re

from database.db import get_db
from database.queries import (
    get_user_by_id,
    get_summary_stats,
    get_recent_transactions,
    get_category_breakdown,
)


def _insert_user(app, name, email):
    """Insert a user with no expenses and return its id."""
    with app.app_context():
        db = get_db()
        cursor = db.cursor()
        cursor.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (name, email, "test-hash"),
        )
        db.commit()
        user_id = cursor.lastrowid
        db.close()
    return user_id


# --- Unit tests: get_user_by_id ------------------------------------------------

def test_get_user_by_id(app):
    user = get_user_by_id(1)
    assert user["name"] == "Demo User"
    assert user["email"] == "demo@spendly.com"
    assert re.fullmatch(r"[A-Z][a-z]+ \d{4}", user["member_since"])


def test_get_user_by_id_missing(app):
    assert get_user_by_id(99999) is None


# --- Unit tests: get_summary_stats ---------------------------------------------

def test_get_summary_stats_with_expenses(app):
    stats = get_summary_stats(1)
    assert stats["total_spent"] == "₹4,680.00"
    assert stats["transaction_count"] == 8
    assert stats["top_category"] == "Bills"


def test_get_summary_stats_no_expenses(app):
    user_id = _insert_user(app, "No Spend", "nospend@example.com")
    assert get_summary_stats(user_id) == {
        "total_spent": "₹0.00",
        "transaction_count": 0,
        "top_category": "—",
    }


# --- Unit tests: get_recent_transactions ---------------------------------------

def test_get_recent_transactions_with_expenses(app):
    transactions = get_recent_transactions(1)
    assert len(transactions) == 8
    assert all(
        {"date", "description", "category", "amount"}.issubset(trans.keys())
        for trans in transactions
    )

    dates = [trans["date"] for trans in transactions]
    assert dates == sorted(dates, reverse=True)
    assert dates[0] == "Nov 14, 2026"
    assert transactions[0]["description"] == "Book purchase"
    assert dates[-1] == "Nov 01, 2026"
    assert all(trans["amount"].startswith("₹") for trans in transactions)


def test_get_recent_transactions_no_expenses(app):
    user_id = _insert_user(app, "No Rows", "norows@example.com")
    assert get_recent_transactions(user_id) == []


# --- Unit tests: get_category_breakdown ----------------------------------------

def test_get_category_breakdown_with_expenses(app):
    breakdown = get_category_breakdown(1)
    assert [cat["name"] for cat in breakdown] == [
        "Bills", "Shopping", "Food", "Entertainment", "Transport", "Health", "Other"
    ]
    assert all(isinstance(cat["pct"], int) for cat in breakdown)
    assert sum(cat["pct"] for cat in breakdown) == 100
    assert all(cat["amount"].startswith("₹") for cat in breakdown)


def test_get_category_breakdown_no_expenses(app):
    user_id = _insert_user(app, "No Categories", "nocats@example.com")
    assert get_category_breakdown(user_id) == []


# --- Route tests ----------------------------------------------------------------

def test_profile_redirects_unauthenticated_user(client):
    response = client.get("/profile")
    assert response.status_code == 302
    assert response.location.endswith("/login")


def test_profile_shows_live_seed_data(client):
    response = client.post("/login", data={
        "email": "demo@spendly.com",
        "password": "demo123",
    })
    assert response.status_code == 302
    assert response.location.endswith("/profile")

    response = client.get("/profile")
    assert response.status_code == 200
    html = response.data.decode("utf-8")

    assert "Demo User" in html
    assert "demo@spendly.com" in html
    assert "₹4,680.00" in html
    assert "Bills" in html

    for category in ["Food", "Transport", "Bills", "Health",
                     "Entertainment", "Shopping", "Other"]:
        assert category in html

    dates = re.findall(
        r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{2}, \d{4}\b",
        html,
    )
    assert len(dates) == 8
    assert dates[0] == "Nov 14, 2026"
    assert dates[-1] == "Nov 01, 2026"

    widths = [int(value) for value in re.findall(r'width: (\d+)%', html)]
    assert len(widths) == 7
    assert sum(widths) == 100


def test_profile_empty_state_for_new_user(app, client):
    user_id = _insert_user(app, "Fresh User", "fresh@example.com")
    with client.session_transaction() as sess:
        sess["user_id"] = user_id

    response = client.get("/profile")
    assert response.status_code == 200
    html = response.data.decode("utf-8")

    assert "Fresh User" in html
    assert "₹0.00" in html
    assert "class=\"category-name\"" not in html
    assert "Book purchase" not in html
