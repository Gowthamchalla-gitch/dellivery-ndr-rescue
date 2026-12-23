
import os
from datetime import datetime, timezone

from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Boolean,
    DateTime,
    Text,
    ForeignKey,
)
from sqlalchemy.orm import (
    declarative_base,
    sessionmaker,
    relationship,
)

# --------------------------------
# Database configuration
# --------------------------------

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./dellivery.db")

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://",
        "postgresql+psycopg2://",
        1,
    )
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://",
        "postgresql+psycopg2://",
        1,
    )

connect_args = (
    {"check_same_thread": False}
    if DATABASE_URL.startswith("sqlite")
    else {}
)

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


# --------------------------------
# Date and time
# --------------------------------

def now():
    return datetime.now(timezone.utc)


# --------------------------------
# Shipment model
# --------------------------------

class Shipment(Base):
    __tablename__ = "shipments"

    id = Column(Integer, primary_key=True, index=True)
    awb = Column(String, unique=True, index=True, nullable=False)
    customer_name = Column(String, default="")
    phone = Column(String, default="")
    address = Column(Text, default="")
    pincode = Column(String, default="")
    product = Column(String, default="")
    amount = Column(String, default="")
    payment_mode = Column(String, default="COD")

    status = Column(String, default="pending")
    outcome = Column(String, default="pending")
    reason = Column(String, default="customer_unavailable")

    attempts = Column(Integer, default=1)
    contacted = Column(Boolean, default=False)
    rescued = Column(Boolean, default=False)
    human_takeover = Column(Boolean, default=False)

    language = Column(String, default="English")

    created_at = Column(DateTime(timezone=True), default=now)
    updated_at = Column(DateTime(timezone=True), default=now)

    conversations = relationship(
        "Conversation",
        back_populates="shipment",
        cascade="all, delete-orphan",
    )


# --------------------------------
# Conversation model
# --------------------------------

class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)

    shipment_awb = Column(
        String,
        ForeignKey("shipments.awb"),
        index=True,
    )

    language = Column(String, default="English")
    state = Column(String, default="awaiting_choice")
    active = Column(Boolean, default=True)

    created_at = Column(DateTime(timezone=True), default=now)
    updated_at = Column(DateTime(timezone=True), default=now)

    shipment = relationship(
        "Shipment",
        back_populates="conversations",
    )

    messages = relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan",
    )


# --------------------------------
# Message model
# --------------------------------

class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)

    conversation_id = Column(
        Integer,
        ForeignKey("conversations.id"),
        nullable=False,
        index=True,
    )

    sender = Column(String, default="customer")
    text = Column(Text, nullable=False)

    created_at = Column(DateTime(timezone=True), default=now)

    conversation = relationship(
        "Conversation",
        back_populates="messages",
    )


# --------------------------------
# Timeline event model
# --------------------------------

class TimelineEvent(Base):
    __tablename__ = "timeline_events"

    id = Column(Integer, primary_key=True, index=True)

    shipment_awb = Column(String, index=True)

    event_type = Column(String, default="update")
    description = Column(Text, default="")

    created_at = Column(DateTime(timezone=True), default=now)


# --------------------------------
# Database initialization
# --------------------------------

def init_db():
    Base.metadata.create_all(bind=engine)


# --------------------------------
# Database session
# --------------------------------

def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
