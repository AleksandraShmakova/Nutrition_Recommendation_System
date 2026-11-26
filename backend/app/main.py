from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text
from .database import get_db
from .schemas import ProfileCreate, RationResponse
from .ml_service import predict_kbju, classify_diet
from .recipe_agent import find_recipes  # <-- ИМПОРТ АГЕНТА

app = FastAPI(title="Nutrition Recommendation System API")

@app.get("/")
def read_root():
    return {"message": "Добро пожаловать в API системы рекомендаций питания!"}

@app.post("/api/generate_ration", response_model=RationResponse)
def generate_ration(profile: ProfileCreate, db: Session = Depends(get_db)):
    try:
        # 1. Прогноз КБЖУ через ML
        kbju = predict_kbju(profile.model_dump())

        # 2. Классификация типа рациона
        diet_type = classify_diet(profile.model_dump())

        # 3. Сохранение рациона в БД
        insert_ration = text("""
            INSERT INTO rations (profile_id, target_calories, target_proteins, target_fats, target_carbs, diet_type)
            VALUES (1, :cal, :prot, :fat, :carb, :diet)
            RETURNING ration_id;
        """)
        result = db.execute(insert_ration, {
            "cal": kbju["target_calories"],
            "prot": kbju["target_proteins"],
            "fat": kbju["target_fats"],
            "carb": kbju["target_carbs"],
            "diet": diet_type
        })
        ration_id = result.fetchone()[0]
        db.commit()

        # 4. Подбор продуктов
        products_query = text("""
            SELECT p.product_id, p.name, p.proteins, p.calories
            FROM products p
            WHERE p.proteins >= 10.0 AND p.usefulness_score >= 5.0
              AND p.product_id NOT IN (
                  SELECT pa.product_id FROM product_allergens pa
                  JOIN profile_allergies ua ON pa.allergy_id = ua.allergy_id
                  WHERE ua.profile_id = 1
              )
            ORDER BY p.usefulness_score DESC LIMIT 5;
        """)
        products_result = db.execute(products_query).fetchall()
        products = [{"id": row[0], "name": row[1], "proteins": float(row[2])} for row in products_result]

        # 5. ВЫЗОВ АГЕНТА (новое)
        recipes = find_recipes(db, ration_id, products, diet_type)

        return {
            "ration_id": ration_id,
            "target_calories": kbju["target_calories"],
            "target_proteins": kbju["target_proteins"],
            "target_fats": kbju["target_fats"],
            "target_carbs": kbju["target_carbs"],
            "diet_type": diet_type,
            "products": products,
            "recipes": recipes  # <-- ДОБАВИЛИ РЕЦЕПТЫ
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))