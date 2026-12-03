"""Catalog, recipe, order, quality and administration API endpoints."""

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.catalog_models import (
    AdditiveType, BatchRawMaterial, Department, LabTest, Order, RawMaterial,
    RawMaterialType, Recipe, RecipeComponent, RecipeVersion, Report, Role,
    Step, SystemSetting, TechCard, TechCardStep,
)
from app.db import get_session
from app.models import ProductionBatch, ProductionEvent, ProductionStep, Product, User
from app.security import current_user, hash_password

router = APIRouter(prefix="/api")
Session = Depends(get_session)
CurrentUser = Depends(current_user)


class NameIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = ""


class RawMaterialIn(NameIn):
    raw_material_type_id: UUID | None = None
    additive_type_id: UUID | None = None
    unit: str = "кг"
    stock_quantity: float = Field(default=0, ge=0)


class ComponentIn(BaseModel):
    raw_material_id: UUID
    quantity: float = Field(gt=0)


class RecipeIn(NameIn):
    components: list[ComponentIn] = []
    is_active: bool = False


class TechStepIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    duration_minutes: int = Field(default=0, ge=0)
    parameters: dict[str, Any] = {}


class TechCardIn(NameIn):
    recipe_id: UUID | None = None
    steps: list[TechStepIn] = []


class OrderIn(BaseModel):
    product_id: UUID
    name: str = Field(min_length=2, max_length=160)
    quantity: float = Field(gt=0)


class LabTestIn(BaseModel):
    product_id: UUID
    batch_id: UUID | None = None
    measurement_result: dict[str, Any] = {}
    status: str = "pending"


class ReportIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = ""
    order_id: UUID | None = None


class UserCreate(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=8, max_length=200)
    full_name: str = Field(min_length=2, max_length=160)
    role: str = Field(min_length=2, max_length=80)
    department: str = Field(default="Цех керамогранита", max_length=100)


class RoleIn(NameIn):
    permissions: list[str] = []


class BatchCreate(BaseModel):
    number: str = Field(min_length=3, max_length=40)
    product_id: UUID
    tech_card_id: UUID
    line: str = Field(min_length=2, max_length=80)
    order_id: UUID | None = None


def require_role(user: User, *allowed: str) -> None:
    if user.role.casefold() not in {role.casefold() for role in allowed}:
        raise HTTPException(status_code=403, detail="Недостаточно прав для этой операции")


def serialize(instance: Any, fields: tuple[str, ...]) -> dict[str, Any]:
    return {field: getattr(instance, field) for field in fields}


def recipe_data(recipe: Recipe) -> dict[str, Any]:
    return {
        "id": recipe.id, "name": recipe.name, "description": recipe.description,
        "is_active": recipe.is_active, "created_at": recipe.created_at,
        "components": [serialize(row, ("id", "raw_material_id", "quantity")) for row in recipe.components],
    }


@router.get("/catalog/raw-materials")
async def list_raw_materials(session: AsyncSession = Session, _: User = CurrentUser):
    items = (await session.scalars(select(RawMaterial).order_by(RawMaterial.name))).all()
    return [serialize(item, ("id", "name", "raw_material_type_id", "additive_type_id", "unit", "stock_quantity")) for item in items]


@router.post("/catalog/raw-materials", status_code=status.HTTP_201_CREATED)
async def create_raw_material(payload: RawMaterialIn, session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Технолог", "Администратор")
    item = RawMaterial(**payload.model_dump())
    session.add(item)
    await session.commit()
    await session.refresh(item)
    return serialize(item, ("id", "name", "raw_material_type_id", "additive_type_id", "unit", "stock_quantity"))


@router.get("/catalog/recipes")
async def list_recipes(session: AsyncSession = Session, _: User = CurrentUser):
    recipes = (await session.scalars(select(Recipe).options(selectinload(Recipe.components)).order_by(Recipe.name))).all()
    return [recipe_data(item) for item in recipes]


@router.post("/catalog/recipes", status_code=status.HTTP_201_CREATED)
async def create_recipe(payload: RecipeIn, session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Технолог", "Администратор")
    recipe = Recipe(name=payload.name, description=payload.description, is_active=payload.is_active)
    recipe.components = [RecipeComponent(raw_material_id=row.raw_material_id, quantity=row.quantity) for row in payload.components]
    session.add(recipe)
    await session.commit()
    await session.refresh(recipe)
    return recipe_data(recipe)


@router.put("/catalog/recipes/{recipe_id}")
async def update_recipe(recipe_id: UUID, payload: RecipeIn, session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Технолог", "Администратор")
    recipe = await session.scalar(select(Recipe).where(Recipe.id == recipe_id).options(selectinload(Recipe.components)))
    if recipe is None:
        raise HTTPException(status_code=404, detail="Рецепт не найден")
    latest = await session.scalar(select(RecipeVersion.version_number).where(RecipeVersion.recipe_id == recipe_id).order_by(RecipeVersion.version_number.desc()).limit(1))
    session.add(RecipeVersion(recipe_id=recipe.id, version_number=(latest or 0) + 1, snapshot=recipe_data(recipe)))
    recipe.name, recipe.description, recipe.is_active = payload.name, payload.description, payload.is_active
    recipe.components = [RecipeComponent(raw_material_id=row.raw_material_id, quantity=row.quantity) for row in payload.components]
    await session.commit()
    await session.refresh(recipe)
    return recipe_data(recipe)


@router.get("/catalog/recipes/{recipe_id}/versions")
async def list_recipe_versions(recipe_id: UUID, session: AsyncSession = Session, _: User = CurrentUser):
    versions = (await session.scalars(select(RecipeVersion).where(RecipeVersion.recipe_id == recipe_id).order_by(RecipeVersion.version_number.desc()))).all()
    return [serialize(item, ("id", "recipe_id", "version_number", "snapshot", "archived_at")) for item in versions]


@router.get("/catalog/tech-cards")
async def list_tech_cards(session: AsyncSession = Session, _: User = CurrentUser):
    cards = (await session.scalars(select(TechCard).options(selectinload(TechCard.steps)).order_by(TechCard.name))).all()
    return [{"id": card.id, "name": card.name, "recipe_id": card.recipe_id, "status": card.status,
             "steps": [{"id": row.id, "step_id": row.step_id, "sequence": row.sequence,
                        "instructions": row.instructions, "duration_minutes": row.duration_minutes,
                        "parameters": row.parameters} for row in card.steps]} for card in cards]


@router.post("/catalog/tech-cards", status_code=status.HTTP_201_CREATED)
async def create_tech_card(payload: TechCardIn, session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Технолог", "Администратор")
    card = TechCard(name=payload.name, recipe_id=payload.recipe_id)
    for index, item in enumerate(payload.steps, start=1):
        step = await session.scalar(select(Step).where(Step.name == item.name))
        if step is None:
            step = Step(name=item.name, description=item.description)
            session.add(step)
            await session.flush()
        card.steps.append(TechCardStep(step_id=step.id, sequence=index, instructions=item.description,
                                       duration_minutes=item.duration_minutes, parameters=item.parameters))
    session.add(card)
    await session.commit()
    await session.refresh(card)
    return {"id": card.id, "name": card.name, "status": card.status, "step_count": len(card.steps)}


@router.post("/production/batches", status_code=status.HTTP_201_CREATED)
async def create_batch(payload: BatchCreate, session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Технолог", "Администратор", "Мастер смены")
    product = await session.get(Product, payload.product_id)
    card = await session.scalar(select(TechCard).where(TechCard.id == payload.tech_card_id).options(selectinload(TechCard.steps).selectinload(TechCardStep.step)))
    if product is None or card is None:
        raise HTTPException(status_code=404, detail="Продукт или техкарта не найдены")
    batch = ProductionBatch(number=payload.number, product_id=product.id, line=payload.line, status="queued")
    for row in card.steps:
        batch.steps.append(ProductionStep(sequence=row.sequence, title=row.step.name, step_type="Технологическая операция",
                                         status="pending", instructions=row.instructions, mandatory=True,
                                         planned=row.parameters, actual={}))
    session.add(batch)
    await session.flush()
    session.add(ProductionEvent(batch_id=batch.id, event_type="batch_created", severity="info",
                                message=f"Создана партия по техкарте «{card.name}»", actor=user.full_name))
    await session.commit()
    return {"id": batch.id, "number": batch.number, "status": batch.status, "step_count": len(batch.steps)}


@router.get("/catalog/orders")
async def list_orders(session: AsyncSession = Session, _: User = CurrentUser):
    rows = (await session.scalars(select(Order).order_by(Order.created_at.desc()))).all()
    return [serialize(row, ("id", "product_id", "name", "quantity", "status", "created_at")) for row in rows]


@router.post("/catalog/orders", status_code=status.HTTP_201_CREATED)
async def create_order(payload: OrderIn, session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Технолог", "Администратор", "Мастер смены")
    if await session.get(Product, payload.product_id) is None:
        raise HTTPException(status_code=404, detail="Продукт не найден")
    order = Order(**payload.model_dump())
    session.add(order)
    await session.commit()
    await session.refresh(order)
    return serialize(order, ("id", "product_id", "name", "quantity", "status", "created_at"))


@router.get("/quality/lab-tests")
async def list_lab_tests(session: AsyncSession = Session, _: User = CurrentUser):
    rows = (await session.scalars(select(LabTest).order_by(LabTest.created_at.desc()))).all()
    return [serialize(row, ("id", "product_id", "batch_id", "measurement_result", "status", "created_at")) for row in rows]


@router.post("/quality/lab-tests", status_code=status.HTTP_201_CREATED)
async def create_lab_test(payload: LabTestIn, session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Лаборант", "Администратор")
    if await session.get(Product, payload.product_id) is None:
        raise HTTPException(status_code=404, detail="Продукт не найден")
    test = LabTest(**payload.model_dump())
    session.add(test)
    await session.commit()
    await session.refresh(test)
    return serialize(test, ("id", "product_id", "batch_id", "measurement_result", "status", "created_at"))


@router.get("/reports")
async def list_reports(session: AsyncSession = Session, _: User = CurrentUser):
    rows = (await session.scalars(select(Report).order_by(Report.created_at.desc()))).all()
    return [serialize(row, ("id", "user_id", "order_id", "name", "description", "created_at")) for row in rows]


@router.post("/reports", status_code=status.HTTP_201_CREATED)
async def create_report(payload: ReportIn, session: AsyncSession = Session, user: User = CurrentUser):
    report = Report(user_id=user.id, **payload.model_dump())
    session.add(report)
    await session.commit()
    await session.refresh(report)
    return serialize(report, ("id", "user_id", "order_id", "name", "description", "created_at"))


@router.get("/admin/users")
async def list_users(session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Администратор")
    rows = (await session.scalars(select(User).order_by(User.username))).all()
    return [{"id": row.id, "username": row.username, "full_name": row.full_name,
             "role": row.role, "department": row.department} for row in rows]


@router.post("/admin/users", status_code=status.HTTP_201_CREATED)
async def create_user(payload: UserCreate, session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Администратор")
    if await session.scalar(select(User.id).where(User.username == payload.username)):
        raise HTTPException(status_code=409, detail="Логин уже занят")
    row = User(username=payload.username, password_hash=hash_password(payload.password),
               full_name=payload.full_name, role=payload.role, department=payload.department)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return {"id": row.id, "username": row.username, "full_name": row.full_name, "role": row.role, "department": row.department}


@router.get("/admin/roles")
async def list_roles(session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Администратор")
    rows = (await session.scalars(select(Role).order_by(Role.name))).all()
    return [serialize(row, ("id", "name", "description", "permissions")) for row in rows]


@router.post("/admin/roles", status_code=status.HTTP_201_CREATED)
async def create_role(payload: RoleIn, session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Администратор")
    row = Role(name=payload.name, description=payload.description, permissions=payload.permissions)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return serialize(row, ("id", "name", "description", "permissions"))


@router.get("/admin/settings")
async def list_settings(session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Администратор")
    rows = (await session.scalars(select(SystemSetting).order_by(SystemSetting.key))).all()
    return [serialize(row, ("key", "value", "updated_at")) for row in rows]


@router.put("/admin/settings/{key}")
async def update_setting(key: str, value: dict[str, Any], session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Администратор")
    row = await session.get(SystemSetting, key)
    if row is None:
        row = SystemSetting(key=key, value=value)
        session.add(row)
    else:
        row.value = value
        row.updated_at = datetime.now(timezone.utc)
    await session.commit()
    return serialize(row, ("key", "value", "updated_at"))
