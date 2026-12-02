import os
from contextlib import asynccontextmanager
from datetime import datetime, time, timedelta, timezone
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import Base, SessionLocal, engine, get_session
from app.frontend import register_frontend
from app.models import (
    Equipment,
    Product,
    ProductionBatch,
    ProductionEvent,
    ProductionIssue,
    ProductionStep,
    User,
)
from app.schemas import (
    BatchDetail,
    BatchListItem,
    CompleteStepIn,
    DashboardOut,
    EquipmentOut,
    EventOut,
    IssueIn,
    LoginIn,
    LoginOut,
    StepOut,
    UserOut,
)
from app.security import create_access_token, current_user, hash_password, verify_password


async def seed_database() -> None:
    async with SessionLocal() as session:
        if await session.scalar(select(func.count(Product.id))):
            return

        operator = User(
            username="operator",
            password_hash=hash_password(os.getenv("DEMO_OPERATOR_PASSWORD", "operator123")),
            full_name="Алексей Смирнов",
            role="Оператор линии",
            department="Цех керамогранита · смена Б",
        )
        products = [
            Product(
                code="GR-6060",
                name="Гранит Ривьера",
                format="600 × 600 мм",
                surface="Матовая",
            ),
            Product(
                code="UR-1206",
                name="Урбан Стоун",
                format="1200 × 600 мм",
                surface="Натуральный камень",
            ),
            Product(
                code="CL-3030",
                name="Классик Терра",
                format="300 × 300 мм",
                surface="Полированная",
            ),
        ]
        equipment = [
            Equipment(
                name="Печь обжига № 2",
                line="Линия 02",
                state="running",
                telemetry={
                    "temperature": {"value": 1184, "unit": "°C", "target": 1180},
                    "speed": {"value": 2.4, "unit": "м/мин", "target": 2.4},
                    "pressure": {"value": 0.82, "unit": "бар", "target": 0.80},
                    "zones": [1120, 1158, 1184, 1172, 1086],
                },
            ),
            Equipment(
                name="Пресс PH-4400",
                line="Линия 02",
                state="running",
                telemetry={
                    "pressure": {"value": 402, "unit": "бар", "target": 400},
                    "cycles": {"value": 18, "unit": "шт/мин", "target": 18},
                },
            ),
            Equipment(
                name="Сушилка № 1",
                line="Линия 01",
                state="running",
                telemetry={
                    "temperature": {"value": 186, "unit": "°C", "target": 185},
                    "humidity": {"value": 4.1, "unit": "%", "target": 4},
                },
            ),
        ]
        session.add_all([operator, *products, *equipment])
        await session.flush()

        now = datetime.now(timezone.utc)
        definitions = [
            {
                "number": "PL-2026-0842",
                "product": products[0],
                "line": "Линия 02",
                "status": "in_progress",
                "minutes_ago": 94,
                "done": 2,
            },
            {
                "number": "PL-2026-0843",
                "product": products[1],
                "line": "Линия 01",
                "status": "attention",
                "minutes_ago": 51,
                "done": 1,
            },
            {
                "number": "PL-2026-0844",
                "product": products[2],
                "line": "Линия 03",
                "status": "in_progress",
                "minutes_ago": 26,
                "done": 1,
            },
            {
                "number": "PL-2026-0841",
                "product": products[0],
                "line": "Линия 02",
                "status": "awaiting_lab",
                "minutes_ago": 182,
                "done": 5,
            },
        ]
        step_specs = [
            (
                "Подготовка массы",
                "Смешивание",
                "Проверьте готовность массы и равномерность смешивания.",
                {
                    "moisture": {
                        "label": "Влажность массы",
                        "target": 6.2,
                        "min": 5.8,
                        "max": 6.6,
                        "critical_min": 5,
                        "critical_max": 7.5,
                        "unit": "%",
                        "required": True,
                    },
                    "mixing_time": {
                        "label": "Время смешивания",
                        "target": 18,
                        "min": 16,
                        "max": 20,
                        "unit": "мин",
                        "required": True,
                    },
                },
            ),
            (
                "Формование",
                "Прессование",
                "Убедитесь, что пресс работает в штатном режиме. Проверьте давление и толщину заготовки.",
                {
                    "pressure": {
                        "label": "Давление пресса",
                        "target": 400,
                        "min": 390,
                        "max": 410,
                        "unit": "бар",
                        "required": True,
                    },
                    "thickness": {
                        "label": "Толщина заготовки",
                        "target": 10.2,
                        "min": 9.8,
                        "max": 10.6,
                        "unit": "мм",
                        "required": True,
                    },
                },
            ),
            (
                "Сушка",
                "Термообработка",
                "Зафиксируйте температуру на выходе из сушилки и остаточную влажность.",
                {
                    "temperature": {
                        "label": "Температура",
                        "target": 185,
                        "min": 178,
                        "max": 192,
                        "unit": "°C",
                        "required": True,
                    },
                    "humidity": {
                        "label": "Остаточная влажность",
                        "target": 4.0,
                        "min": 3.5,
                        "max": 4.5,
                        "unit": "%",
                        "required": True,
                    },
                },
            ),
            (
                "Нанесение глазури",
                "Глазурование",
                "Проверьте равномерность нанесения и плотность слоя глазури.",
                {
                    "density": {
                        "label": "Плотность глазури",
                        "target": 1.72,
                        "min": 1.68,
                        "max": 1.76,
                        "unit": "г/см³",
                        "required": True,
                    },
                    "viscosity": {
                        "label": "Вязкость",
                        "target": 34,
                        "min": 30,
                        "max": 38,
                        "unit": "с",
                        "required": True,
                    },
                },
            ),
            (
                "Обжиг",
                "Обжиг",
                "Контролируйте температурный профиль печи. При выходе за критические пределы остановите шаг и сообщите мастеру.",
                {
                    "temperature": {
                        "label": "Температура в зоне обжига",
                        "target": 1180,
                        "min": 1170,
                        "max": 1190,
                        "critical_min": 1140,
                        "critical_max": 1220,
                        "unit": "°C",
                        "required": True,
                    },
                    "duration": {
                        "label": "Время выдержки",
                        "target": 42,
                        "min": 38,
                        "max": 46,
                        "unit": "мин",
                        "required": True,
                    },
                },
            ),
        ]

        for definition in definitions:
            batch = ProductionBatch(
                number=definition["number"],
                product_id=definition["product"].id,
                line=definition["line"],
                status=definition["status"],
                started_at=now - timedelta(minutes=definition["minutes_ago"]),
            )
            for index, (title, step_type, instructions, planned) in enumerate(step_specs):
                state = "completed" if index < definition["done"] else "pending"
                actual = {}
                if state == "completed":
                    actual = {
                        key: spec["target"]
                        for key, spec in planned.items()
                        if spec.get("required", True)
                    }
                batch.steps.append(
                    ProductionStep(
                        sequence=index + 1,
                        title=title,
                        step_type=step_type,
                        status=state,
                        instructions=instructions,
                        mandatory=True,
                        planned=planned,
                        actual=actual,
                        started_at=now if state == "completed" else None,
                        completed_at=now if state == "completed" else None,
                    )
                )
            session.add(batch)
            await session.flush()
            if definition["status"] == "attention":
                issue_step = batch.steps[1]
                session.add(
                    ProductionIssue(
                        batch_id=batch.id,
                        step_id=issue_step.id,
                        category="Оборудование",
                        severity="warning",
                        description="Давление пресса кратковременно превысило плановое значение.",
                        actor=operator.full_name,
                    )
                )
                session.add(
                    ProductionEvent(
                        batch_id=batch.id,
                        step_id=issue_step.id,
                        event_type="deviation",
                        severity="warning",
                        message="Зафиксировано отклонение давления пресса",
                        actor=operator.full_name,
                    )
                )
            else:
                session.add(
                    ProductionEvent(
                        batch_id=batch.id,
                        event_type="batch_started",
                        severity="info",
                        message=f"Партия запущена на производство · {batch.line}",
                        actor=operator.full_name,
                    )
                )
        await session.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    await seed_database()
    yield
    await engine.dispose()


app = FastAPI(
    title="Ceramix · управление производством",
    description="Асинхронный API цехового рабочего места оператора.",
    version="1.0.0",
    lifespan=lifespan,
)
SessionDep = Annotated[AsyncSession, Depends(get_session)]
UserDep = Annotated[User, Depends(current_user)]


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/auth/login", response_model=LoginOut)
async def login(payload: LoginIn, session: SessionDep) -> LoginOut:
    user = await session.scalar(select(User).where(User.username == payload.username))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный логин или пароль",
        )
    return LoginOut(access_token=create_access_token(user), user=UserOut.model_validate(user))


@app.get("/api/auth/me", response_model=UserOut)
async def get_current_user(user: UserDep) -> UserOut:
    return UserOut.model_validate(user)


def _batch_summary(batch: ProductionBatch) -> BatchListItem:
    unfinished = next((step for step in batch.steps if step.status != "completed"), None)
    return BatchListItem(
        id=batch.id,
        number=batch.number,
        product_code=batch.product.code,
        product_name=batch.product.name,
        format=batch.product.format,
        surface=batch.product.surface,
        line=batch.line,
        status=batch.status,
        current_step=unfinished.title if unfinished else None,
        completed_steps=sum(step.status == "completed" for step in batch.steps),
        total_steps=len(batch.steps),
        warnings=sum(
            event.severity in {"warning", "critical"} for event in batch.events
        ),
        started_at=batch.started_at,
    )


@app.get("/api/dashboard", response_model=DashboardOut)
async def dashboard(session: SessionDep, _: UserDep) -> DashboardOut:
    today = datetime.now(timezone.utc).date()
    start_of_day = datetime.combine(today, time.min, tzinfo=timezone.utc)
    active_batches = int(
        await session.scalar(
            select(func.count(ProductionBatch.id)).where(
                ProductionBatch.status.in_(("in_progress", "attention"))
            )
        )
        or 0
    )
    attention_batches = int(
        await session.scalar(
            select(func.count(ProductionBatch.id)).where(
                ProductionBatch.status == "attention"
            )
        )
        or 0
    )
    awaiting_lab = int(
        await session.scalar(
            select(func.count(ProductionBatch.id)).where(
                ProductionBatch.status == "awaiting_lab"
            )
        )
        or 0
    )
    completed_today = int(
        await session.scalar(
            select(func.count(ProductionBatch.id)).where(
                ProductionBatch.status == "completed",
                ProductionBatch.created_at >= start_of_day,
            )
        )
        or 0
    )
    latest = await session.execute(
        select(ProductionEvent, ProductionBatch.number)
        .join(ProductionBatch, ProductionBatch.id == ProductionEvent.batch_id)
        .order_by(ProductionEvent.created_at.desc())
        .limit(8)
    )
    events = [
        EventOut(
            id=event.id,
            batch_id=event.batch_id,
            step_id=event.step_id,
            batch_number=number,
            event_type=event.event_type,
            severity=event.severity,
            message=event.message,
            actor=event.actor,
            created_at=event.created_at,
        )
        for event, number in latest
    ]
    return DashboardOut(
        active_batches=active_batches,
        attention_batches=attention_batches,
        awaiting_lab=awaiting_lab,
        completed_today=completed_today,
        latest_events=events,
    )


@app.get("/api/batches", response_model=list[BatchListItem])
async def list_batches(
    session: SessionDep,
    _: UserDep,
    status_filter: str | None = Query(default=None, alias="status"),
) -> list[BatchListItem]:
    query = (
        select(ProductionBatch)
        .options(
            selectinload(ProductionBatch.product),
            selectinload(ProductionBatch.steps),
            selectinload(ProductionBatch.events),
        )
        .order_by(ProductionBatch.created_at.desc())
    )
    if status_filter == "active":
        query = query.where(
            ProductionBatch.status.in_(("in_progress", "attention", "queued"))
        )
    elif status_filter:
        query = query.where(ProductionBatch.status == status_filter)
    batches = (await session.scalars(query)).all()
    return [_batch_summary(batch) for batch in batches]


@app.get("/api/batches/{batch_id}", response_model=BatchDetail)
async def get_batch(batch_id: UUID, session: SessionDep, _: UserDep) -> BatchDetail:
    batch = await session.scalar(
        select(ProductionBatch)
        .where(ProductionBatch.id == batch_id)
        .options(
            selectinload(ProductionBatch.product),
            selectinload(ProductionBatch.steps),
        )
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Партия не найдена")
    return BatchDetail(
        id=batch.id,
        number=batch.number,
        product_code=batch.product.code,
        product_name=batch.product.name,
        format=batch.product.format,
        surface=batch.product.surface,
        line=batch.line,
        status=batch.status,
        started_at=batch.started_at,
        steps=[StepOut.model_validate(step) for step in batch.steps],
    )


@app.post("/api/batches/{batch_id}/steps/{step_id}/start", response_model=StepOut)
async def start_step(
    batch_id: UUID,
    step_id: UUID,
    session: SessionDep,
    user: UserDep,
) -> StepOut:
    batch = await session.scalar(
        select(ProductionBatch)
        .where(ProductionBatch.id == batch_id)
        .with_for_update()
        .options(selectinload(ProductionBatch.steps))
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Партия не найдена")
    step = next((item for item in batch.steps if item.id == step_id), None)
    if step is None:
        raise HTTPException(status_code=404, detail="Шаг не найден")
    if batch.status in {"awaiting_lab", "completed"}:
        raise HTTPException(status_code=409, detail="Партия уже передана на следующий этап")
    if step.status != "pending":
        raise HTTPException(status_code=409, detail="Шаг уже начат или завершён")
    previous_required = [
        item
        for item in batch.steps
        if item.sequence < step.sequence and item.mandatory
    ]
    if any(item.status != "completed" for item in previous_required):
        raise HTTPException(
            status_code=409,
            detail="Сначала завершите предыдущие обязательные шаги",
        )
    now = datetime.now(timezone.utc)
    step.status = "in_progress"
    step.started_at = now
    if batch.started_at is None:
        batch.started_at = now
    if batch.status == "queued":
        batch.status = "in_progress"
    session.add(
        ProductionEvent(
            batch_id=batch.id,
            step_id=step.id,
            event_type="step_started",
            severity="info",
            message=f"Начат шаг «{step.title}»",
            actor=user.full_name,
        )
    )
    await session.commit()
    await session.refresh(step)
    return StepOut.model_validate(step)


@app.post("/api/batches/{batch_id}/steps/{step_id}/complete", response_model=StepOut)
async def complete_step(
    batch_id: UUID,
    step_id: UUID,
    payload: CompleteStepIn,
    session: SessionDep,
    user: UserDep,
) -> StepOut:
    batch = await session.scalar(
        select(ProductionBatch)
        .where(ProductionBatch.id == batch_id)
        .with_for_update()
        .options(selectinload(ProductionBatch.steps))
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Партия не найдена")
    step = next((item for item in batch.steps if item.id == step_id), None)
    if step is None:
        raise HTTPException(status_code=404, detail="Шаг не найден")
    if step.status != "in_progress":
        raise HTTPException(status_code=409, detail="Сначала начните этот шаг")

    required = [
        key
        for key, spec in step.planned.items()
        if spec.get("required", True)
    ]
    missing = [key for key in required if key not in payload.actual]
    if missing:
        labels = [
            step.planned[key].get("label", key)
            for key in missing
        ]
        raise HTTPException(
            status_code=422,
            detail=f"Заполните обязательные параметры: {', '.join(labels)}",
        )

    now = datetime.now(timezone.utc)
    step.actual = payload.actual
    deviations: list[tuple[str, str, float, str]] = []
    for key, value in payload.actual.items():
        spec = step.planned.get(key)
        if spec is None:
            continue
        minimum, maximum = spec.get("min"), spec.get("max")
        if minimum is not None and value < minimum or maximum is not None and value > maximum:
            critical_min, critical_max = spec.get("critical_min"), spec.get("critical_max")
            critical = (
                critical_min is not None
                and value < critical_min
                or critical_max is not None
                and value > critical_max
            )
            label = spec.get("label", key)
            severity = "critical" if critical else "warning"
            deviations.append((label, severity, value, spec.get("unit", "")))

    for label, severity, value, unit in deviations:
        session.add(
            ProductionEvent(
                batch_id=batch.id,
                step_id=step.id,
                event_type="deviation",
                severity=severity,
                message=f"{label}: зафиксировано {value:g} {unit} вне допустимого диапазона",
                actor=user.full_name,
            )
        )
    critical_deviations = [item for item in deviations if item[1] == "critical"]
    if critical_deviations:
        batch.status = "attention"
        await session.commit()
        raise HTTPException(
            status_code=409,
            detail="Критическое отклонение. Шаг не завершён: вызовите мастера смены.",
        )

    step.status = "completed"
    step.completed_at = now
    if deviations:
        batch.status = "attention"
    elif batch.status == "queued":
        batch.status = "in_progress"
    still_required = [
        item
        for item in batch.steps
        if item.mandatory and item.status != "completed" and item.id != step.id
    ]
    if not still_required:
        batch.status = "awaiting_lab"
        session.add(
            ProductionEvent(
                batch_id=batch.id,
                event_type="batch_ready",
                severity="info",
                message="Все обязательные шаги выполнены · партия ожидает лабораторного контроля",
                actor=user.full_name,
            )
        )
    else:
        session.add(
            ProductionEvent(
                batch_id=batch.id,
                step_id=step.id,
                event_type="step_completed",
                severity="info",
                message=f"Шаг «{step.title}» завершён",
                actor=user.full_name,
            )
        )
    await session.commit()
    await session.refresh(step)
    return StepOut.model_validate(step)


@app.get("/api/equipment", response_model=list[EquipmentOut])
async def equipment(session: SessionDep, _: UserDep) -> list[EquipmentOut]:
    items = (await session.scalars(select(Equipment).order_by(Equipment.name))).all()
    return [EquipmentOut.model_validate(item) for item in items]


@app.get("/api/events", response_model=list[EventOut])
async def list_events(
    session: SessionDep,
    _: UserDep,
    batch_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[EventOut]:
    query = (
        select(ProductionEvent, ProductionBatch.number)
        .join(ProductionBatch, ProductionBatch.id == ProductionEvent.batch_id)
        .order_by(ProductionEvent.created_at.desc())
        .limit(limit)
    )
    if batch_id is not None:
        query = query.where(ProductionEvent.batch_id == batch_id)
    rows = (await session.execute(query)).all()
    return [
        EventOut(
            id=event.id,
            batch_id=event.batch_id,
            step_id=event.step_id,
            batch_number=number,
            event_type=event.event_type,
            severity=event.severity,
            message=event.message,
            actor=event.actor,
            created_at=event.created_at,
        )
        for event, number in rows
    ]


@app.post("/api/issues", status_code=status.HTTP_201_CREATED)
async def create_issue(
    payload: IssueIn, session: SessionDep, user: UserDep
) -> dict[str, str | UUID]:
    batch = await session.get(ProductionBatch, payload.batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Партия не найдена")
    if payload.step_id is not None:
        step = await session.get(ProductionStep, payload.step_id)
        if step is None or step.batch_id != batch.id:
            raise HTTPException(status_code=404, detail="Шаг этой партии не найден")

    issue = ProductionIssue(
        batch_id=batch.id,
        step_id=payload.step_id,
        category=payload.category,
        severity=payload.severity,
        description=payload.description,
        actor=user.full_name,
    )
    if payload.severity == "critical":
        batch.status = "attention"
    session.add(issue)
    session.add(
        ProductionEvent(
            batch_id=batch.id,
            step_id=payload.step_id,
            event_type="issue_reported",
            severity=payload.severity,
            message=f"{payload.category}: {payload.description}",
            actor=user.full_name,
        )
    )
    await session.commit()
    return {"id": issue.id, "message": "Сообщение передано мастеру смены"}


register_frontend(app)
