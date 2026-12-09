from datetime import date

import pytest

import app as app_module


@pytest.fixture
def client(tmp_path, monkeypatch):
    """A test client that uses a temporary database, so real data is never touched."""
    monkeypatch.setattr(app_module, "DATABASE", str(tmp_path / "test.db"))
    app_module.init_db()
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as test_client:
        yield test_client


# ---------- helpers ----------

def add_expense(client, amount="100", category="food", day="2026-12-01", note=""):
    return client.post(
        "/add",
        data={"amount": amount, "category": category, "date": day, "note": note},
    )


def count_rows():
    conn = app_module.get_db()
    n = conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
    conn.close()
    return n


def fetch_one(expense_id):
    conn = app_module.get_db()
    row = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone()
    conn.close()
    return row


def seed(client):
    """Three expenses in two months and two categories. Totals: Food 450, Transport 1200."""
    add_expense(client, amount="300", category="food", day="2026-11-20")
    add_expense(client, amount="150", category="food", day="2026-12-02")
    add_expense(client, amount="1200", category="transport", day="2026-12-05")


def context_for(**query):
    """The data the home page would receive for a given filter."""
    with app_module.app.test_request_context("/", query_string=query):
        return app_module.build_context()


# ---------- adding ----------

def test_home_page_when_empty(client):
    response = client.get("/")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "No expenses match" in html
    assert "Nothing to summarise yet." in html


def test_add_valid_expense(client):
    response = add_expense(client)
    assert response.status_code == 302            # redirected back to the list
    assert count_rows() == 1
    html = client.get("/").get_data(as_text=True)
    assert "Food" in html
    assert "₹100.00" in html


def test_category_is_tidied_up(client):
    add_expense(client, category="fOOD")
    assert fetch_one(1)["category"] == "Food"


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"amount": "abc"}, "Amount must be a number."),
        ({"amount": ""}, "Amount must be a number."),
        ({"amount": "nan"}, "Amount must be a number."),
        ({"amount": "0"}, "greater than zero"),
        ({"amount": "-5"}, "greater than zero"),
        ({"amount": "99999999"}, "too large"),
        ({"category": ""}, "Category is required"),
        ({"category": "x" * 41}, "Category is too long"),
        ({"note": "n" * 201}, "Note is too long"),
        ({"day": "not-a-date"}, "valid date"),
        ({"day": "2999-01-01"}, "future"),
        ({"day": "1999-12-31"}, "too far in the past"),
    ],
)
def test_invalid_input_is_rejected(client, kwargs, message):
    response = add_expense(client, **kwargs)
    assert response.status_code == 400
    assert message in response.get_data(as_text=True)
    assert count_rows() == 0                      # nothing was saved


def test_form_keeps_what_the_user_typed_after_an_error(client):
    response = add_expense(client, amount="abc", category="Snacks", note="hello")
    html = response.get_data(as_text=True)
    assert response.status_code == 400
    assert 'value="Snacks"' in html
    assert 'value="hello"' in html


def test_today_is_allowed(client):
    response = add_expense(client, day=date.today().isoformat())
    assert response.status_code == 302
    assert count_rows() == 1


def test_amount_is_rounded_to_two_decimals(client):
    add_expense(client, amount="10.456")
    assert fetch_one(1)["amount"] == 10.46


def test_html_in_a_note_is_escaped(client):
    add_expense(client, note="<script>alert(1)</script>")
    html = client.get("/").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


# ---------- editing and deleting ----------

def test_edit_changes_the_expense(client):
    add_expense(client)
    response = client.post(
        "/edit/1",
        data={"amount": "250", "category": "transport", "date": "2026-12-03", "note": "auto"},
    )
    assert response.status_code == 302
    row = fetch_one(1)
    assert row["amount"] == 250
    assert row["category"] == "Transport"
    assert row["date"] == "2026-12-03"
    assert row["note"] == "auto"


def test_edit_with_invalid_input_changes_nothing(client):
    add_expense(client)
    response = client.post(
        "/edit/1",
        data={"amount": "-1", "category": "x", "date": "2026-12-03", "note": ""},
    )
    assert response.status_code == 200
    assert "greater than zero" in response.get_data(as_text=True)
    assert fetch_one(1)["amount"] == 100


def test_editing_a_missing_expense_gives_404(client):
    assert client.get("/edit/999").status_code == 404
    data = {"amount": "5", "category": "x", "date": "2026-12-03", "note": ""}
    assert client.post("/edit/999", data=data).status_code == 404


def test_delete_removes_the_expense(client):
    add_expense(client)
    response = client.post("/delete/1")
    assert response.status_code == 302
    assert count_rows() == 0


def test_delete_needs_a_post_request(client):
    add_expense(client)
    assert client.get("/delete/1").status_code == 405   # method not allowed
    assert count_rows() == 1


def test_deleting_a_missing_expense_is_harmless(client):
    assert client.post("/delete/999").status_code == 302


# ---------- filters, summary and chart data ----------

def test_filter_by_month(client):
    seed(client)
    ctx = context_for(month="2026-12")
    assert ctx["total"] == 1350
    assert len(ctx["expenses"]) == 2


def test_filter_by_category(client):
    seed(client)
    ctx = context_for(category="Food")
    assert ctx["total"] == 450
    assert [s["category"] for s in ctx["summary"]] == ["Food"]


def test_summary_is_sorted_and_percentages_add_up(client):
    seed(client)
    ctx = context_for()
    assert ctx["total"] == 1650
    assert [s["category"] for s in ctx["summary"]] == ["Transport", "Food"]
    assert sum(s["pct"] for s in ctx["summary"]) == pytest.approx(100)


def test_month_chart_ignores_the_month_filter(client):
    seed(client)
    ctx = context_for(month="2026-12")
    assert ctx["month_labels"] == ["2026-11", "2026-12"]
    assert ctx["month_values"] == [300.0, 1350.0]


def test_month_chart_respects_the_category_filter(client):
    seed(client)
    ctx = context_for(category="Transport")
    assert ctx["month_labels"] == ["2026-12"]
    assert ctx["month_values"] == [1200.0]


# ---------- SQL injection ----------

def test_filter_value_cannot_inject_sql(client):
    seed(client)
    ctx = context_for(category="x' OR '1'='1")
    assert ctx["expenses"] == []


def test_dangerous_text_is_stored_as_plain_text(client):
    response = add_expense(client, category="x'); DROP TABLE expenses;--")
    assert response.status_code == 302
    assert count_rows() == 1                       