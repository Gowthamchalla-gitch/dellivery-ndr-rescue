
from fastapi import FastAPI, Depends, HTTPException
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
    now
)
from .tms import TMSClient
from .agent import start_conversation, handle_message, TEMPLATES


app = FastAPI(title=settings.app_name, version="1.0.0")


# =====================================================
# CORS CONFIGURATION - FIXED
# =====================================================

configured_origins = [
    x.strip()
    for x in settings.cors_origins.split(",")
    if x.strip()
]

local_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

allowed_origins = list(set(configured_origins + local_origins))

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=r"https?://.*",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    init_db()


# =====================================================
# REQUEST MODELS
# =====================================================

class MessageIn(BaseModel):
    text: str


class EvalStart(BaseModel):
    awb: str
    tms_api_key: str


class EvalMessage(BaseModel):
    text: str


class TenantSync(BaseModel):
    status: str = "open"


# =====================================================
# HELPERS
# =====================================================

def shipment_dict(s):
    return {
        "awb": s.awb,
        "customer": s.customer_name,
        "city": s.city,
        "pincode": s.pincode,
        "reason": s.reason,
        "language": s.language,
        "status": s.status,
        "outcome": s.outcome,
        "contacted": s.contacted,
        "rescued": s.rescued,
        "human_takeover": s.human_takeover,
        "created_at": s.created_at.isoformat() if s.created_at else None
    }


def get_tms():
    return TMSClient()


# =====================================================
# HEALTH CHECK
# =====================================================

@app.get("/health")
def health():
    return {
        "status": "ok",
        "app": settings.app_name
    }


# =====================================================
# DEMO DATA
# =====================================================

@app.post("/api/demo/seed")
def seed_demo_data(db: Session = Depends(get_db)):

    existing = db.query(Shipment).count()

    if existing > 0:
        return {
            "created": 0,
            "message": f"{existing} shipments already exist."
        }

    demo_shipments = [
        Shipment(
            awb="DEMO10001",
            customer_name="Rahul Sharma",
            city="Hyderabad",
            pincode="500001",
            reason="customer_unavailable",
            language="English",
            status="open",
            outcome="pending"
        ),
        Shipment(
            awb="DEMO10002",
            customer_name="Priya Reddy",
            city="Bengaluru",
            pincode="560001",
            reason="unreachable",
            language="Hinglish",
            status="open",
            outcome="pending"
        ),
        Shipment(
            awb="DEMO10003",
            customer_name="Arun Kumar",
            city="Chennai",
            pincode="600001",
            reason="wrong_address",
            language="Tamil",
            status="open",
            outcome="pending"
        ),
        Shipment(
            awb="DEMO10004",
            customer_name="Sneha Patel",
            city="Mumbai",
            pincode="400001",
            reason="customer_unavailable",
            language="Hindi",
            status="open",
            outcome="pending"
        ),
        Shipment(
            awb="DEMO10005",
            customer_name="Kiran Rao",
            city="Vijayawada",
            pincode="520001",
            reason="unreachable",
            language="English",
            status="open",
            outcome="pending"
        )
    ]

    db.add_all(demo_shipments)
    db.commit()

    return {
        "created": len(demo_shipments),
        "message": "5 demo shipments created successfully."
    }


# =====================================================
# TMS SYNCHRONIZATION
# =====================================================

@app.post("/api/sync")
async def sync_tms(status: str = "open", db: Session = Depends(get_db)):

    tms = get_tms()

    try:
        rows = await tms.all_ndrs(status=status)
        count = 0

        for row in rows:

            awb = (
                row.get("awb")
                or row.get("tracking_number")
                or row.get("shipment_awb")
            )

            if not awb:
                continue

            s = db.query(Shipment).filter_by(awb=str(awb)).first()

            if not s:
                s = Shipment(awb=str(awb))
                db.add(s)

            s.customer_name = (
                row.get("customer_name")
                or row.get("customer")
                or s.customer_name
            )

            s.city = row.get("city") or s.city
            s.pincode = str(row.get("pincode") or s.pincode)
            s.reason = row.get("reason_code") or row.get("reason") or s.reason
            s.language = row.get("language") or s.language
            s.status = "open"

            db.commit()
            count += 1

            db.add(
                TimelineEvent(
                    shipment_awb=s.awb,
                    event_type="ndr_synced",
                    description="NDR event synchronized from TMS"
                )
            )
            db.commit()

        return {
            "synced": count,
            "message": "TMS sync completed"
        }

    finally:
        await tms.close()


# =====================================================
# DASHBOARD
# =====================================================

@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db)):

    all_s = db.query(Shipment).all()

    total = len(all_s)
    rescued = sum(1 for s in all_s if s.rescued)
    contacted = sum(1 for s in all_s if s.contacted)
    resolved = sum(
        1 for s in all_s
        if s.outcome not in ("pending", "")
    )

    return {
        "total_shipments": total,
        "rescued": rescued,
        "pending": sum(1 for s in all_s if s.outcome == "pending"),
        "rto": sum(1 for s in all_s if s.outcome == "rto_confirmed"),
        "contacted": contacted,
        "resolved": resolved,
        "rescue_rate": round(rescued / total * 100, 1) if total else 0,
        "time_to_resolve_minutes": 0
    }


# =====================================================
# SHIPMENTS
# =====================================================

@app.get("/api/shipments")
def shipments(
    status: str | None = None,
    reason: str | None = None,
    q: str | None = None,
    db: Session = Depends(get_db)
):

    query = db.query(Shipment)

    if status:
        query = query.filter(Shipment.status == status)

    if reason:
        query = query.filter(Shipment.reason == reason)

    if q:
        query = query.filter(Shipment.awb.ilike(f"%{q}%"))

    return [
        shipment_dict(s)
        for s in query.order_by(
            desc(Shipment.created_at)
        ).limit(500).all()
    ]


@app.get("/api/shipments/{awb}")
def shipment_detail(awb: str, db: Session = Depends(get_db)):

    s = db.query(Shipment).filter_by(awb=awb).first()

    if not s:
        raise HTTPException(404, "Shipment not found")

    events = (
        db.query(TimelineEvent)
        .filter_by(shipment_awb=awb)
        .order_by(TimelineEvent.created_at)
        .all()
    )

    return {
        "shipment": shipment_dict(s),
        "timeline": [
            {
                "type": e.event_type,
                "description": e.description,
                "at": e.created_at.isoformat()
            }
            for e in events
        ]
    }


# =====================================================
# START CONVERSATION
# =====================================================

@app.post("/api/conversations/{awb}/start")
async def start(awb: str, db: Session = Depends(get_db)):

    s = db.query(Shipment).filter_by(awb=awb).first()

    if not s:
        raise HTTPException(404, "Shipment not found")

    tms = get_tms()

    try:
        conv, msgs = await start_conversation(db, s, tms)

        return {
            "conversation_id": conv.id,
            "messages": [
                {"text": m.text}
                for m in msgs
            ]
        }

    finally:
        await tms.close()


# =====================================================
# CONVERSATION LIST
# =====================================================

@app.get("/api/conversations")
def conversations(db: Session = Depends(get_db)):

    rows = (
        db.query(Conversation)
        .order_by(desc(Conversation.created_at))
        .all()
    )

    return [
        {
            "id": c.id,
            "awb": c.shipment_awb,
            "language": c.language,
            "active": c.active,
            "state": c.state,
            "messages": db.query(Message)
                .filter_by(conversation_id=c.id)
                .count()
        }
        for c in rows
    ]


# =====================================================
# CONVERSATION DETAILS
# =====================================================

@app.get("/api/conversations/{conversation_id}")
def conversation_detail(
    conversation_id: int,
    db: Session = Depends(get_db)
):

    c = db.query(Conversation).filter_by(
        id=conversation_id
    ).first()

    if not c:
        raise HTTPException(404, "Conversation not found")

    msgs = (
        db.query(Message)
        .filter_by(conversation_id=c.id)
        .order_by(Message.created_at)
        .all()
    )

    return {
        "id": c.id,
        "awb": c.shipment_awb,
        "language": c.language,
        "active": c.active,
        "messages": [
            {
                "sender": m.sender,
                "text": m.text,
                "at": m.created_at.isoformat()
            }
            for m in msgs
        ]
    }


# =====================================================
# SEND MESSAGE
# =====================================================

@app.post("/api/conversations/{conversation_id}/messages")
async def message(
    conversation_id: int,
    body: MessageIn,
    db: Session = Depends(get_db)
):

    if not body.text.strip():
        raise HTTPException(400, "Message cannot be empty")

    c = db.query(Conversation).filter_by(
        id=conversation_id
    ).first()

    if not c:
        raise HTTPException(404, "Conversation not found")

    tms = get_tms()

    try:
        replies = await handle_message(
            db,
            c,
            body.text,
            tms
        )

        return {
            "messages": [
                {"text": x}
                for x in replies
            ]
        }

    finally:
        await tms.close()


# =====================================================
# HUMAN TAKEOVER
# =====================================================

@app.post("/api/shipments/{awb}/takeover")
def takeover(awb: str, db: Session = Depends(get_db)):

    s = db.query(Shipment).filter_by(awb=awb).first()

    if not s:
        raise HTTPException(404, "Shipment not found")

    s.human_takeover = True
    db.commit()

    db.add(
        TimelineEvent(
            shipment_awb=awb,
            event_type="human_takeover",
            description="Operations agent took over conversation"
        )
    )

    db.commit()

    return {
        "ok": True,
        "human_takeover": True
    }


# =====================================================
# REMINDERS
# =====================================================

@app.post("/api/reminders/run")
def reminders(db: Session = Depends(get_db)):

    cutoff = now() - timedelta(
        minutes=settings.reminder_delay_minutes
    )

    rows = db.query(Conversation).filter(
        Conversation.active == True,
        Conversation.reminder_sent == False,
        Conversation.last_customer_at < cutoff
    ).all()

    sent = []

    for c in rows:

        lang = (
            c.language
            if c.language in TEMPLATES
            else "English"
        )

        db.add(
            Message(
                conversation_id=c.id,
                sender="agent",
                text=TEMPLATES[lang]["reminder"]
            )
        )

        c.reminder_sent = True
        db.commit()

        sent.append(c.id)

        db.add(
            TimelineEvent(
                shipment_awb=c.shipment_awb,
                event_type="reminder_sent",
                description="One delivery recovery reminder sent"
            )
        )

        db.commit()

    return {
        "reminders_sent": len(sent),
        "conversation_ids": sent
    }


# =====================================================
# EVALUATION ENDPOINTS
# =====================================================

if settings.enable_eval_endpoints:

    @app.post("/api/eval/conversations")
    async def eval_start(
        body: EvalStart,
        db: Session = Depends(get_db)
    ):

        tms = TMSClient(body.tms_api_key)

        try:
            data = await tms.shipment(body.awb)
            ndr = data.get("ndr", data)

            s = db.query(Shipment).filter_by(
                awb=body.awb
            ).first()

            if not s:
                s = Shipment(awb=body.awb)
                db.add(s)

            s.customer_name = (
                ndr.get("customer_name")
                or data.get("customer_name")
                or "Customer"
            )

            s.city = (
                ndr.get("city")
                or data.get("city")
                or ""
            )

            s.pincode = str(
                ndr.get("pincode")
                or data.get("pincode")
                or ""
            )

            s.reason = (
                ndr.get("reason_code")
                or ndr.get("reason")
                or data.get("reason_code")
                or "unreachable"
            )

            s.language = (
                ndr.get("language")
                or data.get("language")
                or "English"
            )

            db.commit()

            conv, msgs = await start_conversation(
                db, s, tms
            )

            conv.tms_api_key = body.tms_api_key
            db.commit()

            return {
                "conversation_id": conv.id,
                "messages": [
                    {"text": m.text}
                    for m in msgs
                ]
            }

        finally:
            await tms.close()


    @app.post("/api/eval/conversations/{conversation_id}/messages")
    async def eval_message(
        conversation_id: int,
        body: EvalMessage,
        db: Session = Depends(get_db)
    ):

        c = db.query(Conversation).filter_by(
            id=conversation_id
        ).first()

        if not c:
            raise HTTPException(404, "Conversation not found")

        tms = TMSClient(c.tms_api_key or None)

        try:
            replies = await handle_message(
                db,
                c,
                body.text,
                tms
            )

            return {
                "messages": [
                    {"text": x}
                    for x in replies
                ]
            }

        finally:
            await tms.close()
