# Expense Tracker

**Live demo:** https://krrish17.pythonanywhere.com (sample data only, no login)

![Expense Tracker demo](screenshots/demo.gif)

A web app for tracking personal expenses. ...

## Features

- Add, edit and delete expenses (amount, category, date, optional note)
- Input validation: positive amounts, valid dates, no future dates, length limits
- Filter by month and category
- Total and per-category summary with percentage bars
- Charts: spending by category (doughnut) and by month (bar), using Chart.js
- SQLite storage with parameterised queries (protected against SQL injection)
- User text is HTML-escaped (protected against XSS)
- Automated tests with pytest

## Tech stack

Python, Flask, SQLite, Jinja templates, Chart.js. Deployed on PythonAnywhere.

## Run locally

    git clone https://github.com/krrish-oss/project-2.git
    cd project-2
    pip install -r requirements.txt
    python app.py

Then open http://127.0.0.1:5000 in your browser. The database file `expenses.db` is created automatically on first run.

## Run the tests

    pip install -r requirements-dev.txt
    pytest

The tests use a temporary database, so your real data is never touched.
## Design decisions

**Flask and SQLite.** The app is small and single-user, so Flask keeps the code simple and SQLite needs no separate database server. The database file path is built from the app's own folder (`BASE_DIR`), so it works the same locally and on the server.

**Validation on the server.** The browser enforces some rules (number inputs, a maximum date), but those can be bypassed, so `parse_form()` checks everything again on the server: amount must be a finite number between 0 and 10,000,000, dates must be valid and not in the future, and category and note have length limits. On an error the page is shown again with the message and the user's input kept.

**SQL injection.** Every query uses `?` placeholders, so user input is never joined into the SQL text. The filter's `WHERE` clause is built only from fixed pieces, with user values passed separately as parameters.

**XSS.** Jinja auto-escapes output, so something like `<script>` typed into a note is displayed as text rather than run.

**Safe deletes.** Deleting only works with a POST request (a plain link can't delete anything) and asks for confirmation first.

**Charts.** The category chart follows both filters. The monthly chart ignores the month filter so you always see every month, but it respects the category filter.

**Testing.** pytest tests run against a temporary database, so real data is never touched. They cover valid and invalid input, edit and delete, filters and summary totals, HTML escaping and SQL injection attempts.

## Possible improvements

- User accounts so each person sees only their own expenses
- Export to CSV
- Switch to PostgreSQL for multi-user use