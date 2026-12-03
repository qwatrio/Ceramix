"""Process and role-aware API additions based on ERD and use-case diagrams."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.catalog_models import (
    BatchRawMaterial, LabTest, Order, RawMaterial, Recipe, RecipeComponent,
    RecipeVersion, Report, Role, Step, SystemSetting, TechCard, TechCardStep,
)
from app.db import get_session
from app.models import ProductionBatch, ProductionEvent, ProductionStep, Product, User
from app.security import current_user, hash_password

router = APIRouter(prefix="/api")
Session = Depends(get_session)
CurrentUser = Depends(current_user)


class LabTestIn(BaseModel):
    product_id: UUID
    batch_id: UUID | None = None
    measurement_result: dict[str, Any] = {}


class LabTestResultIn(BaseModel):
    measurement_result: dict[str, Any]
    status: str = Field(pattern="^(pending|approved|rejected)$")


class TechCardStatusIn(BaseModel):
    status: str = Field(pattern="^(draft|approved|archived)$")


class BatchRawMaterialIn(BaseModel):
    raw_material_id: UUID
    quantity: float = Field(gt=0)


class ReportIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = ""
    order_id: UUID | None = None


class UserCreate(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=8, max_length=200)
    full_name: str = Field(min_length=2, max_length=160)
    role: str
    department: str = "Цех керамогранита"


def require_role(user: User, *roles: str) -> None:
    if user.role.casefold() not in {item.casefold() for item in roles}:
        raise HTTPException(status_code=403, detail="Недостаточно прав для этой операции")


def row_dict(row: Any, fields: tuple[str, ...]) -> dict[str, Any]:
    return {field: getattr(row, field) for field in fields}


@router.post("/quality/lab-tests", status_code=status.HTTP_201_CREATED)
async def create_lab_test(payload: LabTestIn, session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Лаборант", "Администратор")
    if await session.get(Product, payload.product_id) is None:
        raise HTTPException(status_code=404, detail="Продукт не найден")
    if payload.batch_id is not None and await session.get(ProductionBatch, payload.batch_id) is None:
        raise HTTPException(status_code=404, detail="Партия не найдена")
    test = LabTest(product_id=payload.product_id, batch_id=payload.batch_id,
                   user_id=user.id, measurement_result=payload.measurement_result, status="pending")
    session.add(test)
    await session.commit()
    await session.refresh(test)
    return row_dict(test, ("id", "product_id", "batch_id", "user_id", "measurement_result", "status", "created_at"))


@router.get("/quality/lab-tests")
async def list_lab_tests(session: AsyncSession = Session, _: User = CurrentUser):
    rows = (await session.scalars(select(LabTest).order_by(LabTest.created_at.desc()))).all()
    return [row_dict(row, ("id", "product_id", "batch_id", "user_id", "measurement_result", "status", "created_at")) for row in rows]


@router.put("/quality/lab-tests/{test_id}/result")
async def enter_lab_result(test_id: UUID, payload: LabTestResultIn, session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Лаборант", "Администратор")
    test = await session.get(LabTest, test_id)
    if test is None:
        raise HTTPException(status_code=404, detail="Лабораторное испытание не найдено")
    test.measurement_result = payload.measurement_result
    test.status = payload.status
    test.user_id = user.id
    if test.batch_id:
        batch = await session.get(ProductionBatch, test.batch_id)
        if batch:
            batch.status = "completed" if payload.status == "approved" else "attention"
    await session.commit()
    await session.refresh(test)
    return row_dict(test, ("id", "product_id", "batch_id", "user_id", "measurement_result", "status", "created_at"))


@router.post("/production/batches/{batch_id}/raw-materials", status_code=status.HTTP_201_CREATED)
async def add_batch_raw_material(batch_id: UUID, payload: BatchRawMaterialIn, session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Оператор линии", "Оператор", "Мастер смены", "Администратор")
    if await session.get(ProductionBatch, batch_id) is None:
        raise HTTPException(status_code=404, detail="Партия не найдена")
    if await session.get(RawMaterial, payload.raw_material_id) is None:
        raise HTTPException(status_code=404, detail="Сырьё не найдено")
    item = BatchRawMaterial(batch_id=batch_id, raw_material_id=payload.raw_material_id, quantity=payload.quantity)
    session.add(item)
    await session.commit()
    await session.refresh(item)
    return row_dict(item, ("id", "batch_id", "raw_material_id", "quantity"))


@router.put("/catalog/tech-cards/{card_id}/status")
async def change_tech_card_status(card_id: UUID, payload: TechCardStatusIn, session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Технолог", "Администратор")
    card = await session.get(TechCard, card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Техкарта не найдена")
    card.status = payload.status
    await session.commit()
    await session.refresh(card)
    return row_dict(card, ("id", "name", "recipe_id", "status", "created_at"))


@router.post("/reports", status_code=status.HTTP_201_CREATED)
async def create_report(payload: ReportIn, session: AsyncSession = Session, user: User = CurrentUser):
    report = Report(user_id=user.id, name=payload.name, description=payload.description, order_id=payload.order_id)
    session.add(report)
    await session.commit()
    await session.refresh(report)
    return row_dict(report, ("id", "user_id", "order_id", "name", "description", "created_at"))


@router.get("/admin/users")
async def list_users(session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Администратор")
    rows = (await session.scalars(select(User).order_by(User.username))).all()
    return [{"id": row.id, "username": row.username, "full_name": row.full_name, "role": row.role,
             "department": row.department, "email": row.email, "phone": row.phone} for row in rows]


@router.post("/admin/users", status_code=status.HTTP_201_CREATED)
async def create_user(payload: UserCreate, session: AsyncSession = Session, user: User = CurrentUser):
    require_role(user, "Администратор")
    if await session.scalar(select(User.id).where(User.username == payload.username)):
        raise HTTPException(status_code=409, detail="Логин уже занят")
    row = User(username=payload.username, password_hash=hash_password(payload.password), full_name=payload.full_name,
               role=payload.role, department=payload.department)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return {"id": row.id, "username": row.username, "full_name": row.full_name, "role": row.role, "department": row.department}
