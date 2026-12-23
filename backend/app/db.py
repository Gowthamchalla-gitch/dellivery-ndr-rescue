
from sqlalchemy import (
    create_engine,
    String,
    Text,
    DateTime,
    Boolean,
    Integer,
    ForeignKey
)

from sqlalchemy.orm import (
    DeclarativeBase,
    sessionmaker,
    Mapped,
    mapped_column
)

from datetime import datetime, timezone
from .config import settings


# Database URL configuration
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

connect_args = (
    {"check_same_thread": False}
    if database_url.startswith("sqlite")
    else {}
)

engine = create_engine(
    database_url,
    connect_args=connect_args,
    pool_pre_ping=True
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False
)


def now():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


# Shipment table
class Shipment(Base):
    __tablename__ = "shipments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    awb: Mapped[str] = mapped_column(
        String(100), unique=True, index=True
    )

    customer_name: Mapped[str] = mapped_column(
        String(160), default="Customer"
    )

    city: Mapped[str] = mapped_column(
        String(120), default=""
    )

    pincode: Mapped[str] = mapped_column(
        String(12), default=""
    )

    reason: Mapped[str] = mapped_column(
        String(100), default="unreachable"
    )

    language: Mapped[str] = mapped_column(
        String(30), default="English"
    )

    status: Mapped[str] = mapped_column(
        String(40), default="open"
    )

    outcome: Mapped[str] = mapped_column(
        String(60), default="pending"
    )

    contacted: Mapped[bool] = mapped_column(
        Boolean, default=False
    )

    rescued: Mapped[bool] = mapped_column(
        Boolean, default=False
    )

    human_takeover: Mapped[bool] = mapped_column(
        Boolean, default=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now, onupdate=now
    )


# Conversation table
class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    shipment_awb: Mapped[str] = mapped_column(
        ForeignKey("shipments.awb"), index=True
    )

    language: Mapped[str] = mapped_column(
        String(30), default="English"
    )

    tms_api_key: Mapped[str] = mapped_column(
        Text, default=""
    )

    state: Mapped[str] = mapped_column(
        String(40), default="awaiting_choice"
    )

    active: Mapped[bool] = mapped_column(
        Boolean, default=True
    )

    opted_out: Mapped[bool] = mapped_column(
        Boolean, default=False
    )

    reminder_sent: Mapped[bool] = mapped_column(
        Boolean, default=False
    )

    last_customer_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now
    )


# Message table
class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id"), index=True
    )

    sender: Mapped[str] = mapped_column(String(20))

    text: Mapped[str] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now
    )


# Timeline event table
class TimelineEvent(Base):
    __tablename__ = "timeline_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    shipment_awb: Mapped[str] = mapped_column(
        ForeignKey("shipments.awb"), index=True
    )

    event_type: Mapped[str] = mapped_column(String(80))

    description: Mapped[str] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now
    )


# Write record table
class WriteRecord(Base):
    __tablename__ = "write_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    idempotency_key: Mapped[str] = mapped_column(
        String(180), unique=True, index=True
    )

    shipment_awb: Mapped[str] = mapped_column(
        String(100), index=True
    )

    action: Mapped[str] = mapped_column(String(50))

    payload: Mapped[str] = mapped_column(Text, default="{}")

    status: Mapped[str] = mapped_column(
        String(20), default="pending"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now
    )


# Insert sample data only when database is empty
def seed_sample_data(db):
    if db.query(Shipment).first() is not None:
        return

    samples = [
        Shipment(
            awb="DLV1001",
            customer_name="Rahul Sharma",
            city="Hyderabad",
            pincode="500001",
            reason="customer_unavailable",
            language="English",
            status="resolved",
            outcome="rescued",
            contacted=True,
            rescued=True
        ),
        Shipment(
            awb="DLV1002",
            customer_name="Priya Reddy",
            city="Bengaluru",
            pincode="560001",
            reason="address_issue",
            language="English",
            status="resolved",
            outcome="rescued",
            contacted=True,
            rescued=True
        ),
        Shipment(
            awb="DLV1003",
            customer_name="Arjun Kumar",
            city="Chennai",
            pincode="600001",
            reason="customer_unavailable",
            language="Tamil",
            status="open",
            outcome="pending",
            contacted=True,
            rescued=False
        ),
        Shipment(
            awb="DLV1004",
            customer_name="Sneha Patel",
            city="Mumbai",
            pincode="400001",
            reason="delivery_rescheduled",
            language="Hindi",
            status="open",
            outcome="pending",
            contacted=False,
            rescued=False
        ),
        Shipment(
            awb="DLV1005",
            customer_name="Vikram Singh",
            city="Delhi",
            pincode="110001",
            reason="customer_unavailable",
            language="Hindi",
            status="rto",
            outcome="rto",
            contacted=True,
            rescued=False
        )
    ]

    db.add_all(samples)
    db.commit()

    print("Successfully inserted 5 sample shipments")


# Initialize database
def init_db():
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()

    try:
        seed_sample_data(db)
        print("Database initialized successfully")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# Database dependency
def get_db():
    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()
