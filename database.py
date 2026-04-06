import sqlite3
from datetime import datetime, timedelta

from config import DB_PATH
from models import Transaction, Budget, Saving, Envelope, DistributionRule


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            type TEXT NOT NULL,
            category TEXT NOT NULL,
            amount REAL NOT NULL,
            currency TEXT NOT NULL DEFAULT 'KZT',
            description TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS budgets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            monthly_limit REAL NOT NULL,
            currency TEXT NOT NULL DEFAULT 'KZT',
            UNIQUE(category, currency)
        );

        CREATE TABLE IF NOT EXISTS envelopes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            balance REAL NOT NULL DEFAULT 0,
            currency TEXT NOT NULL DEFAULT 'KZT',
            UNIQUE(category, currency)
        );

        CREATE TABLE IF NOT EXISTS distribution_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            percent REAL NOT NULL,
            currency TEXT NOT NULL DEFAULT 'KZT',
            UNIQUE(category, currency)
        );

        CREATE TABLE IF NOT EXISTS savings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            target_amount REAL NOT NULL,
            current_amount REAL NOT NULL DEFAULT 0,
            currency TEXT NOT NULL DEFAULT 'KZT'
        );
    """)
    conn.commit()
    conn.close()


# --- Transactions ---

def add_transaction(t: Transaction) -> int:
    conn = get_connection()
    cur = conn.execute(
        "INSERT INTO transactions (date, type, category, amount, currency, description, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (t.date, t.type, t.category, t.amount, t.currency, t.description, t.created_at),
    )
    conn.commit()
    row_id = cur.lastrowid
    conn.close()
    return row_id


def delete_last_transaction(currency: str | None = None) -> Transaction | None:
    conn = get_connection()
    if currency:
        row = conn.execute(
            "SELECT * FROM transactions WHERE currency = ? ORDER BY id DESC LIMIT 1", (currency,)
        ).fetchone()
    else:
        row = conn.execute("SELECT * FROM transactions ORDER BY id DESC LIMIT 1").fetchone()
    if not row:
        conn.close()
        return None
    t = Transaction(**dict(row))
    conn.execute("DELETE FROM transactions WHERE id = ?", (row["id"],))
    conn.commit()
    conn.close()
    return t


def get_transactions(start_date: str, end_date: str, currency: str | None = None) -> list[Transaction]:
    conn = get_connection()
    if currency:
        rows = conn.execute(
            "SELECT * FROM transactions WHERE date >= ? AND date <= ? AND currency = ? ORDER BY date DESC",
            (start_date, end_date, currency),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM transactions WHERE date >= ? AND date <= ? ORDER BY date DESC",
            (start_date, end_date),
        ).fetchall()
    conn.close()
    return [Transaction(**dict(r)) for r in rows]


def get_last_n_transactions(n: int = 10, currency: str | None = None) -> list[Transaction]:
    conn = get_connection()
    if currency:
        rows = conn.execute(
            "SELECT * FROM transactions WHERE currency = ? ORDER BY id DESC LIMIT ?", (currency, n)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM transactions ORDER BY id DESC LIMIT ?", (n,)
        ).fetchall()
    conn.close()
    return [Transaction(**dict(r)) for r in rows]


def get_month_expenses(year: int, month: int, currency: str | None = None) -> list[Transaction]:
    start = f"{year}-{month:02d}-01"
    if month == 12:
        end = f"{year + 1}-01-01"
    else:
        end = f"{year}-{month + 1:02d}-01"
    conn = get_connection()
    if currency:
        rows = conn.execute(
            "SELECT * FROM transactions WHERE type = 'expense' AND date >= ? AND date < ? AND currency = ?",
            (start, end, currency),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM transactions WHERE type = 'expense' AND date >= ? AND date < ?",
            (start, end),
        ).fetchall()
    conn.close()
    return [Transaction(**dict(r)) for r in rows]


def get_month_income(year: int, month: int, currency: str | None = None) -> list[Transaction]:
    start = f"{year}-{month:02d}-01"
    if month == 12:
        end = f"{year + 1}-01-01"
    else:
        end = f"{year}-{month + 1:02d}-01"
    conn = get_connection()
    if currency:
        rows = conn.execute(
            "SELECT * FROM transactions WHERE type = 'income' AND date >= ? AND date < ? AND currency = ?",
            (start, end, currency),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM transactions WHERE type = 'income' AND date >= ? AND date < ?",
            (start, end),
        ).fetchall()
    conn.close()
    return [Transaction(**dict(r)) for r in rows]


def get_week_transactions(currency: str | None = None) -> list[Transaction]:
    today = datetime.now().date()
    week_ago = today - timedelta(days=7)
    return get_transactions(week_ago.isoformat(), today.isoformat(), currency)


def get_expenses_by_category(year: int, month: int, currency: str | None = None) -> dict[str, float]:
    expenses = get_month_expenses(year, month, currency)
    result: dict[str, float] = {}
    for t in expenses:
        result[t.category] = result.get(t.category, 0) + t.amount
    return result


def export_transactions_csv(start_date: str, end_date: str, currency: str | None = None) -> str:
    transactions = get_transactions(start_date, end_date, currency)
    lines = ["Дата,Тип,Категория,Сумма,Валюта,Описание"]
    for t in transactions:
        lines.append(f"{t.date},{t.type},{t.category},{t.amount},{t.currency},{t.description}")
    return "\n".join(lines)


# --- Budgets ---

def set_budget(category: str, monthly_limit: float, currency: str = "KZT"):
    conn = get_connection()
    conn.execute(
        "INSERT INTO budgets (category, monthly_limit, currency) VALUES (?, ?, ?) "
        "ON CONFLICT(category, currency) DO UPDATE SET monthly_limit = ?",
        (category, monthly_limit, currency, monthly_limit),
    )
    conn.commit()
    conn.close()


def get_all_budgets(currency: str | None = None) -> list[Budget]:
    conn = get_connection()
    if currency:
        rows = conn.execute("SELECT * FROM budgets WHERE currency = ?", (currency,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM budgets").fetchall()
    conn.close()
    return [Budget(**dict(r)) for r in rows]


def get_budget(category: str, currency: str = "KZT") -> Budget | None:
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM budgets WHERE category = ? AND currency = ?", (category, currency)
    ).fetchone()
    conn.close()
    return Budget(**dict(row)) if row else None


# --- Envelopes (конверты) ---

def get_envelope(category: str, currency: str) -> Envelope | None:
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM envelopes WHERE category = ? AND currency = ?", (category, currency)
    ).fetchone()
    conn.close()
    return Envelope(**dict(row)) if row else None


def get_all_envelopes(currency: str) -> list[Envelope]:
    conn = get_connection()
    rows = conn.execute("SELECT * FROM envelopes WHERE currency = ? ORDER BY category", (currency,)).fetchall()
    conn.close()
    return [Envelope(**dict(r)) for r in rows]


def set_envelope_balance(category: str, amount: float, currency: str):
    conn = get_connection()
    conn.execute(
        "INSERT INTO envelopes (category, balance, currency) VALUES (?, ?, ?) "
        "ON CONFLICT(category, currency) DO UPDATE SET balance = balance + ?",
        (category, amount, currency, amount),
    )
    conn.commit()
    conn.close()


def spend_from_envelope(category: str, amount: float, currency: str) -> bool:
    conn = get_connection()
    row = conn.execute(
        "SELECT balance FROM envelopes WHERE category = ? AND currency = ?", (category, currency)
    ).fetchone()
    if not row:
        conn.close()
        return False
    conn.execute(
        "UPDATE envelopes SET balance = balance - ? WHERE category = ? AND currency = ?",
        (amount, category, currency),
    )
    conn.commit()
    conn.close()
    return True


def transfer_envelope(from_cat: str, to_cat: str, amount: float, currency: str) -> bool:
    conn = get_connection()
    row = conn.execute(
        "SELECT balance FROM envelopes WHERE category = ? AND currency = ?", (from_cat, currency)
    ).fetchone()
    if not row or row["balance"] < amount:
        conn.close()
        return False
    conn.execute(
        "UPDATE envelopes SET balance = balance - ? WHERE category = ? AND currency = ?",
        (amount, from_cat, currency),
    )
    conn.execute(
        "INSERT INTO envelopes (category, balance, currency) VALUES (?, ?, ?) "
        "ON CONFLICT(category, currency) DO UPDATE SET balance = balance + ?",
        (to_cat, amount, currency, amount),
    )
    conn.commit()
    conn.close()
    return True


# --- Distribution rules (шаблон распределения) ---

def set_distribution_rule(category: str, percent: float, currency: str):
    conn = get_connection()
    conn.execute(
        "INSERT INTO distribution_rules (category, percent, currency) VALUES (?, ?, ?) "
        "ON CONFLICT(category, currency) DO UPDATE SET percent = ?",
        (category, percent, currency, percent),
    )
    conn.commit()
    conn.close()


def get_distribution_rules(currency: str) -> list[DistributionRule]:
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM distribution_rules WHERE currency = ? ORDER BY percent DESC", (currency,)
    ).fetchall()
    conn.close()
    return [DistributionRule(**dict(r)) for r in rows]


def clear_distribution_rules(currency: str):
    conn = get_connection()
    conn.execute("DELETE FROM distribution_rules WHERE currency = ?", (currency,))
    conn.commit()
    conn.close()


def distribute_income(amount: float, currency: str) -> list[tuple[str, float]]:
    """Распределяет доход по конвертам согласно правилам. Возвращает [(категория, сумма)]."""
    rules = get_distribution_rules(currency)
    if not rules:
        return []
    result = []
    for rule in rules:
        portion = round(amount * rule.percent / 100, 0)
        set_envelope_balance(rule.category, portion, currency)
        result.append((rule.category, portion))
    return result


# --- Savings ---

def add_saving(name: str, target_amount: float, currency: str = "KZT") -> int:
    conn = get_connection()
    cur = conn.execute(
        "INSERT INTO savings (name, target_amount, current_amount, currency) VALUES (?, ?, 0, ?)",
        (name, target_amount, currency),
    )
    conn.commit()
    row_id = cur.lastrowid
    conn.close()
    return row_id


def add_to_saving(saving_id: int, amount: float):
    conn = get_connection()
    conn.execute(
        "UPDATE savings SET current_amount = current_amount + ? WHERE id = ?",
        (amount, saving_id),
    )
    conn.commit()
    conn.close()


def get_all_savings(currency: str | None = None) -> list[Saving]:
    conn = get_connection()
    if currency:
        rows = conn.execute("SELECT * FROM savings WHERE currency = ?", (currency,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM savings").fetchall()
    conn.close()
    return [Saving(**dict(r)) for r in rows]
