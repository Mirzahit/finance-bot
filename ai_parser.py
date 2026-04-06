import json
from datetime import datetime

from openai import OpenAI
from config import OPENAI_API_KEY, EXPENSE_CATEGORIES, INCOME_CATEGORIES, CURRENCIES

client = OpenAI(api_key=OPENAI_API_KEY)

SYSTEM_PROMPT = f"""Ты финансовый ассистент. Из текста пользователя извлеки финансовые операции.

Категории расходов: {', '.join(EXPENSE_CATEGORIES)}
Категории доходов: {', '.join(INCOME_CATEGORIES)}
Валюты: {', '.join(CURRENCIES)}

Правила:
- Если пользователь говорит о трате/покупке — type = "expense"
- Если пользователь говорит о получении денег/зарплате/поступлении — type = "income"
- "дал" кому-то = расход (подарки/детям/прочее)
- Если валюта не указана, используй "KZT"
- Если слово "тенге" — валюта KZT, если "сом" — валюта KGS
- Если в начале текста указана валюта (напр. "Расходы ... сом"), она применяется ко всем записям
- Если категория не подходит ни под одну — используй "Прочее" для расходов или "Другое" для доходов
- Дата: если не указана, используй сегодня ({datetime.now().strftime('%Y-%m-%d')})

Если в тексте НЕСКОЛЬКО операций (список), верни JSON массив.
Если ОДНА операция, тоже верни JSON массив с одним элементом.

Верни ТОЛЬКО JSON массив без markdown:
[{{"type": "income|expense", "category": "...", "amount": число, "currency": "KZT|KGS", "description": "краткое описание", "date": "YYYY-MM-DD"}}]"""


async def parse_transactions(text: str) -> list[dict] | None:
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ],
            max_tokens=2048,
            temperature=0,
        )
        response_text = response.choices[0].message.content.strip()
        if response_text.startswith("```"):
            response_text = response_text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        result = json.loads(response_text)
        if isinstance(result, dict):
            return [result]
        return result
    except Exception as e:
        print(f"AI parse error: {e}")
        return None
