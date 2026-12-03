"""Seed a small recipe and route catalog for first-time local installations."""

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog_models import RawMaterial, RawMaterialType, Recipe, RecipeComponent, Step, TechCard, TechCardStep
from app.db import SessionLocal


async def seed_catalog() -> None:
    async with SessionLocal() as session:
        if await session.scalar(select(func.count(Recipe.id))):
            return
        raw_type = RawMaterialType(name="Керамическое сырьё")
        session.add(raw_type)
        await session.flush()
        clay = RawMaterial(name="Глина белая", raw_material_type_id=raw_type.id, unit="кг", stock_quantity=1000)
        feldspar = RawMaterial(name="Полевой шпат", raw_material_type_id=raw_type.id, unit="кг", stock_quantity=500)
        session.add_all([clay, feldspar])
        await session.flush()
        recipe = Recipe(name="Базовая керамическая масса", description="Демо-рецептура для тестирования.", is_active=True)
        recipe.components = [RecipeComponent(raw_material_id=clay.id, quantity=70),
                             RecipeComponent(raw_material_id=feldspar.id, quantity=30)]
        session.add(recipe)
        await session.flush()
        definitions = [
            ("Подготовка массы", "Проверьте влажность и время смешивания.",
             {"moisture": {"label": "Влажность массы", "target": 6.2, "min": 5.8, "max": 6.6, "unit": "%", "required": True},
              "mixing_time": {"label": "Время смешивания", "target": 18, "min": 16, "max": 20, "unit": "мин", "required": True}}),
            ("Формование", "Проверьте давление пресса и толщину заготовки.",
             {"pressure": {"label": "Давление пресса", "target": 400, "min": 390, "max": 410, "unit": "бар", "required": True}}),
            ("Обжиг", "Проверьте температурный режим печи.",
             {"temperature": {"label": "Температура", "target": 1180, "min": 1170, "max": 1190, "unit": "°C", "required": True}}),
        ]
        card = TechCard(name="Базовая техкарта плитки", recipe_id=recipe.id, status="approved")
        for number, (name, description, parameters) in enumerate(definitions, start=1):
            step = Step(name=name, description=description)
            session.add(step)
            await session.flush()
            card.steps.append(TechCardStep(step_id=step.id, sequence=number,
                instructions=description, duration_minutes=15, parameters=parameters))
        session.add(card)
        await session.commit()
