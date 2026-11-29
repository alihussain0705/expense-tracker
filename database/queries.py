"""Pure query helpers for profile page data (no Flask imports).

Each function accepts a user_id, queries the SQLite database via get_db(),
and returns data ready for Jinja templates. Connections are closed before returning.
"""

import sqlite3
from database.db import get_db


def get_user_by_id(user_id):
    """Fetch user info by ID.

    Returns:
        dict with keys name, email, member_since — or None if not found.
    """
    db = get_db()
    try:
        cursor = db.cursor()
        cursor.execute(
            "SELECT name, email, created_at FROM users WHERE id = ?",
            (user_id,),
        )
        row = cursor.fetchone()
    finally:
        db.close()

    if row is None:
        return None

    # Format member_since as "Month YYYY" (e.g., "November 2026")
    member_since = _format_month_year(row[2])

    return {
        "name": row[0],
        "email": row[1],
        "member_since": member_since,
    }


def get_summary_stats(user_id):
    """Compute summary statistics for a user's expenses.

    Returns:
        dict with keys total_spent, transaction_count, top_category.
        For users with no expenses, returns zeros and top_category "—".
    """
    db = get_db()
    try:
        cursor = db.cursor()

        # Total spent and transaction count
        cursor.execute(
            "SELECT COALESCE(SUM(amount), 0), COUNT(*) FROM expenses WHERE user_id = ?",
            (user_id,),
        )
        row = cursor.fetchone()
        total_spent = row[0] if row[0] else 0
        transaction_count = row[1] if row[1] else 0

        # Top category by total amount
        cursor.execute(
            """
            SELECT category, SUM(amount) AS cat_total
            FROM expenses
            WHERE user_id = ?
            GROUP BY category
            ORDER BY cat_total DESC, category ASC
            LIMIT 1
            """,
            (user_id,),
        )
        cat_row = cursor.fetchone()
        top_category = cat_row[0] if cat_row else "—"
    finally:
        db.close()

    return {
        "total_spent": _format_currency(total_spent),
        "transaction_count": transaction_count,
        "top_category": top_category,
    }


def get_recent_transactions(user_id, limit=10):
    """Fetch recent transactions for a user, ordered newest first.

    Args:
        user_id: The user's ID.
        limit: Maximum number of transactions to return (default 10).

    Returns:
        List of dicts with keys date, description, category, amount.
    """
    db = get_db()
    try:
        cursor = db.cursor()
        cursor.execute(
            """
            SELECT date, description, category, amount
            FROM expenses
            WHERE user_id = ?
            ORDER BY date DESC, created_at DESC, id DESC
            LIMIT ?
            """,
            (user_id, limit),
        )
        rows = cursor.fetchall()
    finally:
        db.close()

    transactions = []
    for row in rows:
        transactions.append({
            "date": _format_date(row[0]),
            "description": row[1],
            "category": row[2],
            "amount": _format_currency(row[3]),
        })

    return transactions


def get_category_breakdown(user_id):
    """Compute spending breakdown by category.

    Returns:
        List of dicts with keys name, amount, pct (percentage of total,
        rounded to nearest integer). Percentages sum to 100. Sorted by
        amount descending. Empty list if user has no expenses.
    """
    db = get_db()
    try:
        cursor = db.cursor()
        cursor.execute(
            """
            SELECT category, SUM(amount) AS cat_total
            FROM expenses
            WHERE user_id = ?
            GROUP BY category
            ORDER BY cat_total DESC
            """,
            (user_id,),
        )
        rows = cursor.fetchall()
    finally:
        db.close()

    if not rows:
        return []

    total = sum(row[1] for row in rows)
    if total > 0:
        # Round half up (Python's round() uses banker's rounding).
        pcts = [int((row[1] / total) * 100 + 0.5) for row in rows]
    else:
        pcts = [0] * len(rows)

    # The largest category absorbs any rounding remainder so pct sums to 100.
    remainder = 100 - sum(pcts)
    if remainder:
        largest_idx = max(range(len(rows)), key=lambda i: rows[i][1])
        pcts[largest_idx] += remainder

    breakdown = []
    for row, pct in zip(rows, pcts):
        breakdown.append({
            "name": row[0],
            "amount": _format_currency(row[1]),
            "pct": pct,
        })

    return breakdown


# ---------------------------------------------------------------------------
# Internal formatting helpers (no database access)
# ---------------------------------------------------------------------------

def _format_currency(amount):
    """Format a REAL amount as Indian Rupee string with ₹ symbol.

    Example: 4680.0 -> "₹4,680.00"
    """
    return f"₹{amount:,.2f}"


def _parse_date(date_str):
    """Parse SQLite date strings in either DATE or DATETIME format."""
    from datetime import datetime

    if not date_str:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(date_str, fmt)
        except (ValueError, TypeError):
            continue
    return None


def _format_date(date_str):
    """Format a YYYY-MM-DD date string as 'Mon DD, YYYY'.

    Example: "2026-11-03" -> "Nov 03, 2026"
    """
    dt = _parse_date(date_str)
    if dt is None:
        return date_str
    return dt.strftime("%b %d, %Y")


def _format_month_year(date_str):
    """Format a date string as 'Month YYYY'.

    Example: "2026-11-03" -> "November 2026"
    """
    dt = _parse_date(date_str)
    if dt is None:
        return date_str
    return dt.strftime("%B %Y")
