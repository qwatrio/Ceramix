from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    role_id: Mapped[UUID | None] = mapped_column(ForeignKey("roles.id"), nullable=True, index=True)
    department_id: Mapped[UUID | None] = mapped_column(ForeignKey("departments.id"), nullable=True, index=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    full_name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    role: Mapped[str] = mapped_column(String(80), default="Оператор линии")
    department: Mapped[str] = mapped_column(String(100), default="Цех керамогранита")


class Product(Base):
    __tablename__ = "products"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    format: Mapped[str] = mapped_column(String(40), default="")
    surface: Mapped[str] = mapped_column(String(80), default="")

    status_id: Mapped[UUID | None] = mapped_column(nullable=True)
    collection_id: Mapped[UUID | None] = mapped_column(nullable=True)
    tile_format_id: Mapped[UUID | None] = mapped_column(nullable=True)
    recipe_id: Mapped[UUID | None] = mapped_column(nullable=True)
    surface_type_id: Mapped[UUID | None] = mapped_column(nullable=True)
    department_id: Mapped[UUID | None] = mapped_column(nullable=True)
    tile_type_id: Mapped[UUID | None] = mapped_column(nullable=True)
    color_id: Mapped[UUID | None] = mapped_column(nullable=True)
    product_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    product_quantity: Mapped[float | None] = mapped_column(Float, nullable=True)

    batches: Mapped[list["ProductionBatch"]] = relationship(back_populates="product")


class Equipment(Base):
    __tablename__ = "equipment"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    line: Mapped[str] = mapped_column(String(80))
    state: Mapped[str] = mapped_column(String(30), default="running")
    telemetry: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProductionBatch(Base):
    __tablename__ = "production_batches"
    __table_args__ = (CheckConstraint("status IN ('queued', 'in_progress', 'attention', 'awaiting_lab', 'completed')", name="ck_batch_status"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    number: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    product_id: Mapped[UUID] = mapped_column(ForeignKey("products.id"))
    department_id: Mapped[UUID | None] = mapped_column(ForeignKey("departments.id"), nullable=True)
    line: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(30), default="queued", index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    arrived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    product: Mapped[Product] = relationship(back_populates="batches")
    steps: Mapped[list["ProductionStep"]] = relationship(back_populates="batch", cascade="all, delete-orphan", order_by="ProductionStep.sequence")
    events: Mapped[list["ProductionEvent"]] = relationship(back_populates="batch", cascade="all, delete-orphan")


class ProductionStep(Base):
    __tablename__ = "production_steps"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("production_batches.id", ondelete="CASCADE"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(120))
    step_type: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(30), default="pending")
    instructions: Mapped[str] = mapped_column(Text, default="")
    mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    planned: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    actual: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    batch: Mapped[ProductionBatch] = relationship(back_populates="steps")


class ProductionEvent(Base):
    __tablename__ = "production_events"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("production_batches.id", ondelete="CASCADE"), index=True)
    step_id: Mapped[UUID | None] = mapped_column(ForeignKey("production_steps.id", ondelete="SET NULL"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(60))
    severity: Mapped[str] = mapped_column(String(20), default="info")
    message: Mapped[str] = mapped_column(Text)
    actor: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    batch: Mapped[ProductionBatch] = relationship(back_populates="events")


class ProductionIssue(Base):
    __tablename__ = "production_issues"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("production_batches.id", ondelete="CASCADE"), index=True)
    step_id: Mapped[UUID | None] = mapped_column(ForeignKey("production_steps.id", ondelete="SET NULL"), nullable=True)
    category: Mapped[str] = mapped_column(String(60))
    severity: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(Text)
    actor: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
