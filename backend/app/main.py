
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

# --------------------------------
# FastAPI application
# --------------------------------

app = FastAPI(
    title="Dellivery NDR Rescue API",
    version="1.0.2",
    description="AI-powered Non Delivery Report Rescue Platform",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------
# Database startup
# --------------------------------

@app.on_event("startup")
def startup():
    init_db()


# --------------------------------
# Request models
# --------------------------------

class MessageRequest(BaseModel):
    sender: str = "customer"
    text: str


class ShipmentCreate(BaseModel):
    awb: str
    customer_name: str = ""
    phone: str = ""
    address: str = ""
    pincode: str = ""
    product: str = ""
    amount: str = ""
    payment_mode: str = "COD"
    status: str = "pending"
    outcome: str = "pending"
    reason: str = "customer_unavailable"
    attempts: int = 1
    contacted: bool = False
    rescued: bool = False
    human_takeover: bool = False
    language: str = "English"


# --------------------------------
# Health endpoint
# --------------------------------

@app.get("/")
def root():
    return {
        "message": "Dellivery NDR Rescue API is running",
        "status": "healthy",
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "database": "connected",
    }


# --------------------------------
# Dashboard endpoint
# --------------------------------

@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db)):

    shipments = db.query(Shipment).all()

    total = len(shipments)

    rescued = sum(1 for s in shipments if s.outcome == "rescued")

    pending = sum(
        1 for s in shipments
        if s.outcome == "pending"
    )

    rto = sum(
        1 for s in shipments
        if s.outcome == "rto"
    )

    contacted = sum(
        1 for s in shipments
        if s.contacted
    )

    resolved = sum(
        1 for s in shipments
        if s.status == "resolved"
    )

    rescue_rate = (
        round((rescued / total) * 100, 2)
        if total else 0
    )

    return {
        "total_shipments": total,
        "rescued": rescued,
        "pending": pending,
        "rto": rto,
        "contacted": contacted,
        "resolved": resolved,
        "rescue_rate": rescue_rate,
        "time_to_resolve_minutes": 0,
    }


# --------------------------------
# Shipment endpoints
# --------------------------------

@app.get("/api/shipments")
def get_shipments(db: Session = Depends(get_db)):

    shipments = (
        db.query(Shipment)
        .order_by(desc(Shipment.created_at))
        .all()
    )

    return [
        {
            "id": s.id,
            "awb": s.awb,
            "customer_name": s.customer_name,
            "phone": s.phone,
            "address": s.address,
            "pincode": s.pincode,
            "product": s.product,
            "amount": s.amount,
            "payment_mode": s.payment_mode,
            "status": s.status,
            "outcome": s.outcome,
            "reason": s.reason,
            "attempts": s.attempts,
            "contacted": s.contacted,
            "rescued": s.rescued,
            "human_takeover": s.human_takeover,
            "language": s.language,
            "created_at": s.created_at,
        }
        for s in shipments
    ]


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

    return {
        "id": shipment.id,
        "awb": shipment.awb,
        "customer_name": shipment.customer_name,
        "phone": shipment.phone,
        "address": shipment.address,
        "pincode": shipment.pincode,
        "product": shipment.product,
        "amount": shipment.amount,
        "payment_mode": shipment.payment_mode,
        "status": shipment.status,
        "outcome": shipment.outcome,
        "reason": shipment.reason,
        "attempts": shipment.attempts,
        "contacted": shipment.contacted,
        "rescued": shipment.rescued,
        "human_takeover": shipment.human_takeover,
        "language": shipment.language,
    }


@app.post("/api/shipments")
def create_shipment(
    data: ShipmentCreate,
    db: Session = Depends(get_db),
):

    existing = (
        db.query(Shipment)
        .filter(Shipment.awb == data.awb)
        .first()
    )

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Shipment AWB already exists",
        )

    shipment = Shipment(**data.model_dump())

    db.add(shipment)

    db.add(
        TimelineEvent(
            shipment_awb=data.awb,
            event_type="NDR_CREATED",
            description="New shipment created",
        )
    )

    db.commit()
    db.refresh(shipment)

    return {
        "success": True,
        "awb": shipment.awb,
        "id": shipment.id,
    }


# --------------------------------
# Conversation endpoints
# --------------------------------

@app.get("/api/conversations")
def get_conversations(db: Session = Depends(get_db)):

    conversations = (
        db.query(Conversation)
        .order_by(desc(Conversation.created_at))
        .all()
    )

    result = []

    for conversation in conversations:

        shipment = (
            db.query(Shipment)
            .filter(
                Shipment.awb == conversation.shipment_awb
            )
            .first()
        )

        messages = (
            db.query(Message)
            .filter(
                Message.conversation_id == conversation.id
            )
            .order_by(Message.created_at)
            .all()
        )

        result.append({
            "id": conversation.id,
            "shipment_awb": conversation.shipment_awb,
            "customer_name": (
                shipment.customer_name if shipment else "Unknown"
            ),
            "language": conversation.language,
            "state": conversation.state,
            "active": conversation.active,
            "message_count": len(messages),
            "last_message": (
                messages[-1].text if messages else ""
            ),
            "created_at": conversation.created_at,
        })

    return result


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
        .filter(
            Message.conversation_id == conversation_id
        )
        .order_by(Message.created_at)
        .all()
    )

    return {
        "id": conversation.id,
        "shipment_awb": conversation.shipment_awb,
        "language": conversation.language,
        "state": conversation.state,
        "active": conversation.active,
        "messages": [
            {
                "id": m.id,
                "sender": m.sender,
                "text": m.text,
                "created_at": m.created_at,
            }
            for m in messages
        ],
    }


@app.post("/api/conversations/{conversation_id}/messages")
def send_message(
    conversation_id: int,
    data: MessageRequest,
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

    message = Message(
        conversation_id=conversation_id,
        sender=data.sender,
        text=data.text,
    )

    db.add(message)

    conversation.updated_at = now()

    db.commit()
    db.refresh(message)

    return {
        "success": True,
        "message": {
            "id": message.id,
            "sender": message.sender,
            "text": message.text,
            "created_at": message.created_at,
        },
    }


# --------------------------------
# Timeline endpoint
# --------------------------------

@app.get("/api/shipments/{awb}/timeline")
def get_timeline(
    awb: str,
    db: Session = Depends(get_db),
):

    events = (
        db.query(TimelineEvent)
        .filter(TimelineEvent.shipment_awb == awb)
        .order_by(desc(TimelineEvent.created_at))
        .all()
    )

    return [
        {
            "id": event.id,
            "shipment_awb": event.shipment_awb,
            "event_type": event.event_type,
            "description": event.description,
            "created_at": event.created_at,
        }
        for event in events
    ]


# --------------------------------
# AI prediction endpoint
# --------------------------------

@app.post("/api/ai/predict")
def ai_predict(
    awb: str,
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

    if shipment.reason == "wrong_address":
        recommendation = "Confirm the correct delivery address"

    elif shipment.reason == "unreachable":
        recommendation = "Contact customer through WhatsApp"

    else:
        recommendation = "Schedule another delivery attempt"

    return {
        "awb": awb,
        "reason": shipment.reason,
        "attempts": shipment.attempts,
        "recommendation": recommendation,
        "confidence": 0.90,
    }


# --------------------------------
# DEMO DATA SEED ENDPOINT
# --------------------------------

@app.post("/api/demo/seed")
def seed_demo_data(db: Session = Depends(get_db)):

    demo_shipments = [
        {
            "awb": "DLV1001",
            "customer_name": "Rahul Sharma",
            "phone": "9876500001",
            "address": "Madhapur, Hyderabad",
            "pincode": "500001",
            "product": "Wireless Headphones",
            "amount": "2499",
            "payment_mode": "COD",
            "status": "resolved",
            "outcome": "rescued",
            "reason": "customer_unavailable",
            "attempts": 2,
            "contacted": True,
            "rescued": True,
            "human_takeover": False,
            "language": "English",
        },
        {
            "awb": "DLV1002",
            "customer_name": "Priya Reddy",
            "phone": "9876500002",
            "address": "Whitefield, Bengaluru",
            "pincode": "560001",
            "product": "Smart Watch",
            "amount": "3999",
            "payment_mode": "COD",
            "status": "pending",
            "outcome": "pending",
            "reason": "customer_unavailable",
            "attempts": 1,
            "contacted": True,
            "rescued": False,
            "human_takeover": False,
            "language": "Hinglish",
        },
        {
            "awb": "DLV1003",
            "customer_name": "Arjun Kumar",
            "phone": "9876500003",
            "address": "T Nagar, Chennai",
            "pincode": "600001",
            "product": "Bluetooth Speaker",
            "amount": "1999",
            "payment_mode": "COD",
            "status": "resolved",
            "outcome": "rescued",
            "reason": "wrong_address",
            "attempts": 2,
            "contacted": True,
            "rescued": True,
            "human_takeover": True,
            "language": "Tamil",
        },
        {
            "awb": "DLV1004",
            "customer_name": "Sneha Patel",
            "phone": "9876500004",
            "address": "Andheri, Mumbai",
            "pincode": "400001",
            "product": "Laptop Stand",
            "amount": "1299",
            "payment_mode": "COD",
            "status": "pending",
            "outcome": "pending",
            "reason": "unreachable",
            "attempts": 1,
            "contacted": False,
            "rescued": False,
            "human_takeover": False,
            "language": "Hindi",
        },
        {
            "awb": "DLV1005",
            "customer_name": "Vikram Singh",
            "phone": "9876500005",
            "address": "Connaught Place, Delhi",
            "pincode": "110001",
            "product": "Power Bank",
            "amount": "1799",
            "payment_mode": "COD",
            "status": "closed",
            "outcome": "rto",
            "reason": "customer_unavailable",
            "attempts": 3,
            "contacted": True,
            "rescued": False,
            "human_takeover": False,
            "language": "English",
        },
    ]

    try:
        created = 0
        conversations_created = 0
        messages_created = 0
        timeline_created = 0

        for item in demo_shipments:

            shipment = (
                db.query(Shipment)
                .filter(Shipment.awb == item["awb"])
                .first()
            )

            if shipment:
                continue

            shipment = Shipment(**item)

            db.add(shipment)
            db.flush()

            created += 1

            conversation = Conversation(
                shipment_awb=shipment.awb,
                language=shipment.language,
                state="awaiting_choice",
                active=True,
            )

            db.add(conversation)
            db.flush()

            conversations_created += 1

            demo_messages = [
                Message(
                    conversation_id=conversation.id,
                    sender="assistant",
                    text=(
                        f"Hello {shipment.customer_name}! "
                        "We noticed a delivery issue with your order. "
                        "Would you like to schedule another delivery attempt?"
                    ),
                ),
                Message(
                    conversation_id=conversation.id,
                    sender="customer",
                    text="Yes, please help me with my delivery.",
                ),
            ]

            db.add_all(demo_messages)
            messages_created += len(demo_messages)

            timeline = TimelineEvent(
                shipment_awb=shipment.awb,
                event_type="NDR_CREATED",
                description=(
                    f"Delivery issue registered for "
                    f"{shipment.customer_name}."
                ),
            )

            db.add(timeline)
            timeline_created += 1

        db.commit()

        return {
            "success": True,
            "message": "Demo data seeded successfully",
            "shipments_created": created,
            "conversations_created": conversations_created,
            "messages_created": messages_created,
            "timeline_events_created": timeline_created,
            "total_shipments": db.query(Shipment).count(),
            "total_conversations": db.query(Conversation).count(),
            "total_messages": db.query(Message).count(),
            "total_timeline_events": db.query(TimelineEvent).count(),
        }

    except Exception as e:
        db.rollback()
        print("DEMO SEED ERROR:", repr(e))

        raise HTTPException(
            status_code=500,
            detail=f"Demo seed failed: {str(e)}",
        )
