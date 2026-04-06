import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

DB_PATH = os.path.join(os.path.dirname(__file__), "finance.db")

EXPENSE_CATEGORIES = [
    "Вещи", "Родителям", "Продукты", "Накопление", "Хобби",
    "Коммуналка", "Отпуск", "Помощь", "Дорога",
    "Спорт", "Домой", "Сладости", "Детям",
    "Машина", "Токмок", "Лейла", "Подарки",
    "Лекарство", "Больницы", "Связь",
    "Прочее",
]

INCOME_CATEGORIES = [
    "Зарплата", "Бизнес", "Подработка", "Другое",
]

ALL_CATEGORIES = EXPENSE_CATEGORIES + INCOME_CATEGORIES

CURRENCIES = ["KZT", "KGS"]
DEFAULT_CURRENCY = "KZT"
