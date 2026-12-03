"""Recipe, technological-card and production-batch API endpoints."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.catalog_models import RawMaterial, Recipe, RecipeComponent, RecipeVersion, Step, TechCard, TechCardStep
from app.db import get_session
from app.models import ProductionBatch, ProductionEvent, ProductionStep, Product, User
from app.security import current_user

router = APIRouter(prefix="/api")
Session = Depends(get_session)
CurrentUser = Depends(current_user)


class ComponentIn(BaseModel):
    raw_material_id: UUID
    quantity: float = Field(gt=0)


class RecipeIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = ""
    is_active: bool = False
    components: list[ComponentIn] = Field(default_factory=list)


class CardStepIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    duration_minutes: int = Field(default=0, ge=0)
    parameters: dict[str, Any] = Field(default_factory=dict)


class TechCardIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    recipe_id: UUID | None = None
    steps: list[CardStepIn] = Field(min_length=1)


class BatchIn(BaseModel):
    number: str = Field(min_length=3, max_length=40)
    product_id: UUID
    tech_card_id: UUID
    line: str = Field(min_length=2, max_length=80)


def require_role(user: User, *roles: str) -> None:
    if user.role.casefold() not in {role.casefold() for role in roles}:
        raise HTTPException(status_code=403, detail="Недостаточно прав для этой операции")


def recipe_out(recipe: Recipe) -> dict[str, Any]:
    return {
        "id": recipe.id,
        "name": recipe.name,
        "description": recipe.description,
        "is_active": recipe.is_active,
        "created_at": recipe.created_at,
        "components": [
            {"id": component.id, "raw_material_id": component.raw_material_id,
             "raw_material_name": component.raw_material.name if component.raw_material else "",
             "quantity": component.quantity}
            for component in recipe.components
        ],
    }


def card_out(card: TechCard) -> dict[str, Any]:
    return {
        "id": card.id,
        "name": card.name,
        "recipe_id": card.recipe_id,
        "recipe_name": card.recipe.name if card.recipe else None,
        "status": card.status,
        "steps": [
            {"id": item.id, "step_id": item.step_id, "name": item.step.name,
             "sequence": item.sequence, "description": item.instructions,
             "duration_minutes": item.duration_minutes, "parameters": item.parameters}
            for item in card.steps
        ],
    }


@router.get("/catalog/products")
async def list_products(session: AsyncSession = Session, _: User = CurrentUser):
    products = (await session.scalars(select(Product).order_by(Product.name))).all()
    return [{"id": item.id, "code": item.code, "name": item.name,
             "format": item.format, "surface": item.surface} for item in products]


@router.get("/catalog/raw-materials")
async def list_raw_materials(session: AsyncSession = Session, _: User = CurrentUser):
    items = (await session.scalars(select(RawMaterial).order_by(RawMaterial.name))).all()
    return [{"id": item.id, "name": item.name, "unit": item.unit,
             "stock_quantity": item.stock_quantity} for item in items]


@router.get("/catalog/recipes")
async def list_recipes(session: AsyncSession = Session, _: User = CurrentUser):
    rows = (await session.scalars(
        select(Recipe).options(selectinload(Recipe.components).selectinload(RecipeComponent.raw_material))
        .order_by(Recipe.name)
    )).all()
    return [recipe_out(item) for item in rows]


@router.post("/catalog/recipes", status_code=status.HTTP_201_CREATED)
async def create_recipe(payload: RecipeIn, session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Технолог", "Администратор")
    for component in payload.components:
        if await session.get(RawMaterial, component.raw_material_id) is None:
            raise HTTPException(status_code=404, detail="Компонент сырья не найден")
    recipe = Recipe(name=payload.name, description=payload.description, is_active=payload.is_active)
    recipe.components = [RecipeComponent(raw_material_id=row.raw_material_id, quantity=row.quantity)
                         for row in payload.components]
    session.add(recipe)
    await session.commit()
    recipe = await session.scalar(select(Recipe).where(Recipe.id == recipe.id).options(
        selectinload(Recipe.components).selectinload(RecipeComponent.raw_material)))
    return recipe_out(recipe)


@router.put("/catalog/recipes/{recipe_id}")
async def update_recipe(recipe_id: UUID, payload: RecipeIn, session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Технолог", "Администратор")
    recipe = await session.scalar(select(Recipe).where(Recipe.id == recipe_id).options(
        selectinload(Recipe.components).selectinload(RecipeComponent.raw_material)))
    if recipe is None:
        raise HTTPException(status_code=404, detail="Рецептура не найдена")
    for component in payload.components:
        if await session.get(RawMaterial, component.raw_material_id) is None:
            raise HTTPException(status_code=404, detail="Компонент сырья не найден")
    latest = await session.scalar(select(RecipeVersion.version_number).where(
        RecipeVersion.recipe_id == recipe_id).order_by(RecipeVersion.version_number.desc()).limit(1))
    session.add(RecipeVersion(recipe_id=recipe.id, version_number=(latest or 0) + 1,
                               snapshot=recipe_out(recipe)))
    recipe.name = payload.name
    recipe.description = payload.description
    recipe.is_active = payload.is_active
    recipe.components = [RecipeComponent(raw_material_id=row.raw_material_id, quantity=row.quantity)
                         for row in payload.components]
    await session.commit()
    recipe = await session.scalar(select(Recipe).where(Recipe.id == recipe_id).options(
        selectinload(Recipe.components).selectinload(RecipeComponent.raw_material)))
    return recipe_out(recipe)


@router.get("/catalog/recipes/{recipe_id}/versions")
async def recipe_versions(recipe_id: UUID, session: AsyncSession = Session, _: User = CurrentUser):
    rows = (await session.scalars(select(RecipeVersion).where(
        RecipeVersion.recipe_id == recipe_id).order_by(RecipeVersion.version_number.desc()))).all()
    return [{"id": row.id, "version_number": row.version_number,
             "snapshot": row.snapshot, "archived_at": row.archived_at} for row in rows]


@router.get("/catalog/tech-cards")
async def list_tech_cards(session: AsyncSession = Session, _: User = CurrentUser):
    rows = (await session.scalars(select(TechCard).options(
        selectinload(TechCard.recipe), selectinload(TechCard.steps).selectinload(TechCardStep.step)
    ).order_by(TechCard.name))).all()
    return [card_out(item) for item in rows]


@router.post("/catalog/tech-cards", status_code=status.HTTP_201_CREATED)
async def create_tech_card(payload: TechCardIn, session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Технолог", "Администратор")
    if payload.recipe_id and await session.get(Recipe, payload.recipe_id) is None:
        raise HTTPException(status_code=404, detail="Рецептура не найдена")
    card = TechCard(name=payload.name, recipe_id=payload.recipe_id)
    for index, definition in enumerate(payload.steps, start=1):
        step = await session.scalar(select(Step).where(Step.name == definition.name))
        if step is None:
            step = Step(name=definition.name, description=definition.description)
            session.add(step)
            await session.flush()
        card.steps.append(TechCardStep(step_id=step.id, sequence=index,
            instructions=definition.description, duration_minutes=definition.duration_minutes,
            parameters=definition.parameters))
    session.add(card)
    await session.commit()
    card = await session.scalar(select(TechCard).where(TechCard.id == card.id).options(
        selectinload(TechCard.recipe), selectinload(TechCard.steps).selectinload(TechCardStep.step)))
    return card_out(card)


@router.post("/production/batches", status_code=status.HTTP_201_CREATED)
async def create_batch(payload: BatchIn, session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Технолог", "Администратор", "Мастер смены")
    product = await session.get(Product, payload.product_id)
    card = await session.scalar(select(TechCard).where(TechCard.id == payload.tech_card_id).options(
        selectinload(TechCard.steps).selectinload(TechCardStep.step)))
    if product is None:
        raise HTTPException(status_code=404, detail="Продукт не найден")
    if card is None:
        raise HTTPException(status_code=404, detail="Технологическая карта не найдена")
    if card.status != "approved":
        raise HTTPException(status_code=409, detail="Сначала утвердите технологическую карту")
    if await session.scalar(select(ProductionBatch.id).where(ProductionBatch.number == payload.number)):
        raise HTTPException(status_code=409, detail="Номер партии уже используется")

    batch = ProductionBatch(number=payload.number, product_id=product.id, line=payload.line, status="queued")
    for item in card.steps:
        batch.steps.append(ProductionStep(sequence=item.sequence, title=item.step.name,
            step_type="Технологическая операция", status="pending", instructions=item.instructions,
            mandatory=True, planned=item.parameters, actual={}))
    session.add(batch)
    await session.flush()
    session.add(ProductionEvent(batch_id=batch.id, event_type="batch_created", severity="info",
        message=f"Создана партия по техкарте «{card.name}»", actor=user.full_name))
    await session.commit()
    return {"id": batch.id, "number": batch.number, "status": batch.status,
            "product_name": product.name, "step_count": len(batch.steps)}
