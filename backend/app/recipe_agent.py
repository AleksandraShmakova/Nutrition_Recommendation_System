import json
import os
import re
import requests
import xml.etree.ElementTree as ET
from sqlalchemy.orm import Session
from sqlalchemy import text
from dotenv import load_dotenv

load_dotenv()  # Загружает переменные из .env

YANDEX_FOLDER_ID = os.getenv("YANDEX_FOLDER_ID")
YANDEX_API_KEY = os.getenv("YANDEX_API_KEY")

YANDEX_GPT_URL = "https://llm.api.cloud.yandex.net/foundationModels/v1/completion"
YANDEX_SEARCH_URL = "https://yandex.ru/search/xml"


def _search_web(query: str) -> str:
    """
    Ищет информацию в интернете через Yandex Search API v2 (POST, JSON).
    """
    print(f"Агент: ищем в интернете '{query}'")

    url = "https://searchapi.api.cloud.yandex.net/v2/web/search"
    headers = {
        "Authorization": f"Api-Key {YANDEX_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "query": {
            "searchType": "SEARCH_TYPE_RU",  # Русский поиск
            "queryText": query
        },
        "folderId": YANDEX_FOLDER_ID,
        "responseFormat": "FORMAT_XML"  # v2 возвращает XML в base64
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        print(f"Агент: статус ответа Search API v2 = {response.status_code}")

        if response.status_code != 200:
            print(f"Агент: ошибка Search API: {response.text[:300]}")
            return ""

        result = response.json()
        # v2 возвращает XML в base64 в поле rawData (или подобном)
        # Проверим структуру ответа
        raw_data = result.get("rawData", "")
        if not raw_data:
            print("Агент: в ответе нет поля rawData")
            return ""

        # Декодируем base64 в XML
        import base64
        xml_bytes = base64.b64decode(raw_data)
        root = ET.fromstring(xml_bytes)

        # Извлекаем сниппеты (passages)
        passages = root.findall(".//passage")
        context_parts = []
        for p in passages[:5]:
            if p.text:
                context_parts.append(p.text.strip())

        if not context_parts:
            titles = root.findall(".//title")
            context_parts = [t.text for t in titles[:5] if t.text]

        context = "\n".join(context_parts)
        print(f"Агент: найдено {len(context_parts)} фрагментов текста")
        return context

    except Exception as e:
        print(f"Агент: ошибка поиска: {e}")
        return ""

def _generate_recipe_with_gpt(context: str, products: list, diet_type: str) -> list:
    """
    Отправляет найденный контекст в YandexGPT для формирования рецепта.
    """
    product_names = ", ".join([p['name'] for p in products])
    prompt = (
        f"Ты — диетолог. На основе следующей информации из интернета составь 5 простых рецептов. "
        f"Продукты: {product_names}. Тип рациона: {diet_type}.\n\n"
        f"Информация из интернета:\n{context}\n\n"
        f"Ответ дай в формате JSON: список объектов с полями 'title', 'instructions', 'ingredients'. "
        f"Только JSON, без лишнего текста."
    )

    headers = {
        "Authorization": f"Api-Key {YANDEX_API_KEY}",
        "x-folder-id": YANDEX_FOLDER_ID,
        "Content-Type": "application/json"
    }
    payload = {
        "modelUri": f"gpt://{YANDEX_FOLDER_ID}/yandexgpt-lite",
        "completionOptions": {"stream": False, "temperature": 0.3, "maxTokens": 1000},
        "messages": [{"role": "user", "text": prompt}]
    }

    try:
        response = requests.post(YANDEX_GPT_URL, headers=headers, json=payload, timeout=30)
        response.raise_for_status()
        result = response.json()
        text_response = result["result"]["alternatives"][0]["message"]["text"]

        # Очищаем ответ от возможных markdown-оберток
        json_match = re.search(r'\[.*\]', text_response, re.DOTALL)
        if json_match:
            text_response = json_match.group(0)

        recipes = json.loads(text_response)
        for r in recipes:
            r["source_url"] = "https://yandex.ru/search/?text=" + product_names.replace(' ', '+')
        return recipes
    except Exception as e:
        print(f"Агент: ошибка YandexGPT: {e}")
        return [{
            "title": f"Рецепт с {products[0]['name'] if products else 'продуктами'}",
            "instructions": "Не удалось сгенерировать рецепт. Попробуйте позже.",
            "source_url": "https://example.com",
            "ingredients": [p['name'] for p in products[:3]]
        }]


def find_recipes(db: Session, ration_id: int, products: list, diet_type: str, meal_type: str = None) -> list:
    """
    Главная функция агента.
    meal_type: 'Завтрак', 'Обед', 'Ужин' или 'Перекус' (опционально).
    """
    # 1. Проверка кэша
    cache_query = text("SELECT title, instructions, source_url FROM ration_recipes WHERE ration_id = :r_id")
    cached = db.execute(cache_query, {"r_id": ration_id}).fetchall()

    if cached:
        print(f"Агент: найдено {len(cached)} рецептов в кэше для рациона {ration_id}")
        return [{"title": row[0], "instructions": row[1], "source_url": row[2]} for row in cached]

    # 2. Поиск в интернете
    print(f"Агент: кэш пуст, ищем в интернете для рациона {ration_id}")
    product_names = ", ".join([p['name'] for p in products[:2]])
    # --- ИТЕРАЦИЯ 2: FEATURE (поддержка meal_type) ---
    if meal_type:
        query = f"{meal_type.lower()} рецепт с {product_names} для {diet_type} рациона"
    else:
        query = f"рецепт с {product_names} для {diet_type} рациона"
    # -------------------------------------------------

    context = _search_web(query)

    if not context:
        print("Агент: не удалось найти информацию в интернете")
        return []

    # 3. Генерация рецепта через YandexGPT
    print("Агент: генерируем рецепт через YandexGPT")
    recipes = _generate_recipe_with_gpt(context, products, diet_type)

    # 4. Сохранение в кэш
    for recipe in recipes:
        insert_query = text("""
            INSERT INTO ration_recipes (ration_id, title, instructions, source_url, ingredients_json)
            VALUES (:r_id, :title, :instr, :url, :ingr)
        """)
        db.execute(insert_query, {
            "r_id": ration_id,
            "title": recipe.get("title", "Без названия"),
            "instr": recipe.get("instructions", ""),
            "url": recipe.get("source_url", ""),
            "ingr": json.dumps(recipe.get("ingredients", []), ensure_ascii=False)
        })
    db.commit()
    print(f"Агент: сохранено {len(recipes)} рецептов в кэш")

    return recipes