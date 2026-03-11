from flask import Flask, render_template, request, redirect, session
import sqlite3
import numpy as np
from sklearn.linear_model import LinearRegression
import re
from datetime import datetime

app = Flask(__name__)
app.secret_key = "secret"


def get_db():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn


def get_current_month():
    return datetime.now().strftime("%Y-%m")


def init_db():
    db = get_db()

    db.execute("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        company TEXT,
        email TEXT UNIQUE,
        password TEXT,
        country TEXT,
        business_type TEXT
    )
    """)

    db.execute("""
    CREATE TABLE IF NOT EXISTS revenue(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        amount REAL,
        revenue_month TEXT
    )
    """)

    db.execute("""
    CREATE TABLE IF NOT EXISTS expense_categories(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        group_name TEXT,
        name TEXT
    )
    """)

    db.execute("""
    CREATE TABLE IF NOT EXISTS expenses(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        category_id INTEGER,
        amount REAL,
        expense_month TEXT
    )
    """)

    db.commit()
    db.close()


init_db()


def predict_revenue(data):
    if len(data) < 2:
        return 0

    X = np.arange(len(data)).reshape(-1, 1)
    y = np.array(data)

    model = LinearRegression()
    model.fit(X, y)

    next_point = np.array([[len(data)]])
    prediction = model.predict(next_point)

    return float(prediction[0])


def valid_password(password):
    if len(password) < 6:
        return False, "Паролата трябва да е поне 6 символа."
    if not re.search(r"[A-Z]", password):
        return False, "Паролата трябва да има поне 1 главна буква."
    if not re.search(r"\d", password):
        return False, "Паролата трябва да има поне 1 цифра."
    return True, ""


def get_tax_rate(country, business_type):
    tax_table = {
        "Bulgaria": {
            "services": 0.10,
            "trade": 0.10,
            "manufacturing": 0.10
        },
        "Germany": {
            "services": 0.15,
            "trade": 0.15,
            "manufacturing": 0.15
        },
        "Romania": {
            "services": 0.16,
            "trade": 0.16,
            "manufacturing": 0.16
        }
    }

    return tax_table.get(country, {}).get(business_type, 0.10)


def create_default_categories(user_id):
    db = get_db()

    existing = db.execute(
        "SELECT COUNT(*) as count FROM expense_categories WHERE user_id=?",
        (user_id,)
    ).fetchone()

    if existing["count"] == 0:
        default_categories = [
            ("Operating Costs", "Rent"),
            ("Operating Costs", "Electricity"),
            ("Operating Costs", "Water"),
            ("Operating Costs", "Internet"),

            ("Personnel", "Salaries"),
            ("Personnel", "Insurance"),
            ("Personnel", "Bonuses"),

            ("Marketing", "Advertising"),
            ("Marketing", "Social Media"),
            ("Marketing", "Design"),

            ("Transport", "Fuel"),
            ("Transport", "Courier"),
            ("Transport", "Maintenance"),

            ("Materials and Goods", "Raw Materials"),
            ("Materials and Goods", "Goods for Resale"),
            ("Materials and Goods", "Packaging"),

            ("External Services", "Accounting"),
            ("External Services", "Legal Services"),
            ("External Services", "Software"),
            ("External Services", "Consulting"),

            ("Taxes and Fees", "Bank Fees"),
            ("Taxes and Fees", "Local Fees"),
            ("Taxes and Fees", "Government Fees")
        ]

        for group_name, name in default_categories:
            db.execute(
                "INSERT INTO expense_categories (user_id, group_name, name) VALUES (?, ?, ?)",
                (user_id, group_name, name)
            )

        db.commit()

    db.close()


@app.route("/")
def home():
    if "user_id" in session:
        return redirect("/dashboard")
    return redirect("/login")


@app.route("/register", methods=["GET", "POST"])
def register():
    error = ""

    if request.method == "POST":
        company = request.form["company"]
        email = request.form["email"]
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]
        country = request.form["country"]
        business_type = request.form["business_type"]

        if password != confirm_password:
            error = "Паролите не съвпадат."
            return render_template("register.html", error=error)

        is_valid, message = valid_password(password)
        if not is_valid:
            error = message
            return render_template("register.html", error=error)

        db = get_db()

        try:
            db.execute(
                """
                INSERT INTO users (company, email, password, country, business_type)
                VALUES (?, ?, ?, ?, ?)
                """,
                (company, email, password, country, business_type)
            )
            db.commit()

            user = db.execute(
                "SELECT id FROM users WHERE email=?",
                (email,)
            ).fetchone()

            db.close()
            create_default_categories(user["id"])

        except sqlite3.IntegrityError:
            db.close()
            error = "Този имейл вече съществува."
            return render_template("register.html", error=error)

        return redirect("/login")

    return render_template("register.html", error=error)


@app.route("/login", methods=["GET", "POST"])
def login():
    error = ""

    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE email=? AND password=?",
            (email, password)
        ).fetchone()
        db.close()

        if user:
            session["user_id"] = user["id"]
            return redirect("/dashboard")
        else:
            error = "Грешен имейл или парола."

    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


@app.route("/dashboard", methods=["GET", "POST"])
def dashboard():
    if "user_id" not in session:
        return redirect("/login")

    db = get_db()
    current_month = get_current_month()
    action = request.form.get("action")

    if request.method == "POST":
        if action == "add_revenue":
            amount = request.form["amount"]
            db.execute(
                "INSERT INTO revenue (user_id, amount, revenue_month) VALUES (?, ?, ?)",
                (session["user_id"], amount, current_month)
            )
            db.commit()

        elif action == "add_category":
            group_name = request.form["group_name"].strip()
            category_name = request.form["category_name"].strip()

            if group_name and category_name:
                db.execute(
                    "INSERT INTO expense_categories (user_id, group_name, name) VALUES (?, ?, ?)",
                    (session["user_id"], group_name, category_name)
                )
                db.commit()

        elif action == "add_expense":
            category_id = request.form["category_id"]
            amount = request.form["expense_amount"]

            db.execute(
                """
                INSERT INTO expenses (user_id, category_id, amount, expense_month)
                VALUES (?, ?, ?, ?)
                """,
                (session["user_id"], category_id, amount, current_month)
            )
            db.commit()

    user = db.execute(
        """
        SELECT company, country, business_type
        FROM users
        WHERE id=?
        """,
        (session["user_id"],)
    ).fetchone()

    revenues = db.execute(
        """
        SELECT amount
        FROM revenue
        WHERE user_id=? AND revenue_month=?
        """,
        (session["user_id"], current_month)
    ).fetchall()

    categories = db.execute(
        """
        SELECT id, group_name, name
        FROM expense_categories
        WHERE user_id=?
        ORDER BY group_name, name
        """,
        (session["user_id"],)
    ).fetchall()

    expense_rows = db.execute(
        """
        SELECT c.group_name, c.name, SUM(e.amount) as total
        FROM expenses e
        JOIN expense_categories c ON e.category_id = c.id
        WHERE e.user_id=? AND e.expense_month=?
        GROUP BY c.group_name, c.name
        ORDER BY c.group_name, c.name
        """,
        (session["user_id"], current_month)
    ).fetchall()

    grouped_expenses = db.execute(
        """
        SELECT c.group_name, SUM(e.amount) as total
        FROM expenses e
        JOIN expense_categories c ON e.category_id = c.id
        WHERE e.user_id=? AND e.expense_month=?
        GROUP BY c.group_name
        ORDER BY total DESC
        """,
        (session["user_id"], current_month)
    ).fetchall()

    db.close()

    revenue_values = [r["amount"] for r in revenues]
    revenue_labels = list(range(1, len(revenue_values) + 1))

    total_revenue = sum(revenue_values)
    total_expenses = sum([row["total"] for row in expense_rows])
    profit = total_revenue - total_expenses

    country = user["country"] if user else "Bulgaria"
    business_type = user["business_type"] if user else "services"
    tax_rate = get_tax_rate(country, business_type)
    tax = profit * tax_rate if profit > 0 else 0

    prediction = predict_revenue(revenue_values)

    expense_group_labels = [row["group_name"] for row in grouped_expenses]
    expense_group_values = [row["total"] for row in grouped_expenses]

    return render_template(
        "dashboard.html",
        company=user["company"] if user else "Company",
        country=country,
        business_type=business_type,
        current_month=current_month,
        total=round(total_revenue, 2),
        expenses=round(total_expenses, 2),
        profit=round(profit, 2),
        tax=round(tax, 2),
        prediction=round(prediction, 2),
        tax_percent=int(tax_rate * 100),
        labels=revenue_labels,
        values=revenue_values,
        categories=categories,
        expense_rows=expense_rows,
        expense_group_labels=expense_group_labels,
        expense_group_values=expense_group_values
    )


if __name__ == "__main__":
    app.run(debug=True)