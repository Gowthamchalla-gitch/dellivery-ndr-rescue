
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import desc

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
    version="1.0.2",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    init_db()


# ---------------- REQUEST MODELS ----------------

class AWBRequest(BaseModel):
    awb: str


class MessageRequest(BaseModel):
    message: str


class TakeoverRequest(BaseModel):
    reason: str = "Human agent takeover"


class ReminderRequest(BaseModel):
    message: str = "Please confirm your delivery availability."


# ---------------- HEALTH ----------------

@app.get("/")
def root():
    return {
        "message": "Dellivery NDR Rescue API is running",
        "status": "healthy",
    }


@app.get("/health")
def health():
    return {"status": "healthy"}


# ---------------- DASHBOARD ----------------

@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db)):

    shipments = db.query(Shipment).all()
    total = len(shipments)

    rescued = sum(
        1 for s in shipments
        if s.rescued or s.outcome == "rescued"
    )

    pending = sum(
        1 for s in shipments
        if str(s.outcome).lower() == "pending"
    )

    rto = sum(
        1 for s in shipments
        if str(s.outcome).lower() in ("rto", "rto_confirmed")
        or str(s.status).lower() in ("rto", "rto_confirmed")
    )

    contacted = sum(1 for s in shipments if s.contacted)

    resolved = sum(
        1 for s in shipments
        if str(s.status).lower() == "resolved"
    )

    return {
        "total_shipments": total,
        "rescued": rescued,
        "pending": pending,
        "rto": rto,
        "contacted": contacted,
        "resolved": resolved,
        "rescue_rate": round(rescued / total * 100, 1) if total else 0,
        "time_to_resolve_minutes": 0,
    }


# ---------------- SHIPMENTS ----------------

@app.get("/api/shipments")
def get_shipments(db: Session = Depends(get_db)):
    return (
        db.query(Shipment)
        .order_by(desc(Shipment.created_at))
        .all()
    )


@app.get("/api/shipments/{awb}")
def get_shipment(awb: str, db: Session = Depends(get_db)):

    shipment = db.query(Shipment).filter(
        Shipment.awb == awb
    ).first()

    if not shipment:
        raise HTTPException(404, "Shipment not found")

    return shipment


# ---------------- AI PREDICTION ----------------

@app.post("/api/ai/predict")
def ai_predict(payload: dict, db: Session = Depends(get_db)):

    awb = payload.get("awb")

    shipment = None

    if awb:
        shipment = db.query(Shipment).filter(
            Shipment.awb == awb
        ).first()

    reason = (
        shipment.reason if shipment
        else payload.get("reason", "customer_unavailable")
    )

    attempts = payload.get("attempts", 1)

    recommendations = {
        "customer_unavailable":
            "Contact customer and confirm delivery availability.",

        "address_issue":
            "Ask customer to share the correct delivery address.",

        "delivery_rescheduled":
            "Confirm the preferred delivery date and time.",
    }

    recommendation = recommendations.get(
        reason,
        "Contact the customer to resolve the delivery issue."
    )

    return {
        "awb": awb,
        "reason": reason,
        "attempts": attempts,
        "prediction": recommendation,
        "recommended_action": recommendation,
    }


# ---------------- CONVERSATIONS ----------------

@app.get("/api/conversations")
def get_conversations(db: Session = Depends(get_db)):

    return (
        db.query(Conversation)
        .order_by(desc(Conversation.created_at))
        .all()
    )


@app.get("/api/conversations/{conversation_id}")
def get_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
):

    conversation = db.query(Conversation).filter(
        Conversation.id == conversation_id
    ).first()

    if not conversation:
        raise HTTPException(404, "Conversation not found")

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


@app.get("/api/conversations/{conversation_id}/messages")
def get_messages(
    conversation_id: int,
    db: Session = Depends(get_db),
):

    conversation = db.query(Conversation).filter(
        Conversation.id == conversation_id
    ).first()

    if not conversation:
        raise HTTPException(404, "Conversation not found")

    return (
        db.query(Message)
        .filter(Message.conversation_id == conversation_id)
        .order_by(Message.created_at)
        .all()
    )


@app.post("/api/conversations/{conversation_id}/messages")
def send_message(
    conversation_id: int,
    request: MessageRequest,
    db: Session = Depends(get_db),
):

    conversation = db.query(Conversation).filter(
        Conversation.id == conversation_id
    ).first()

    if not conversation:
        raise HTTPException(404, "Conversation not found")

    user_message = Message(
        conversation_id=conversation_id,
        sender="customer",
        text=request.message,
        created_at=now(),
    )

    db.add(user_message)
    db.commit()
    db.refresh(user_message)

    return {
        "message": "Message sent successfully",
        "data": user_message,
    }


# ---------------- START CONVERSATION ----------------

@app.post("/api/conversations")
def create_conversation(
    payload: AWBRequest,
    db: Session = Depends(get_db),
):

    awb = payload.awb.strip()

    shipment = db.query(Shipment).filter(
        Shipment.awb == awb
    ).first()

    if not shipment:
        raise HTTPException(404, "Shipment not found")

    existing = db.query(Conversation).filter(
        Conversation.shipment_awb == awb,
        Conversation.active == True,
    ).first()

    if existing:
        return existing

    conversation = Conversation(
        shipment_awb=awb,
        language=shipment.language,
        state="awaiting_choice",
        active=True,
        created_at=now(),
    )

    db.add(conversation)
    db.commit()
    db.refresh(conversation)

    return conversation


# AWB-based start endpoint
@app.post("/api/conversations/{awb}/start")
def start_conversation_by_awb(
    awb: str,
    db: Session = Depends(get_db),
):

    return create_conversation(
        AWBRequest(awb=awb),
        db,
    )


# ---------------- HUMAN TAKEOVER ----------------

@app.post("/api/conversations/{conversation_id}/takeover")
def human_takeover(
    conversation_id: int,
    request: TakeoverRequest,
    db: Session = Depends(get_db),
):

    conversation = db.query(Conversation).filter(
        Conversation.id == conversation_id
    ).first()

    if not conversation:
        raise HTTPException(404, "Conversation not found")

    conversation.state = "human"

    shipment = db.query(Shipment).filter(
        Shipment.awb == conversation.shipment_awb
    ).first()

    if shipment:
        shipment.human_takeover = True

        db.add(
            TimelineEvent(
                shipment_awb=shipment.awb,
                event_type="human_takeover",
                description=request.reason,
                created_at=now(),
            )
        )

    db.commit()

    return {
        "message": "Human takeover activated",
        "conversation_id": conversation_id,
    }


# AWB-based takeover endpoint
@app.post("/api/shipments/{awb}/takeover")
def shipment_takeover(
    awb: str,
    request: TakeoverRequest,
    db: Session = Depends(get_db),
):

    shipment = db.query(Shipment).filter(
        Shipment.awb == awb
    ).first()

    if not shipment:
        raise HTTPException(404, "Shipment not found")

    conversation = db.query(Conversation).filter(
        Conversation.shipment_awb == awb,
        Conversation.active == True,
    ).first()

    if not conversation:
        raise HTTPException(
            404,
            "Active conversation not found for this shipment"
        )

    conversation.state = "human"
    shipment.human_takeover = True

    db.add(
        TimelineEvent(
            shipment_awb=awb,
            event_type="human_takeover",
            description=request.reason,
            created_at=now(),
        )
    )

    db.commit()

    return {
        "message": "Human takeover activated",
        "awb": awb,
        "conversation_id": conversation.id,
    }


# ---------------- REMINDER ----------------

@app.post("/api/shipments/{awb}/reminder")
def send_reminder(
    awb: str,
    request: ReminderRequest,
    db: Session = Depends(get_db),
):

    shipment = db.query(Shipment).filter(
        Shipment.awb == awb
    ).first()

    if not shipment:
        raise HTTPException(404, "Shipment not found")

    return {
        "message": "Reminder request received",
        "awb": awb,
        "reminder": request.message,
    }


# ---------------- SYNC ----------------

@app.post("/api/sync")
def sync_data(db: Session = Depends(get_db)):

    return {
        "message": "Database sync check completed",
        "shipments": db.query(Shipment).count(),
        "conversations": db.query(Conversation).count(),
        "status": "success",
    }


# ---------------- DEMO SEED ----------------

@app.post("/api/demo/seed")
def demo_seed(db: Session = Depends(get_db)):

    init_db()

    return {
        "message": "Database initialization completed",
        "shipments": db.query(Shipment).count(),
        "conversations": db.query(Conversation).count(),
    }
