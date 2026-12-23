
from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import desc
from datetime import timedelta

from .config import settings
from .db import (
    init_db,
    get_db,
    Shipment,
    Conversation,
    Message,
    TimelineEvent,
    now,
)

app = FastAPI(
    title="Dellivery NDR Rescue API",
    version="1.0.0",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Startup
@app.on_event("startup")
def startup():
    init_db()


# Request models
class MessageRequest(BaseModel):
    message: str


class TakeoverRequest(BaseModel):
    reason: str = "Human agent takeover"


class ReminderRequest(BaseModel):
    message: str = "Please confirm your delivery availability."


# Health check
@app.get("/")
def root():
    return {
        "message": "Dellivery NDR Rescue API is running",
        "status": "healthy",
    }


@app.get("/health")
def health():
    return {"status": "healthy"}


# Dashboard
@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db)):
    all_s = db.query(Shipment).all()

    total = len(all_s)

    rescued = sum(
        1 for s in all_s
        if s.rescued or s.outcome == "rescued"
    )

    pending = sum(
        1 for s in all_s
        if s.outcome == "pending"
    )

    rto = sum(
        1 for s in all_s
        if s.outcome in ("rto", "rto_confirmed")
        or s.status in ("rto", "rto_confirmed")
    )

    contacted = sum(
        1 for s in all_s
        if s.contacted
    )

    resolved = sum(
        1 for s in all_s
        if s.status == "resolved"
    )

    return {
        "total_shipments": total,
        "rescued": rescued,
        "pending": pending,
        "rto": rto,
        "contacted": contacted,
        "resolved": resolved,
        "rescue_rate": round(
            rescued / total * 100, 1
        ) if total else 0,
        "time_to_resolve_minutes": 0,
    }


# Shipments
@app.get("/api/shipments")
def get_shipments(db: Session = Depends(get_db)):
    shipments = (
        db.query(Shipment)
        .order_by(desc(Shipment.created_at))
        .all()
    )

    return shipments


@app.get("/api/shipments/{awb}")
def get_shipment(awb: str, db: Session = Depends(get_db)):
    shipment = (
        db.query(Shipment)
        .filter(Shipment.awb == awb)
        .first()
    )

    if not shipment:
        raise HTTPException(
            status_code=404,
            detail="Shipment not found",
        )

    return shipment


# AI prediction
@app.post("/api/ai/predict")
def ai_predict(payload: dict, db: Session = Depends(get_db)):
    awb = payload.get("awb")

    shipment = None

    if awb:
        shipment = (
            db.query(Shipment)
            .filter(Shipment.awb == awb)
            .first()
        )

    if not shipment:
        reason = payload.get("reason", "customer_unavailable")
        attempts = payload.get("attempts", 1)
    else:
        reason = shipment.ndr_reason
        attempts = shipment.attempts or 1

    if reason == "customer_unavailable":
        recommendation = "Contact customer and confirm delivery availability."
    elif reason == "address_issue":
        recommendation = "Ask customer to share the correct delivery address."
    elif reason == "delivery_rescheduled":
        recommendation = "Confirm the preferred delivery date and time."
    else:
        recommendation = "Contact the customer to resolve the delivery issue."

    return {
        "awb": awb,
        "reason": reason,
        "attempts": attempts,
        "prediction": recommendation,
        "recommended_action": recommendation,
    }


# Conversations
@app.get("/api/conversations")
def get_conversations(db: Session = Depends(get_db)):
    conversations = (
        db.query(Conversation)
        .order_by(desc(Conversation.created_at))
        .all()
    )

    return conversations


@app.get("/api/conversations/{conversation_id}")
def get_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
):
    conversation = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id)
        .first()
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found",
        )

    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conversation_id)
        .order_by(Message.created_at)
        .all()
    )

    return {
        "conversation": conversation,
        "messages": messages,
    }


# Conversation messages
@app.get("/api/conversations/{conversation_id}/messages")
def get_messages(
    conversation_id: int,
    db: Session = Depends(get_db),
):
    conversation = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id)
        .first()
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found",
        )

    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conversation_id)
        .order_by(Message.created_at)
        .all()
    )

    return messages


# Send message
@app.post("/api/conversations/{conversation_id}/messages")
def send_message(
    conversation_id: int,
    request: MessageRequest,
    db: Session = Depends(get_db),
):
    conversation = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id)
        .first()
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found",
        )

    user_message = Message(
        conversation_id=conversation_id,
        sender="customer",
        content=request.message,
        created_at=now(),
    )

    db.add(user_message)
    db.commit()
    db.refresh(user_message)

    return {
        "message": "Message sent successfully",
        "data": user_message,
    }


# Human takeover
@app.post("/api/conversations/{conversation_id}/takeover")
def human_takeover(
    conversation_id: int,
    request: TakeoverRequest,
    db: Session = Depends(get_db),
):
    conversation = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id)
        .first()
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found",
        )

    if hasattr(conversation, "status"):
        conversation.status = "human"

    event = TimelineEvent(
        shipment_id=conversation.shipment_id,
        event_type="human_takeover",
        description=request.reason,
        created_at=now(),
    )

    db.add(event)
    db.commit()

    return {
        "message": "Human takeover activated",
        "conversation_id": conversation_id,
    }


# Reminder
@app.post("/api/shipments/{awb}/reminder")
def send_reminder(
    awb: str,
    request: ReminderRequest,
    db: Session = Depends(get_db),
):
    shipment = (
        db.query(Shipment)
        .filter(Shipment.awb == awb)
        .first()
    )

    if not shipment:
        raise HTTPException(
            status_code=404,
            detail="Shipment not found",
        )

    return {
        "message": "Reminder request received",
        "awb": awb,
        "reminder": request.message,
    }


# Demo seed endpoint
@app.post("/api/demo/seed")
def demo_seed(db: Session = Depends(get_db)):
    init_db()

    return {
        "message": "Database initialization completed",
        "shipments": db.query(Shipment).count(),
    }
