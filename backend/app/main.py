
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import desc, text

from .db import (
    init_db,
    get_db,
    engine,
    Shipment,
    Conversation,
    Message,
    TimelineEvent,
    now,
)


# ==========================================
# FASTAPI APPLICATION
# ==========================================

app = FastAPI(
    title="Dellivery NDR Rescue API",
    version="2.0.0",
    description="AI-powered Non Delivery Report Rescue Platform",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==========================================
# STARTUP
# ==========================================

@app.on_event("startup")
def startup():
    init_db()


# ==========================================
# REQUEST MODELS
# ==========================================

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


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def get_shipment_or_404(db, awb):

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


def get_conversation_or_404(db, conversation_id):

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

    return conversation


def add_timeline(db, awb, event_type, description):

    event = TimelineEvent(
        shipment_awb=awb,
        event_type=event_type,
        description=description,
    )

    db.add(event)

    return event


def conversation_response(db, conversation):

    messages = (
        db.query(Message)
        .filter(
            Message.conversation_id == conversation.id
        )
        .order_by(Message.created_at)
        .all()
    )

    shipment = (
        db.query(Shipment)
        .filter(
            Shipment.awb == conversation.shipment_awb
        )
        .first()
    )

    return {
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
        "messages": [
            {
                "id": m.id,
                "sender": m.sender,
                "text": m.text,
                "created_at": m.created_at,
            }
            for m in messages
        ],
        "created_at": conversation.created_at,
    }


# ==========================================
# HEALTH ENDPOINTS
# ==========================================

@app.get("/")
def root():

    return {
        "message": "Dellivery NDR Rescue API is running",
        "status": "healthy",
        "version": "2.0.0",
    }


@app.get("/health")
def health():

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected",
        }

    except Exception as e:

        raise HTTPException(
            status_code=503,
            detail=f"Database unavailable: {str(e)}",
        )


# ==========================================
# DASHBOARD
# ==========================================

@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db)):

    shipments = db.query(Shipment).all()

    total = len(shipments)

    rescued = sum(
        1 for s in shipments
        if s.outcome == "rescued"
    )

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
        round(rescued / total * 100, 2)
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


# ==========================================
# SHIPMENT ENDPOINTS
# ==========================================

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
            "updated_at": s.updated_at,
        }
        for s in shipments
    ]


@app.get("/api/shipments/{awb}")
def get_shipment(
    awb: str,
    db: Session = Depends(get_db),
):

    shipment = get_shipment_or_404(db, awb)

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
        "created_at": shipment.created_at,
        "updated_at": shipment.updated_at,
    }


@app.post("/api/shipments")
def create_shipment(
    data: ShipmentCreate,
    db: Session = Depends(get_db),
):

    try:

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
        db.flush()

        add_timeline(
            db,
            shipment.awb,
            "NDR_CREATED",
            "New shipment created",
        )

        db.commit()
        db.refresh(shipment)

        return {
            "success": True,
            "awb": shipment.awb,
            "id": shipment.id,
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception as e:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail=str(e),
        )


# ==========================================
# SHIPMENT TAKEOVER
# ==========================================

@app.post("/api/shipments/{awb}/takeover")
def shipment_takeover(
    awb: str,
    db: Session = Depends(get_db),
):

    shipment = get_shipment_or_404(db, awb)

    try:

        shipment.human_takeover = True
        shipment.updated_at = now()

        conversations = (
            db.query(Conversation)
            .filter(Conversation.shipment_awb == awb)
            .all()
        )

        for conversation in conversations:
            conversation.state = "human_takeover"
            conversation.updated_at = now()

        add_timeline(
            db,
            awb,
            "HUMAN_TAKEOVER",
            "Shipment assigned to a human operator",
        )

        db.commit()

        return {
            "success": True,
            "message": "Shipment assigned to human operator",
            "awb": awb,
            "human_takeover": True,
        }

    except Exception as e:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail=str(e),
        )


# ==========================================
# SHIPMENT REMINDER
# ==========================================

@app.post("/api/shipments/{awb}/reminder")
def send_reminder(
    awb: str,
    db: Session = Depends(get_db),
):

    shipment = get_shipment_or_404(db, awb)

    try:

        shipment.contacted = True
        shipment.updated_at = now()

        conversations = (
            db.query(Conversation)
            .filter(Conversation.shipment_awb == awb)
            .all()
        )

        reminder_text = (
            f"Hello {shipment.customer_name}, "
            "this is a reminder about your pending delivery. "
            "Please confirm a suitable delivery time."
        )

        for conversation in conversations:

            db.add(
                Message(
                    conversation_id=conversation.id,
                    sender="assistant",
                    text=reminder_text,
                )
            )

        add_timeline(
            db,
            awb,
            "REMINDER_SENT",
            "Delivery reminder recorded",
        )

        db.commit()

        return {
            "success": True,
            "message": "Reminder recorded successfully",
            "awb": awb,
            "contacted": True,
        }

    except Exception as e:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail=str(e),
        )


# ==========================================
# CONVERSATION ENDPOINTS
# ==========================================

@app.get("/api/conversations")
def get_conversations(db: Session = Depends(get_db)):

    conversations = (
        db.query(Conversation)
        .order_by(desc(Conversation.created_at))
        .all()
    )

    return [
        conversation_response(db, conversation)
        for conversation in conversations
    ]


@app.get("/api/conversations/{conversation_id}")
def get_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
):

    conversation = get_conversation_or_404(
        db,
        conversation_id,
    )

    return conversation_response(db, conversation)


# ==========================================
# START CONVERSATION BY AWB
# ==========================================

@app.post("/api/conversations/{awb}/start")
def start_conversation_by_awb(
    awb: str,
    db: Session = Depends(get_db),
):

    shipment = get_shipment_or_404(db, awb)

    try:

        conversation = (
            db.query(Conversation)
            .filter(
                Conversation.shipment_awb == awb,
                Conversation.active == True,
            )
            .order_by(desc(Conversation.created_at))
            .first()
        )

        created = False

        if not conversation:

            conversation = Conversation(
                shipment_awb=awb,
                language=shipment.language,
                state="awaiting_choice",
                active=True,
            )

            db.add(conversation)
            db.flush()

            created = True

            db.add(
                Message(
                    conversation_id=conversation.id,
                    sender="assistant",
                    text=(
                        f"Hello {shipment.customer_name}! "
                        "We noticed a delivery issue with your order. "
                        "Would you like to schedule another delivery attempt?"
                    ),
                )
            )

            add_timeline(
                db,
                awb,
                "CONVERSATION_STARTED",
                "Customer rescue conversation started",
            )

        db.commit()
        db.refresh(conversation)

        return {
            "success": True,
            "created": created,
            "conversation": conversation_response(
                db,
                conversation,
            ),
        }

    except Exception as e:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail=str(e),
        )


# ==========================================
# SEND MESSAGE
# ==========================================

@app.post("/api/conversations/{conversation_id}/messages")
def send_message(
    conversation_id: int,
    data: MessageRequest,
    db: Session = Depends(get_db),
):

    conversation = get_conversation_or_404(
        db,
        conversation_id,
    )

    if not data.text.strip():
        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty",
        )

    try:

        message = Message(
            conversation_id=conversation_id,
            sender=data.sender,
            text=data.text.strip(),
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

    except Exception as e:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail=str(e),
        )


# ==========================================
# CONVERSATION HUMAN TAKEOVER
# ==========================================

@app.post("/api/conversations/{conversation_id}/takeover")
def human_takeover(
    conversation_id: int,
    db: Session = Depends(get_db),
):

    conversation = get_conversation_or_404(
        db,
        conversation_id,
    )

    try:

        conversation.state = "human_takeover"
        conversation.active = True
        conversation.updated_at = now()

        shipment = (
            db.query(Shipment)
            .filter(
                Shipment.awb == conversation.shipment_awb
            )
            .first()
        )

        if shipment:
            shipment.human_takeover = True
            shipment.updated_at = now()

        db.add(
            Message(
                conversation_id=conversation_id,
                sender="assistant",
                text=(
                    "A human support agent has taken over "
                    "this conversation."
                ),
            )
        )

        add_timeline(
            db,
            conversation.shipment_awb,
            "HUMAN_TAKEOVER",
            "Conversation assigned to human support",
        )

        db.commit()

        return {
            "success": True,
            "message": "Human takeover activated",
            "conversation_id": conversation_id,
            "state": conversation.state,
        }

    except Exception as e:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail=str(e),
        )


# ==========================================
# TIMELINE
# ==========================================

@app.get("/api/shipments/{awb}/timeline")
def get_timeline(
    awb: str,
    db: Session = Depends(get_db),
):

    get_shipment_or_404(db, awb)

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


# ==========================================
# AI PREDICTION
# ==========================================

@app.post("/api/ai/predict")
def ai_predict(
    awb: str,
    db: Session = Depends(get_db),
):

    shipment = get_shipment_or_404(db, awb)

    if shipment.reason == "wrong_address":

        recommendation = (
            "Confirm the correct delivery address"
        )

    elif shipment.reason == "unreachable":

        recommendation = (
            "Contact customer through WhatsApp"
        )

    else:

        recommendation = (
            "Schedule another delivery attempt"
        )

    return {
        "awb": awb,
        "reason": shipment.reason,
        "attempts": shipment.attempts,
        "recommendation": recommendation,
        "confidence": 0.90,
    }


# ==========================================
# SYNC DATA
# ==========================================

@app.post("/api/sync")
def sync_data(db: Session = Depends(get_db)):

    try:

        shipments_count = db.query(Shipment).count()
        conversations_count = db.query(Conversation).count()
        messages_count = db.query(Message).count()
        timeline_count = db.query(TimelineEvent).count()

        return {
            "success": True,
            "message": "Database data synchronized",
            "shipments": shipments_count,
            "conversations": conversations_count,
            "messages": messages_count,
            "timeline_events": timeline_count,
            "synced_at": now(),
        }

    except Exception as e:

        raise HTTPException(
            status_code=500,
            detail=str(e),
        )


# ==========================================
# DEMO DATA
# ==========================================

DEMO_SHIPMENTS = [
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


# ==========================================
# DEMO SEED ENDPOINT
# ==========================================

@app.post("/api/demo/seed")
def demo_seed(db: Session = Depends(get_db)):

    shipments_created = 0
    conversations_created = 0
    messages_created = 0
    timeline_created = 0

    try:

        for item in DEMO_SHIPMENTS:

            # Find or create shipment
            shipment = (
                db.query(Shipment)
                .filter(Shipment.awb == item["awb"])
                .first()
            )

            if not shipment:

                shipment = Shipment(**item)

                db.add(shipment)
                db.flush()

                shipments_created += 1

            # Find or create conversation
            conversation = (
                db.query(Conversation)
                .filter(
                    Conversation.shipment_awb == item["awb"]
                )
                .order_by(desc(Conversation.created_at))
                .first()
            )

            if not conversation:

                conversation = Conversation(
                    shipment_awb=item["awb"],
                    language=item["language"],
                    state="awaiting_choice",
                    active=True,
                )

                db.add(conversation)
                db.flush()

                conversations_created += 1

            # Add sample messages only when none exist
            existing_messages = (
                db.query(Message)
                .filter(
                    Message.conversation_id == conversation.id
                )
                .count()
            )

            if existing_messages == 0:

                messages = [
                    Message(
                        conversation_id=conversation.id,
                        sender="assistant",
                        text=(
                            f"Hello {item['customer_name']}! "
                            "We noticed a delivery issue with your order. "
                            "Would you like to schedule another delivery attempt?"
                        ),
                    ),
                    Message(
                        conversation_id=conversation.id,
                        sender="customer",
                        text=(
                            "Yes, please help me with my delivery."
                        ),
                    ),
                ]

                db.add_all(messages)
                messages_created += len(messages)

            # Add initial timeline event only once
            existing_event = (
                db.query(TimelineEvent)
                .filter(
                    TimelineEvent.shipment_awb == item["awb"],
                    TimelineEvent.event_type == "NDR_CREATED",
                )
                .first()
            )

            if not existing_event:

                db.add(
                    TimelineEvent(
                        shipment_awb=item["awb"],
                        event_type="NDR_CREATED",
                        description=(
                            f"Delivery issue registered for "
                            f"{item['customer_name']}."
                        ),
                    )
                )

                timeline_created += 1

        db.commit()

        return {
            "success": True,
            "message": "Demo data seeded successfully",
            "shipments_created": shipments_created,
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

        print(
            "DEMO SEED ERROR:",
            repr(e),
        )

        raise HTTPException(
            status_code=500,
            detail=f"Demo seed failed: {str(e)}",
        )
