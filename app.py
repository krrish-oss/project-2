import math
import os
import sqlite3
from datetime import date, datetime
from flask import Flask, render_template, request, redirect, url_for, abort

app = Flask(__name__)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "expenses.db")
MAX_AMOUNT = 10_000_000

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row   # lets us read columns by name
    return conn


def init_db():
    conn = get_db()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            amount REAL NOT NULL,
            category TEXT NOT NULL,
            note TEXT,
            date TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


def parse_form():
    """Check the form fields. Returns (data, error).
    data is (amount, category, note, day) when valid, otherwise None."""
    category = request.form.get("category", "").strip().title()
    note = request.form.get("note", "").strip()
    day = request.form.get("date", "").strip()
    raw_amount = request.form.get("amount", "").strip()

    try:
        amount = float(raw_amount)
    except ValueError:
        return None, "Amount must be a number."
    if not math.isfinite(amount):
        return None, "Amount must be a number."
    if amount <= 0:
        return None, "Amount must be greater than zero."
    if amount > MAX_AMOUNT:
        return None, "Amount is too large."
    amount = round(amount, 2)

    if not category:
        return None, "Category is required."
    if len(category) > 40:
        return None, "Category is too long (40 characters at most)."
    if len(note) > 200:
        return None, "Note is too long (200 characters at most)."

    try:
        parsed = datetime.strptime(day, "%Y-%m-%d").date()
    except ValueError:
        return None, "Please choose a valid date."
    if parsed > date.today():
        return None, "Date cannot be in the future."
    if parsed.year < 2000:
        return None, "Date is too far in the past."

    return (amount, category, note, day), None


def build_context():
    """Everything the home page needs: filtered list, summary and chart data."""
    month = request.args.get("month", "").strip()        # for example 2026-12
    category = request.args.get("category", "").strip()

    # Build the WHERE part from fixed pieces. User values only go in params.
    conditions = []
    params = []
    if month:
        conditions.append("substr(date, 1, 7) = ?")
        params.append(month)
    if category:
        conditions.append("category = ?")
        params.append(category)
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    conn = get_db()
    expenses = conn.execute(
        f"SELECT * FROM expenses {where} ORDER BY date DESC, id DESC", params
    ).fetchall()
    rows = conn.execute(
        f"""
        SELECT category, SUM(amount) AS total, COUNT(*) AS count
        FROM expenses {where}
        GROUP BY category
        ORDER BY total DESC
        """,
        params,
    ).fetchall()

    # The monthly chart only respects the category filter, so it can show every month
    month_where = "WHERE category = ?" if category else ""
    month_params = [category] if category else []
    month_rows = conn.execute(
        f"""
        SELECT substr(date, 1, 7) AS month, SUM(amount) AS total
        FROM expenses {month_where}
        GROUP BY month
        ORDER BY month
        """,
        month_params,
    ).fetchall()

    categories = [
        r["category"]
        for r in conn.execute("SELECT DISTINCT category FROM expenses ORDER BY category")
    ]
    conn.close()

    total = sum(e["amount"] for e in expenses)

    summary = []
    for r in rows:
        item = dict(r)
        item["pct"] = (item["total"] / total * 100) if total else 0
        summary.append(item)

    return dict(
        expenses=expenses,
        summary=summary,
        categories=categories,
        total=total,
        month=month,
        category=category,
        today=date.today().isoformat(),
        cat_labels=[s["category"] for s in summary],
        cat_values=[round(s["total"], 2) for s in summary],
        month_labels=[r["month"] for r in month_rows],
        month_values=[round(r["total"], 2) for r in month_rows],
    )


@app.route("/")
def home():
    return render_template("index.html", error=None, form={}, **build_context())


@app.route("/add", methods=["POST"])
def add():
    data, error = parse_form()
    if error:
        # Show the page again with the message and keep what the user typed
        return render_template(
            "index.html", error=error, form=request.form, **build_context()
        ), 400

    conn = get_db()
    conn.execute(
        "INSERT INTO expenses (amount, category, note, date) VALUES (?, ?, ?, ?)",
        data,
    )
    conn.commit()
    conn.close()
    return redirect(url_for("home"))


@app.route("/edit/<int:expense_id>", methods=["GET", "POST"])
def edit(expense_id):
    conn = get_db()
    expense = conn.execute(
        "SELECT * FROM expenses WHERE id = ?", (expense_id,)
    ).fetchone()
    if expense is None:
        conn.close()
        abort(404)

    error = None
    if request.method == "POST":
        data, error = parse_form()
        if data:
            conn.execute(
                "UPDATE expenses SET amount = ?, category = ?, note = ?, date = ? WHERE id = ?",
                (*data, expense_id),
            )
            conn.commit()
            conn.close()
            return redirect(url_for("home"))

    conn.close()
    return render_template("edit.html", expense=expense, error=error)


@app.route("/delete/<int:expense_id>", methods=["POST"])
def delete(expense_id):
    conn = get_db()
    conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("home"))


init_db()

if __name__ == "__main__":
    app.run(debug=True)