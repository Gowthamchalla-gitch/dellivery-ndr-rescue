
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
    inspect,
    text,
)
from sqlalchemy.orm import (
    declarative_base,
    sessionmaker,
    relationship,
)

# ==========================================
# DATABASE CONFIGURATION
# ==========================================

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "sqlite:///./dellivery.db",
)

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


# ==========================================
# DATE AND TIME
# ==========================================

def now():
    return datetime.now(timezone.utc)


# ==========================================
# SHIPMENT MODEL
# ==========================================

class Shipment(Base):
    __tablename__ = "shipments"

    id = Column(Integer, primary_key=True, index=True)

    awb = Column(
        String,
        unique=True,
        index=True,
        nullable=False,
    )

    customer_name = Column(String, default="")
    phone = Column(String, default="")
    address = Column(Text, default="")
    pincode = Column(String, default="")
    product = Column(String, default="")
    amount = Column(String, default="")
    payment_mode = Column(String, default="COD")

    status = Column(String, default="pending")
    outcome = Column(String, default="pending")
    reason = Column(
        String,
        default="customer_unavailable",
    )

    attempts = Column(Integer, default=1)

    contacted = Column(Boolean, default=False)
    rescued = Column(Boolean, default=False)
    human_takeover = Column(Boolean, default=False)

    language = Column(String, default="English")

    created_at = Column(
        DateTime(timezone=True),
        default=now,
    )

    updated_at = Column(
        DateTime(timezone=True),
        default=now,
        onupdate=now,
    )

    conversations = relationship(
        "Conversation",
        back_populates="shipment",
        cascade="all, delete-orphan",
    )


# ==========================================
# CONVERSATION MODEL
# ==========================================

class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)

    shipment_awb = Column(
        String,
        ForeignKey("shipments.awb"),
        index=True,
    )

    language = Column(String, default="English")

    state = Column(
        String,
        default="awaiting_choice",
    )

    active = Column(Boolean, default=True)

    created_at = Column(
        DateTime(timezone=True),
        default=now,
    )

    updated_at = Column(
        DateTime(timezone=True),
        default=now,
        onupdate=now,
    )

    shipment = relationship(
        "Shipment",
        back_populates="conversations",
    )

    messages = relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan",
    )


# ==========================================
# MESSAGE MODEL
# ==========================================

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

    text = Column(
        Text,
        nullable=False,
    )

    created_at = Column(
        DateTime(timezone=True),
        default=now,
    )

    conversation = relationship(
        "Conversation",
        back_populates="messages",
    )


# ==========================================
# TIMELINE EVENT MODEL
# ==========================================

class TimelineEvent(Base):
    __tablename__ = "timeline_events"

    id = Column(Integer, primary_key=True, index=True)

    shipment_awb = Column(
        String,
        index=True,
    )

    event_type = Column(
        String,
        default="update",
    )

    description = Column(
        Text,
        default="",
    )

    created_at = Column(
        DateTime(timezone=True),
        default=now,
    )


# ==========================================
# POSTGRESQL SCHEMA MIGRATION
# ==========================================

MIGRATIONS = {
    "shipments": [
        ("customer_name", "VARCHAR DEFAULT ''"),
        ("phone", "VARCHAR DEFAULT ''"),
        ("address", "TEXT DEFAULT ''"),
        ("pincode", "VARCHAR DEFAULT ''"),
        ("product", "VARCHAR DEFAULT ''"),
        ("amount", "VARCHAR DEFAULT ''"),
        ("payment_mode", "VARCHAR DEFAULT 'COD'"),
        ("status", "VARCHAR DEFAULT 'pending'"),
        ("outcome", "VARCHAR DEFAULT 'pending'"),
        ("reason", "VARCHAR DEFAULT 'customer_unavailable'"),
        ("attempts", "INTEGER DEFAULT 1"),
        ("contacted", "BOOLEAN DEFAULT FALSE"),
        ("rescued", "BOOLEAN DEFAULT FALSE"),
        ("human_takeover", "BOOLEAN DEFAULT FALSE"),
        ("language", "VARCHAR DEFAULT 'English'"),
        ("created_at", "TIMESTAMP WITH TIME ZONE DEFAULT NOW()"),
        ("updated_at", "TIMESTAMP WITH TIME ZONE DEFAULT NOW()"),
    ],

    "conversations": [
        ("shipment_awb", "VARCHAR"),
        ("language", "VARCHAR DEFAULT 'English'"),
        ("state", "VARCHAR DEFAULT 'awaiting_choice'"),
        ("active", "BOOLEAN DEFAULT TRUE"),
        ("created_at", "TIMESTAMP WITH TIME ZONE DEFAULT NOW()"),
        ("updated_at", "TIMESTAMP WITH TIME ZONE DEFAULT NOW()"),
    ],

    "messages": [
        ("conversation_id", "INTEGER"),
        ("sender", "VARCHAR DEFAULT 'customer'"),
        ("text", "TEXT"),
        ("created_at", "TIMESTAMP WITH TIME ZONE DEFAULT NOW()"),
    ],

    "timeline_events": [
        ("shipment_awb", "VARCHAR"),
        ("event_type", "VARCHAR DEFAULT 'update'"),
        ("description", "TEXT DEFAULT ''"),
        ("created_at", "TIMESTAMP WITH TIME ZONE DEFAULT NOW()"),
    ],
}


def migrate_existing_database():

    if engine.dialect.name != "postgresql":
        print("PostgreSQL migration skipped.")
        return

    print("Checking PostgreSQL schema...")

    with engine.begin() as connection:

        inspector = inspect(connection)

        existing_tables = set(
            inspector.get_table_names()
        )

        for table, columns in MIGRATIONS.items():

            if table not in existing_tables:
                continue

            existing_columns = {
                column["name"]
                for column in inspector.get_columns(table)
            }

            for column_name, column_type in columns:

                if column_name not in existing_columns:

                    query = (
                        f'ALTER TABLE "{table}" '
                        f'ADD COLUMN IF NOT EXISTS '
                        f'"{column_name}" {column_type}'
                    )

                    connection.execute(text(query))

                    print(
                        f"Added missing column: "
                        f"{table}.{column_name}"
                    )

    print("PostgreSQL migration completed.")


# ==========================================
# DATABASE INITIALIZATION
# ==========================================

def init_db():

    print("Initializing Dellivery database...")

    # Create tables that do not exist
    Base.metadata.create_all(bind=engine)

    # Update existing PostgreSQL tables
    migrate_existing_database()

    print("Database initialization completed.")


# ==========================================
# DATABASE SESSION
# ==========================================

def get_db():

    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()
