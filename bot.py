import asyncio
import logging
import os
import tempfile
from datetime import datetime

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import (
    BufferedInputFile,
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

import config
import database as db
from ai_parser import parse_transactions
from speech import transcribe_voice
from dashboard import generate_month_dashboard, generate_week_dashboard
from models import Transaction

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=config.TELEGRAM_BOT_TOKEN)
dp = Dispatcher()


# --- Клавиатуры ---

main_keyboard = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🇰🇿 Тенге (KZT)"), KeyboardButton(text="🇰🇬 Сом (KGS)")],
        [KeyboardButton(text="📋 История")],
    ],
    resize_keyboard=True,
)


def wallet_keyboard(currency: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📊 Дашборд", callback_data=f"dashboard_{currency}"),
            InlineKeyboardButton(text="📅 Неделя", callback_data=f"week_{currency}"),
        ],
        [
            InlineKeyboardButton(text="✉️ Конверты", callback_data=f"envelopes_{currency}"),
            InlineKeyboardButton(text="💰 Накопления", callback_data=f"savings_{currency}"),
        ],
        [
            InlineKeyboardButton(text="📤 Экспорт", callback_data=f"export_{currency}"),
            InlineKeyboardButton(text="📋 История", callback_data=f"history_{currency}"),
        ],
        [
            InlineKeyboardButton(text="❌ Удалить последнюю", callback_data=f"delete_{currency}"),
        ],
    ])


# --- FSM ---

class SavingStates(StatesGroup):
    waiting_name = State()
    waiting_target = State()
    waiting_add_amount = State()


class LimitStates(StatesGroup):
    waiting_amount = State()


class EnvelopeStates(StatesGroup):
    waiting_amount = State()
    waiting_transfer_amount = State()


# --- /start ---

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer(
        "Привет! Я твой финансовый ассистент 💵\n\n"
        "У тебя два кошелька:\n"
        "🇰🇿 **Тенге (KZT)**\n"
        "🇰🇬 **Сом (KGS)**\n\n"
        "Просто отправь голосовое или текст с расходом:\n"
        "  «продукты 5000 тенге»\n"
        "  «молоко 200 сом»\n\n"
        "Выбери кошелёк внизу 👇",
        reply_markup=main_keyboard,
        parse_mode="Markdown",
    )


# --- Выбор кошелька ---

@dp.message(F.text == "🇰🇿 Тенге (KZT)")
async def btn_wallet_kzt(message: types.Message):
    now = datetime.now()
    expenses = db.get_month_expenses(now.year, now.month, "KZT")
    incomes = db.get_month_income(now.year, now.month, "KZT")
    total_exp = sum(t.amount for t in expenses)
    total_inc = sum(t.amount for t in incomes)
    await message.answer(
        f"🇰🇿 **Кошелёк Тенге (KZT)**\n\n"
        f"Доходы за месяц: {total_inc:,.0f} KZT\n"
        f"Расходы за месяц: {total_exp:,.0f} KZT\n"
        f"Баланс: {total_inc - total_exp:,.0f} KZT\n\n"
        f"Выбери действие:",
        reply_markup=wallet_keyboard("KZT"),
        parse_mode="Markdown",
    )


@dp.message(F.text == "🇰🇬 Сом (KGS)")
async def btn_wallet_kgs(message: types.Message):
    now = datetime.now()
    expenses = db.get_month_expenses(now.year, now.month, "KGS")
    incomes = db.get_month_income(now.year, now.month, "KGS")
    total_exp = sum(t.amount for t in expenses)
    total_inc = sum(t.amount for t in incomes)
    await message.answer(
        f"🇰🇬 **Кошелёк Сом (KGS)**\n\n"
        f"Доходы за месяц: {total_inc:,.0f} KGS\n"
        f"Расходы за месяц: {total_exp:,.0f} KGS\n"
        f"Баланс: {total_inc - total_exp:,.0f} KGS\n\n"
        f"Выбери действие:",
        reply_markup=wallet_keyboard("KGS"),
        parse_mode="Markdown",
    )


# --- Callbacks: дашборд ---

@dp.callback_query(F.data.startswith("dashboard_"))
async def cb_dashboard(callback: types.CallbackQuery):
    currency = callback.data.replace("dashboard_", "")
    now = datetime.now()
    buf = generate_month_dashboard(now.year, now.month, currency)
    photo = BufferedInputFile(buf.read(), filename="dashboard.png")
    cur_name = "Тенге" if currency == "KZT" else "Сом"
    await callback.message.answer_photo(photo, caption=f"Дашборд {cur_name} — {now.strftime('%B %Y')}")
    await callback.answer()


@dp.callback_query(F.data.startswith("week_"))
async def cb_week(callback: types.CallbackQuery):
    currency = callback.data.replace("week_", "")
    buf = generate_week_dashboard(currency)
    photo = BufferedInputFile(buf.read(), filename="week.png")
    cur_name = "Тенге" if currency == "KZT" else "Сом"
    await callback.message.answer_photo(photo, caption=f"Неделя — {cur_name}")
    await callback.answer()


# --- Callbacks: история ---

@dp.callback_query(F.data.startswith("history_"))
async def cb_history(callback: types.CallbackQuery):
    currency = callback.data.replace("history_", "")
    transactions = db.get_last_n_transactions(10, currency)
    if not transactions:
        await callback.message.answer(f"Нет записей в {currency}.")
        await callback.answer()
        return
    lines = []
    for t in transactions:
        emoji = "🟢" if t.type == "income" else "🔴"
        lines.append(f"{emoji} {t.date} | {t.category} | {t.amount:,.0f} {t.currency} | {t.description}")
    await callback.message.answer(f"Последние 10 записей ({currency}):\n\n" + "\n".join(lines))
    await callback.answer()


# --- Callbacks: лимиты ---

@dp.callback_query(F.data.startswith("limits_"))
async def cb_limits(callback: types.CallbackQuery):
    currency = callback.data.replace("limits_", "")
    budgets = db.get_all_budgets(currency)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Установить лимит", callback_data=f"set_limit_{currency}")]
    ])

    if not budgets:
        await callback.message.answer(f"Лимиты для {currency} не установлены.", reply_markup=kb)
        await callback.answer()
        return

    now = datetime.now()
    by_category = db.get_expenses_by_category(now.year, now.month, currency)

    lines = []
    for b in budgets:
        spent = by_category.get(b.category, 0)
        remaining = b.monthly_limit - spent
        ratio = spent / b.monthly_limit if b.monthly_limit > 0 else 0
        if ratio >= 1.0:
            bar = "🔴"
        elif ratio >= 0.8:
            bar = "🟡"
        else:
            bar = "🟢"
        lines.append(f"{bar} {b.category}: {spent:,.0f} / {b.monthly_limit:,.0f} {currency} (ост: {remaining:,.0f})")

    await callback.message.answer(f"Лимиты ({currency}):\n\n" + "\n".join(lines), reply_markup=kb)
    await callback.answer()


@dp.callback_query(F.data.startswith("set_limit_"))
async def cb_set_limit(callback: types.CallbackQuery, state: FSMContext):
    currency = callback.data.replace("set_limit_", "")
    await state.update_data(limit_currency=currency)
    cats = config.EXPENSE_CATEGORIES
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=cat, callback_data=f"lcat_{currency}_{cat}")]
        for cat in cats
    ])
    await callback.message.answer(f"Выбери категорию для лимита ({currency}):", reply_markup=kb)
    await callback.answer()


@dp.callback_query(F.data.startswith("lcat_"))
async def cb_limit_category(callback: types.CallbackQuery, state: FSMContext):
    parts = callback.data.split("_", 2)
    currency = parts[1]
    category = parts[2]
    await state.update_data(limit_category=category, limit_currency=currency)
    await callback.message.answer(f"Категория: {category} ({currency})\nВведи месячный лимит:")
    await state.set_state(LimitStates.waiting_amount)
    await callback.answer()


@dp.message(LimitStates.waiting_amount)
async def limit_amount_entered(message: types.Message, state: FSMContext):
    try:
        amount = float(message.text.split()[0])
    except ValueError:
        await message.answer("Введи число.")
        return
    data = await state.get_data()
    category = data["limit_category"]
    currency = data["limit_currency"]
    db.set_budget(category, amount, currency)
    await message.answer(f"✅ Лимит: {category} — {amount:,.0f} {currency}/мес")
    await state.clear()


# --- Callbacks: конверты ---

@dp.callback_query(F.data.startswith("envelopes_"))
async def cb_envelopes(callback: types.CallbackQuery):
    currency = callback.data.replace("envelopes_", "")
    envelopes = db.get_all_envelopes(currency)
    rules = db.get_distribution_rules(currency)

    buttons = [
        [InlineKeyboardButton(text="💵 Положить сумму", callback_data=f"putenv_{currency}")],
    ]
    if len(envelopes) >= 2:
        buttons.append(
            [InlineKeyboardButton(text="🔄 Переложить деньги", callback_data=f"transfer_{currency}")]
        )

    kb = InlineKeyboardMarkup(inline_keyboard=buttons)

    if not envelopes:
        await callback.message.answer(
            f"✉️ Конверты ({currency})\n\n"
            f"Конвертов пока нет.\n"
            f"Нажми «💵 Положить сумму» чтобы разложить деньги.",
            reply_markup=kb,
        )
        await callback.answer()
        return

    total = sum(e.balance for e in envelopes)
    lines = []
    for e in envelopes:
        if e.balance > 0:
            status = "🟢"
        elif e.balance == 0:
            status = "⚪"
        else:
            status = "🔴"
        lines.append(f"{status} {e.category}: {e.balance:,.0f} {currency}")

    await callback.message.answer(
        f"✉️ Конверты ({currency})\n\nВсего: {total:,.0f} {currency}\n\n" + "\n".join(lines),
        reply_markup=kb,
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("putenv_"))
async def cb_put_envelope(callback: types.CallbackQuery, state: FSMContext):
    currency = callback.data.replace("putenv_", "")
    buttons = []
    for cat in config.EXPENSE_CATEGORIES:
        envelope = db.get_envelope(cat, currency)
        bal = f" ({envelope.balance:,.0f})" if envelope else ""
        buttons.append([InlineKeyboardButton(
            text=f"{cat}{bal}",
            callback_data=f"putcat_{currency}_{cat}",
        )])
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    await callback.message.answer(f"Выбери конверт для пополнения ({currency}):", reply_markup=kb)
    await callback.answer()


@dp.callback_query(F.data.startswith("putcat_"))
async def cb_put_category(callback: types.CallbackQuery, state: FSMContext):
    parts = callback.data.split("_", 2)
    currency = parts[1]
    category = parts[2]
    envelope = db.get_envelope(category, currency)
    bal = envelope.balance if envelope else 0
    await state.update_data(dist_currency=currency, dist_category=category)
    await callback.message.answer(
        f"Конверт: {category} (баланс: {bal:,.0f} {currency})\n"
        f"Введи сумму:"
    )
    await state.set_state(EnvelopeStates.waiting_amount)
    await callback.answer()


@dp.callback_query(F.data.startswith("setup_dist_"))
async def cb_setup_distribution(callback: types.CallbackQuery, state: FSMContext):
    currency = callback.data.replace("setup_dist_", "")
    rules = db.get_distribution_rules(currency)
    total_pct = sum(r.percent for r in rules)

    buttons = []
    for cat in config.EXPENSE_CATEGORIES:
        existing = next((r for r in rules if r.category == cat), None)
        pct_text = f" ({existing.percent:.0f}%)" if existing else ""
        buttons.append([InlineKeyboardButton(
            text=f"{cat}{pct_text}",
            callback_data=f"distcat_{currency}_{cat}",
        )])

    buttons.append([InlineKeyboardButton(text="🗑 Сбросить всё", callback_data=f"distreset_{currency}")])

    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    await callback.message.answer(
        f"📝 Распределение ({currency})\n"
        f"Занято: {total_pct:.0f}% из 100%\n\n"
        f"Нажми на категорию и укажи процент:",
        reply_markup=kb,
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("distcat_"))
async def cb_dist_category(callback: types.CallbackQuery, state: FSMContext):
    parts = callback.data.split("_", 2)
    currency = parts[1]
    category = parts[2]
    existing = next((r for r in db.get_distribution_rules(currency) if r.category == category), None)
    current = f" (сейчас {existing.percent:.0f}%)" if existing else ""

    await state.update_data(dist_currency=currency, dist_category=category)
    await callback.message.answer(
        f"Категория: {category}{current}\n"
        f"Введи процент (0 — убрать):"
    )
    await state.set_state(EnvelopeStates.waiting_percent)
    await callback.answer()


@dp.message(EnvelopeStates.waiting_amount)
async def envelope_amount_entered(message: types.Message, state: FSMContext):
    try:
        value = float(message.text.strip())
    except ValueError:
        await message.answer("Введи число.")
        return

    data = await state.get_data()
    currency = data["dist_currency"]
    category = data["dist_category"]

    if value <= 0:
        await message.answer("Сумма должна быть больше нуля.")
        return

    db.set_envelope_balance(category, value, currency)
    envelope = db.get_envelope(category, currency)
    bal = envelope.balance if envelope else value
    await message.answer(f"✅ +{value:,.0f} {currency} → «{category}»\nБаланс: {bal:,.0f} {currency}")
    await state.clear()


@dp.callback_query(F.data.startswith("distreset_"))
async def cb_dist_reset(callback: types.CallbackQuery):
    currency = callback.data.replace("distreset_", "")
    db.clear_distribution_rules(currency)
    await callback.message.answer(f"🗑 Распределение ({currency}) сброшено.")
    await callback.answer()


@dp.callback_query(F.data.startswith("transfer_"))
async def cb_transfer(callback: types.CallbackQuery, state: FSMContext):
    currency = callback.data.replace("transfer_", "")
    envelopes = db.get_all_envelopes(currency)

    if len(envelopes) < 2:
        await callback.message.answer("Нужно минимум 2 конверта для переноса.")
        await callback.answer()
        return

    buttons = []
    for e_from in envelopes:
        if e_from.balance > 0:
            for e_to in envelopes:
                if e_from.category != e_to.category:
                    buttons.append([InlineKeyboardButton(
                        text=f"{e_from.category} → {e_to.category} ({e_from.balance:,.0f})",
                        callback_data=f"xfer_{currency}_{e_from.category}_{e_to.category}",
                    )])

    if not buttons:
        await callback.message.answer("Все конверты пустые, нечего переносить.")
        await callback.answer()
        return

    kb = InlineKeyboardMarkup(inline_keyboard=buttons[:15])
    await callback.message.answer("Выбери откуда → куда:", reply_markup=kb)
    await callback.answer()


@dp.callback_query(F.data.startswith("xfer_"))
async def cb_transfer_select(callback: types.CallbackQuery, state: FSMContext):
    parts = callback.data.split("_", 3)
    currency = parts[1]
    from_cat = parts[2]
    to_cat = parts[3]
    await state.update_data(xfer_currency=currency, xfer_from=from_cat, xfer_to=to_cat)

    envelope = db.get_envelope(from_cat, currency)
    balance = envelope.balance if envelope else 0

    await callback.message.answer(
        f"🔄 {from_cat} → {to_cat}\n"
        f"Доступно в «{from_cat}»: {balance:,.0f} {currency}\n\n"
        f"Введи сумму для переноса:"
    )
    await state.set_state(EnvelopeStates.waiting_transfer_amount)
    await callback.answer()


@dp.message(EnvelopeStates.waiting_transfer_amount)
async def transfer_amount_entered(message: types.Message, state: FSMContext):
    try:
        amount = float(message.text.split()[0])
    except ValueError:
        await message.answer("Введи число.")
        return

    data = await state.get_data()
    currency = data["xfer_currency"]
    from_cat = data["xfer_from"]
    to_cat = data["xfer_to"]

    ok = db.transfer_envelope(from_cat, to_cat, amount, currency)
    if ok:
        e_from = db.get_envelope(from_cat, currency)
        e_to = db.get_envelope(to_cat, currency)
        await message.answer(
            f"✅ Перенесено {amount:,.0f} {currency}\n\n"
            f"  {from_cat}: {e_from.balance:,.0f if e_from else 0} {currency}\n"
            f"  {to_cat}: {e_to.balance:,.0f if e_to else 0} {currency}"
        )
    else:
        await message.answer("Недостаточно средств в конверте.")
    await state.clear()


# --- Callbacks: накопления ---

@dp.callback_query(F.data.startswith("savings_"))
async def cb_savings(callback: types.CallbackQuery):
    currency = callback.data.replace("savings_", "")
    savings = db.get_all_savings(currency)

    buttons = [[InlineKeyboardButton(text="🎯 Новая цель", callback_data=f"newsave_{currency}")]]
    for s in savings:
        buttons.append([InlineKeyboardButton(text=f"💵 Пополнить «{s.name}»", callback_data=f"addsave_{s.id}")])
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)

    if not savings:
        await callback.message.answer(f"Накоплений в {currency} нет. Создай первую цель!", reply_markup=kb)
        await callback.answer()
        return

    lines = []
    for s in savings:
        bar_len = 10
        filled = int(s.progress_percent / 100 * bar_len)
        bar = "█" * filled + "░" * (bar_len - filled)
        lines.append(
            f"💰 {s.name}\n"
            f"   [{bar}] {s.progress_percent:.0f}%\n"
            f"   {s.current_amount:,.0f} / {s.target_amount:,.0f} {s.currency}"
        )
    await callback.message.answer(f"Накопления ({currency}):\n\n" + "\n\n".join(lines), reply_markup=kb)
    await callback.answer()


@dp.callback_query(F.data.startswith("newsave_"))
async def cb_new_saving(callback: types.CallbackQuery, state: FSMContext):
    currency = callback.data.replace("newsave_", "")
    await state.update_data(saving_currency=currency)
    await callback.message.answer(f"Введи название цели накопления ({currency}):")
    await state.set_state(SavingStates.waiting_name)
    await callback.answer()


@dp.message(SavingStates.waiting_name)
async def saving_name_entered(message: types.Message, state: FSMContext):
    await state.update_data(saving_name=message.text)
    await message.answer(f"Цель: «{message.text}»\nВведи целевую сумму:")
    await state.set_state(SavingStates.waiting_target)


@dp.message(SavingStates.waiting_target)
async def saving_target_entered(message: types.Message, state: FSMContext):
    try:
        target = float(message.text.split()[0])
    except ValueError:
        await message.answer("Введи число.")
        return
    data = await state.get_data()
    name = data["saving_name"]
    currency = data["saving_currency"]
    saving_id = db.add_saving(name, target, currency)
    await message.answer(
        f"🎯 Цель создана!\n\n"
        f"Название: {name}\n"
        f"Сумма: {target:,.0f} {currency}\n"
        f"ID: {saving_id}"
    )
    await state.clear()


@dp.callback_query(F.data.startswith("addsave_"))
async def cb_add_saving(callback: types.CallbackQuery, state: FSMContext):
    saving_id = int(callback.data.replace("addsave_", ""))
    await state.update_data(saving_id=saving_id)
    await callback.message.answer(f"Введи сумму для пополнения:")
    await state.set_state(SavingStates.waiting_add_amount)
    await callback.answer()


@dp.message(SavingStates.waiting_add_amount)
async def saving_add_amount_entered(message: types.Message, state: FSMContext):
    try:
        amount = float(message.text.split()[0])
    except ValueError:
        await message.answer("Введи число.")
        return
    data = await state.get_data()
    saving_id = data["saving_id"]
    db.add_to_saving(saving_id, amount)
    savings = db.get_all_savings()
    saving = next((s for s in savings if s.id == saving_id), None)
    if saving:
        bar_len = 10
        filled = int(saving.progress_percent / 100 * bar_len)
        bar = "█" * filled + "░" * (bar_len - filled)
        await message.answer(
            f"✅ +{amount:,.0f} к «{saving.name}»\n\n"
            f"[{bar}] {saving.progress_percent:.0f}%\n"
            f"{saving.current_amount:,.0f} / {saving.target_amount:,.0f} {saving.currency}"
        )
    else:
        await message.answer(f"Добавлено {amount:,.0f}")
    await state.clear()


# --- Callbacks: экспорт ---

@dp.callback_query(F.data.startswith("export_"))
async def cb_export(callback: types.CallbackQuery):
    currency = callback.data.replace("export_", "")
    now = datetime.now()
    start = f"{now.year}-{now.month:02d}-01"
    end = now.strftime("%Y-%m-%d")
    csv_data = db.export_transactions_csv(start, end, currency)
    file = BufferedInputFile(csv_data.encode("utf-8"), filename=f"finance_{currency}_{start}_{end}.csv")
    await callback.message.answer_document(file, caption=f"Экспорт {currency} за {start} — {end}")
    await callback.answer()


# --- Кнопки: общая история и удаление ---

@dp.message(F.text == "📋 История")
async def btn_history(message: types.Message):
    transactions = db.get_last_n_transactions(10)
    if not transactions:
        await message.answer("Записей пока нет.")
        return
    lines = []
    for t in transactions:
        emoji = "🟢" if t.type == "income" else "🔴"
        flag = "🇰🇿" if t.currency == "KZT" else "🇰🇬"
        lines.append(f"{emoji}{flag} {t.date} | {t.category} | {t.amount:,.0f} {t.currency} | {t.description}")
    await message.answer("Последние 10 записей:\n\n" + "\n".join(lines))


@dp.callback_query(F.data.startswith("delete_"))
async def cb_delete(callback: types.CallbackQuery):
    currency = callback.data.replace("delete_", "")
    deleted = db.delete_last_transaction(currency)
    if deleted:
        await callback.message.answer(
            f"❌ Удалена ({currency}): {deleted.category} | {deleted.amount:,.0f} {deleted.currency} | {deleted.description}"
        )
    else:
        await callback.message.answer(f"Нет записей в {currency} для удаления.")
    await callback.answer()


# --- Обработка старых кнопок ---

IGNORED_BUTTON_TEXTS = {"📊 Дашборд", "📅 Неделя", "🚦 Лимиты", "💰 Накопления", "📤 Экспорт"}

@dp.message(F.text.in_(IGNORED_BUTTON_TEXTS))
async def btn_old_redirect(message: types.Message):
    await message.answer(
        "Выбери кошелёк, чтобы посмотреть отчёт 👇",
        reply_markup=main_keyboard,
    )


# --- Голос и текст ---

@dp.message(F.voice)
async def handle_voice(message: types.Message, state: FSMContext):
    current_state = await state.get_state()
    if current_state:
        return

    voice = message.voice
    file = await bot.get_file(voice.file_id)
    file_path = file.file_path

    with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as tmp:
        await bot.download_file(file_path, tmp)
        tmp_path = tmp.name

    try:
        text = await transcribe_voice(tmp_path)
        await message.answer(f"🎤 Распознано: «{text}»")
        await process_transaction_text(message, text)
    finally:
        os.unlink(tmp_path)


@dp.message(F.text)
async def handle_text(message: types.Message, state: FSMContext):
    current_state = await state.get_state()
    if current_state:
        return
    if message.text.startswith("/"):
        return
    await process_transaction_text(message, message.text)


async def process_transaction_text(message: types.Message, text: str):
    await message.answer("⏳ Обрабатываю...")

    parsed_list = await parse_transactions(text)
    if not parsed_list:
        await message.answer("Не удалось распознать операцию. Попробуй написать иначе.")
        return

    lines = []
    count = 0
    for parsed in parsed_list:
        amount = float(parsed.get("amount", 0))
        if amount <= 0:
            continue

        t = Transaction(
            id=None,
            date=parsed.get("date", datetime.now().strftime("%Y-%m-%d")),
            type=parsed.get("type", "expense"),
            category=parsed.get("category", "Прочее"),
            amount=amount,
            currency=parsed.get("currency", config.DEFAULT_CURRENCY),
            description=parsed.get("description", ""),
        )

        db.add_transaction(t)
        count += 1

        emoji = "🟢" if t.type == "income" else "🔴"
        flag = "🇰🇿" if t.currency == "KZT" else "🇰🇬"
        lines.append(f"{emoji}{flag} {t.category} | {t.amount:,.0f} {t.currency} | {t.description}")

        # Конверты: при расходе — вычитаем
        if t.type == "expense":
            envelope = db.get_envelope(t.category, t.currency)
            if envelope:
                db.spend_from_envelope(t.category, t.amount, t.currency)
                new_balance = envelope.balance - t.amount
                if new_balance < 0:
                    lines.append(f"  ⚠️ Конверт «{t.category}» в минусе: {new_balance:,.0f} {t.currency}")

    if not lines:
        await message.answer("Сумма должна быть больше нуля.")
        return

    response = f"✅ Записано {count} операций:\n\n" + "\n".join(lines)
    await message.answer(response)


async def main():
    db.init_db()
    logger.info("Bot started!")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
