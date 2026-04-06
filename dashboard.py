import io
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
from matplotlib import rcParams

rcParams["font.family"] = "DejaVu Sans"

import database as db


COLORS = [
    "#FF6384", "#36A2EB", "#FFCE56", "#4BC0C0", "#9966FF",
    "#FF9F40", "#C9CBCF", "#7BC8A4", "#E7E9ED", "#F7464A",
    "#46BFBD", "#FDB45C", "#949FB1", "#4D5360", "#AC64AD",
    "#63FF84",
]

CURRENCY_NAMES = {"KZT": "Тенге", "KGS": "Сом"}


def generate_month_dashboard(year: int, month: int, currency: str) -> io.BytesIO:
    expenses = db.get_month_expenses(year, month, currency)
    incomes = db.get_month_income(year, month, currency)
    budgets = db.get_all_budgets(currency)

    total_expense = sum(t.amount for t in expenses)
    total_income = sum(t.amount for t in incomes)

    by_category = db.get_expenses_by_category(year, month, currency)

    month_names = [
        "", "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
        "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
    ]
    cur_name = CURRENCY_NAMES.get(currency, currency)

    fig, axes = plt.subplots(1, 2, figsize=(14, 7), gridspec_kw={"width_ratios": [1, 1]})
    fig.suptitle(f"{cur_name} ({currency}) — {month_names[month]} {year}", fontsize=16, fontweight="bold")

    # --- Pie chart ---
    ax_pie = axes[0]
    if by_category:
        categories = list(by_category.keys())
        amounts = list(by_category.values())
        colors = COLORS[: len(categories)]
        ax_pie.pie(
            amounts,
            labels=categories,
            colors=colors,
            autopct=lambda pct: f"{pct:.0f}%",
            startangle=140,
            textprops={"fontsize": 9},
        )
        ax_pie.set_title("Расходы по категориям", fontsize=12)
    else:
        ax_pie.text(0.5, 0.5, "Нет расходов", ha="center", va="center", fontsize=14)
        ax_pie.set_title("Расходы по категориям", fontsize=12)

    # --- Budget bars ---
    ax_bar = axes[1]
    if budgets and by_category:
        budget_cats = []
        budget_spent = []
        budget_limits = []
        bar_colors = []
        for b in budgets:
            spent = by_category.get(b.category, 0)
            budget_cats.append(b.category)
            budget_spent.append(spent)
            budget_limits.append(b.monthly_limit)
            ratio = spent / b.monthly_limit if b.monthly_limit > 0 else 0
            if ratio >= 1.0:
                bar_colors.append("#FF4444")
            elif ratio >= 0.8:
                bar_colors.append("#FFaa00")
            else:
                bar_colors.append("#44BB44")

        y_pos = range(len(budget_cats))
        ax_bar.barh(y_pos, budget_spent, color=bar_colors, height=0.6, label="Потрачено")
        ax_bar.barh(y_pos, budget_limits, color="#E0E0E0", height=0.6, alpha=0.3, label="Лимит")
        ax_bar.set_yticks(y_pos)
        ax_bar.set_yticklabels(budget_cats, fontsize=9)
        ax_bar.set_title("Лимиты", fontsize=12)
        ax_bar.legend(fontsize=8)
        ax_bar.xaxis.set_major_formatter(ticker.FuncFormatter(lambda x, _: f"{x:,.0f}"))
    else:
        ax_bar.text(0.5, 0.5, "Лимиты не установлены", ha="center", va="center", fontsize=12)
        ax_bar.set_title("Лимиты", fontsize=12)
        ax_bar.axis("off")

    # --- Summary text ---
    summary = (
        f"Доходы: {total_income:,.0f} {currency}  |  "
        f"Расходы: {total_expense:,.0f} {currency}  |  "
        f"Баланс: {total_income - total_expense:,.0f} {currency}"
    )
    fig.text(0.5, 0.02, summary, ha="center", fontsize=12, fontweight="bold",
             bbox=dict(boxstyle="round,pad=0.5", facecolor="#f0f0f0", alpha=0.8))

    plt.tight_layout(rect=[0, 0.06, 1, 0.95])

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf


def generate_week_dashboard(currency: str) -> io.BytesIO:
    transactions = db.get_week_transactions(currency)
    expenses = [t for t in transactions if t.type == "expense"]
    incomes = [t for t in transactions if t.type == "income"]

    total_expense = sum(t.amount for t in expenses)
    total_income = sum(t.amount for t in incomes)

    by_category: dict[str, float] = {}
    for t in expenses:
        by_category[t.category] = by_category.get(t.category, 0) + t.amount

    cur_name = CURRENCY_NAMES.get(currency, currency)

    fig, ax = plt.subplots(figsize=(8, 6))
    fig.suptitle(f"{cur_name} ({currency}) — Расходы за неделю", fontsize=16, fontweight="bold")

    if by_category:
        categories = list(by_category.keys())
        amounts = list(by_category.values())
        colors = COLORS[: len(categories)]
        bars = ax.barh(categories, amounts, color=colors, height=0.6)
        ax.xaxis.set_major_formatter(ticker.FuncFormatter(lambda x, _: f"{x:,.0f}"))
        for bar, amount in zip(bars, amounts):
            ax.text(bar.get_width() + max(amounts) * 0.02, bar.get_y() + bar.get_height() / 2,
                    f"{amount:,.0f}", va="center", fontsize=9)
    else:
        ax.text(0.5, 0.5, "Нет расходов за неделю", ha="center", va="center", fontsize=14)
        ax.axis("off")

    summary = (
        f"Доходы: {total_income:,.0f} {currency}  |  "
        f"Расходы: {total_expense:,.0f} {currency}  |  "
        f"Баланс: {total_income - total_expense:,.0f} {currency}"
    )
    fig.text(0.5, 0.02, summary, ha="center", fontsize=11, fontweight="bold",
             bbox=dict(boxstyle="round,pad=0.5", facecolor="#f0f0f0", alpha=0.8))

    plt.tight_layout(rect=[0, 0.06, 1, 0.95])

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf
