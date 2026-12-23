
from sqlalchemy import (
    create_engine,
    String,
    Text,
    DateTime,
    Boolean,
    Integer,
    Float,
    ForeignKey
)

from sqlalchemy.orm import (
    DeclarativeBase,
    sessionmaker,
    Mapped,
    mapped_column,
    relationship
)

from datetime import datetime, timezone
from .config import settings


# Database URL and driver configuration
database_url = settings.database_url

if database_url.startswith("postgres://"):
    database_url = database_url.replace(
        "postgres://",
        "postgresql+psycopg2://",
        1
    )

elif database_url.startswith("postgresql://"):
    database_url = database_url.replace(
        "postgresql://",
        "postgresql+psycopg2://",
        1
    )


# SQLite configuration
connect_args = (
    {"check_same_thread": False}
    if database_url.startswith("sqlite")
    else {}
)


# Database engine
engine = create_engine(
    database_url,
    connect_args=connect_args,
    pool_pre_ping=True
)


# Database session
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False
)


# UTC timestamp
def now():
    return datetime.now(timezone.utc)


# Base model
class Base(DeclarativeBase):
    pass


# Shipment table
class Shipment(Base):
    __tablename__ = "shipments"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    awb: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        index=True
    )

    customer_name: Mapped[str] = mapped_column(
        String(160),
        default="Customer"
    )

    city: Mapped[str] = mapped_column(
        String(120),
        default=""
    )

    pincode: Mapped[str] = mapped_column(
        String(12),
        default=""
    )

    reason: Mapped[str] = mapped_column(
        String(100),
        default="unreachable"
    )

    language: Mapped[str] = mapped_column(
        String(30),
        default="English"
    )

    status: Mapped[str] = mapped_column(
        String(40),
        default="open"
    )

    outcome: Mapped[str] = mapped_column(
        String(60),
        default="pending"
    )

    contacted: Mapped[bool] = mapped_column(
        Boolean,
        default=False
    )

    rescued: Mapped[bool] = mapped_column(
        Boolean,
        default=False
    )

    human_takeover: Mapped[bool] = mapped_column(
        Boolean,
        default=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now,
        onupdate=now
    )


# Conversation table
class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    shipment_awb: Mapped[str] = mapped_column(
        ForeignKey("shipments.awb"),
        index=True
    )

    language: Mapped[str] = mapped_column(
        String(30),
        default="English"
    )

    tms_api_key: Mapped[str] = mapped_column(
        Text,
        default=""
    )

    state: Mapped[str] = mapped_column(
        String(40),
        default="awaiting_choice"
    )

    active: Mapped[bool] = mapped_column(
        Boolean,
        default=True
    )

    opted_out: Mapped[bool] = mapped_column(
        Boolean,
        default=False
    )

    reminder_sent: Mapped[bool] = mapped_column(
        Boolean,
        default=False
    )

    last_customer_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now
    )


# Message table
class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id"),
        index=True
    )

    sender: Mapped[str] = mapped_column(
        String(20)
    )

    text: Mapped[str] = mapped_column(
        Text
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now
    )


# Timeline event table
class TimelineEvent(Base):
    __tablename__ = "timeline_events"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    shipment_awb: Mapped[str] = mapped_column(
        ForeignKey("shipments.awb"),
        index=True
    )

    event_type: Mapped[str] = mapped_column(
        String(80)
    )

    description: Mapped[str] = mapped_column(
        Text
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now
    )


# Write record table
class WriteRecord(Base):
    __tablename__ = "write_records"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(180),
        unique=True,
        index=True
    )

    shipment_awb: Mapped[str] = mapped_column(
        String(100),
        index=True
    )

    action: Mapped[str] = mapped_column(
        String(50)
    )

    payload: Mapped[str] = mapped_column(
        Text,
        default="{}"
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="pending"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now
    )


# Initialize database
def init_db():
    Base.metadata.create_all(bind=engine)


# Database dependency
def get_db():
    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()
