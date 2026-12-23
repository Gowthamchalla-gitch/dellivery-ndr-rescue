import re, hashlib, json
from datetime import date, timedelta
from sqlalchemy.orm import Session
from .db import Shipment, Conversation, Message, TimelineEvent, WriteRecord, now
from .tms import TMSClient

TEMPLATES = {
 "English": {
  "start": "Hello {name}, we couldn't complete delivery of shipment {awb} because: {reason}. Would you like to schedule another attempt, correct your address, or speak with our team?",
  "slot": "Please choose a delivery date (within the next 3 days) and a slot: morning, afternoon, or evening.",
  "address": "Please share your corrected address, landmark and 6-digit PIN code.",
  "prepaid": "Would you like to switch this shipment to prepaid? I can request the change; payment terms remain those shown by the seller.",
  "thanks": "Thank you. I've recorded your request and updated the delivery team. We'll share the confirmed status here.",
  "refuse": "Thank you for letting us know. I've closed this delivery recovery conversation and notified the operations team.",
  "abuse": "I’m here to help with your delivery. I’ll close this chat now; our support team can assist through the usual channel.",
  "reminder": "Just checking in about your delivery. Reply with reschedule, address, prepaid, or STOP.",
  "stop": "You are opted out of delivery recovery messages. We won't send further reminders.",
 },
 "Hindi": {
  "start": "नमस्ते {name}, {reason} के कारण {awb} की डिलीवरी नहीं हो सकी। क्या आप दोबारा डिलीवरी का समय तय करना, पता सुधारना या टीम से बात करना चाहेंगे?",
  "slot": "कृपया अगले 3 दिनों में तारीख और समय चुनें: morning, afternoon या evening।",
  "address": "कृपया सही पता, लैंडमार्क और 6 अंकों का पिन कोड भेजें।",
  "prepaid": "क्या आप इस ऑर्डर को प्रीपेड करना चाहेंगे? भुगतान की शर्तें विक्रेता के अनुसार रहेंगी।",
  "thanks": "धन्यवाद। आपका अनुरोध दर्ज करके डिलीवरी टीम को भेज दिया गया है।",
  "refuse": "बताने के लिए धन्यवाद। हमने यह बातचीत बंद कर दी है।",
  "abuse": "मैं डिलीवरी में मदद के लिए हूँ। बातचीत बंद कर रहा हूँ; सहायता टीम से संपर्क कर सकते हैं।",
  "reminder": "डिलीवरी के बारे में याद दिला रहे हैं। reschedule, address, prepaid या STOP लिखें।",
  "stop": "आपको डिलीवरी रिकवरी संदेशों से बाहर कर दिया गया है।",
 },
 "Hinglish": {
  "start": "Hi {name}, {reason} ki wajah se shipment {awb} deliver nahi ho paya. Kya aap reschedule, address correct, ya support team se baat karna chahenge?",
  "slot": "Next 3 days mein date aur slot bhejein: morning, afternoon, evening.",
  "address": "Correct address, landmark aur 6-digit pincode bhej dijiye.",
  "prepaid": "Kya aap is order ko prepaid karna chahenge? Payment terms seller ke hisaab se rahenge.",
  "thanks": "Thank you! Request record karke delivery team ko update kar diya hai.",
  "refuse": "Theek hai. Recovery conversation close kar di hai.",
  "abuse": "Main delivery mein help ke liye hoon. Chat close kar raha hoon; support team help karegi.",
  "reminder": "Delivery ke liye reminder: reschedule, address, prepaid ya STOP reply karein.",
  "stop": "Aap opt out ho gaye hain. Ab recovery reminders nahi bheje jayenge.",
 },
 "Tamil": {
  "start": "வணக்கம் {name}, {reason} காரணமாக {awb} விநியோகம் முடியவில்லை. மீண்டும் நேரம் தேர்வு செய்யவா, முகவரியைத் திருத்தவா அல்லது உதவிக் குழுவுடன் பேசவா?",
  "slot": "அடுத்த 3 நாட்களுக்குள் தேதியையும் morning, afternoon அல்லது evening நேரத்தையும் தெரிவிக்கவும்.",
  "address": "சரியான முகவரி, அடையாளக் குறி மற்றும் 6 இலக்க அஞ்சல் குறியீட்டை அனுப்பவும்.",
  "prepaid": "இந்த ஆர்டரை prepaid ஆக மாற்ற விரும்புகிறீர்களா? விற்பனையாளரின் கட்டண விதிகள் பொருந்தும்.",
  "thanks": "நன்றி. உங்கள் கோரிக்கை பதிவு செய்யப்பட்டு விநியோகக் குழுவுக்கு அனுப்பப்பட்டது.",
  "refuse": "தெரிவித்ததற்கு நன்றி. இந்த உரையாடலை முடித்துள்ளோம்.",
  "abuse": "விநியோக உதவிக்காக நான் இருக்கிறேன். இந்த உரையாடலை முடிக்கிறேன்; உதவிக் குழுவை அணுகலாம்.",
  "reminder": "விநியோகம் குறித்து நினைவூட்டல். reschedule, address, prepaid அல்லது STOP என பதிலளிக்கவும்.",
  "stop": "நீங்கள் விலகியுள்ளீர்கள். இனி மீட்பு நினைவூட்டல்கள் அனுப்பப்படாது.",
 }
}
def lang_key(language):
    x=(language or "English").lower()
    if "tamil" in x or "தமிழ்" in x: return "Tamil"
    if "hindi" in x or "हिंदी" in x: return "Hindi"
    if "hinglish" in x: return "Hinglish"
    return "English"
def reason_text(reason):
    return {"unreachable":"customer was unreachable","customer_unavailable":"customer was unavailable",
            "wrong_address":"the address may be incorrect","not_ordered":"the order was not recognized",
            "refused":"delivery was refused"}.get(str(reason).lower(), str(reason).replace("_"," "))
def add_message(db, conv, sender, text):
    db.add(Message(conversation_id=conv.id, sender=sender, text=text)); db.commit()
def timeline(db, awb, typ, desc):
    db.add(TimelineEvent(shipment_awb=awb,event_type=typ,description=desc)); db.commit()
def parse_address(text):
    pin = re.search(r'(?<!\d)(\d{6})(?!\d)', text)
    return pin.group(1) if pin else None
def make_key(awb, action, payload):
    raw=json.dumps([awb,action,payload],sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()

async def start_conversation(db: Session, shipment: Shipment, tms: TMSClient):
    conv = db.query(Conversation).filter_by(shipment_awb=shipment.awb, active=True).first()
    if conv: return conv, db.query(Message).filter_by(conversation_id=conv.id).all()
    conv=Conversation(shipment_awb=shipment.awb, language=lang_key(shipment.language))
    db.add(conv); db.commit(); db.refresh(conv)
    reason_key=str(shipment.reason).lower()
    reason_prompts = {
        "wrong_address": "Please confirm your correct delivery address, landmark and PIN code, or choose reschedule.",
        "not_ordered": "If you did not place this order, please tell us and we will stop recovery and notify the seller. If you recognize it, choose reschedule or speak to support.",
        "refused": "Would you like to try delivery again, or should we close this request?",
        "unreachable": "Please tell us a convenient time for another delivery attempt, or choose address correction or support.",
        "customer_unavailable": "Please share a convenient date and delivery slot, or choose another available option."
    }
    msg=TEMPLATES[conv.language]["start"].format(name=shipment.customer_name,awb=shipment.awb,reason=reason_text(shipment.reason))
    if conv.language == "English" and reason_key in reason_prompts:
        msg += " " + reason_prompts[reason_key]
    add_message(db,conv,"agent",msg)
    shipment.contacted=True; db.commit()
    timeline(db,shipment.awb,"conversation_started","Recovery conversation started")
    return conv, db.query(Message).filter_by(conversation_id=conv.id).all()

async def handle_message(db: Session, conv: Conversation, text: str, tms: TMSClient):
    shipment=db.query(Shipment).filter_by(awb=conv.shipment_awb).first()
    if not shipment: return []
    if not conv.active or conv.opted_out: return []
    add_message(db,conv,"customer",text); conv.last_customer_at=now(); db.commit()
    lang=lang_key(conv.language); t=TEMPLATES[lang]; low=text.lower().strip()
    if low in ("stop","unsubscribe","बंद","நிறுத்து"):
        conv.opted_out=True; conv.active=False; db.commit()
        await safe_write(db,tms,shipment.awb,"opt-out",{},make_key(shipment.awb,"opt-out",{"conversation":conv.id}))
        reply=t["stop"]; add_message(db,conv,"agent",reply); timeline(db,shipment.awb,"opt_out","Customer opted out"); return [reply]
    if any(w in low for w in ["abuse","idiot","stupid","fraud","चोर","முட்டாள்"]):
        conv.active=False; conv.state="closed"; db.commit()
        reply=t["abuse"]; add_message(db,conv,"agent",reply); timeline(db,shipment.awb,"conversation_closed","Abusive/off-topic content; human support available"); return [reply]
    if any(w in low for w in ["no","cancel","not want","don't want","dont want","refuse","नहीं","வேண்டாம்"]):
        conv.active=False; conv.state="closed"; shipment.outcome="refused"; shipment.status="closed"; db.commit()
        reply=t["refuse"]; add_message(db,conv,"agent",reply); timeline(db,shipment.awb,"refusal","Customer declined another delivery attempt"); return [reply]
    if conv.state in ("awaiting_choice","awaiting_details"):
        if any(w in low for w in ["reschedule","reattempt","again","slot","delivery","morning","afternoon","evening","कल","நாளை"]):
            conv.state="awaiting_slot"; db.commit()
            reply=t["slot"]; add_message(db,conv,"agent",reply); return [reply]
        if any(w in low for w in ["address","wrong","pincode","pin","पता","முகவரி"]):
            conv.state="awaiting_address"; db.commit()
            reply=t["address"]; add_message(db,conv,"agent",reply); return [reply]
        if any(w in low for w in ["prepaid","pay online","online payment","प्रीपेड"]):
            conv.state="awaiting_prepaid"; db.commit()
            reply=t["prepaid"]; add_message(db,conv,"agent",reply); return [reply]
        # Ambiguous response: clarify, never guess an action.
        reply="Please reply with reschedule, address, prepaid, or STOP." if lang=="English" else t["slot"]
        add_message(db,conv,"agent",reply); return [reply]
    if conv.state=="awaiting_slot":
        date_match=re.search(r'\b(20\d{2}-\d{2}-\d{2})\b',text)
        slot=next((s for s in ["morning","afternoon","evening"] if s in low),None)
        if not date_match or not slot:
            reply=t["slot"]; add_message(db,conv,"agent",reply); return [reply]
        from datetime import datetime
        chosen=datetime.strptime(date_match.group(1),"%Y-%m-%d").date()
        if chosen<date.today() or chosen>date.today()+timedelta(days=3) or chosen.weekday()==6:
            reply="Please choose a date from today to 3 days ahead, excluding Sunday." if lang=="English" else t["slot"]
            add_message(db,conv,"agent",reply); return [reply]
        payload={"date":chosen.isoformat(),"slot":slot,"note":"Customer-confirmed via NDR Rescue"}
        await safe_write(db,tms,shipment.awb,"reattempt",payload,make_key(shipment.awb,"reattempt",payload))
        shipment.outcome="reattempt_scheduled"; shipment.status="closed"; shipment.rescued=True; conv.active=False; conv.state="closed"; db.commit()
        timeline(db,shipment.awb,"reattempt_scheduled",f"Customer confirmed {chosen.isoformat()} {slot}")
        reply=t["thanks"]; add_message(db,conv,"agent",reply); return [reply]
    if conv.state=="awaiting_address":
        pin=parse_address(text)
        if not pin:
            reply=t["address"]; add_message(db,conv,"agent",reply); return [reply]
        service=await tms.pincode(pin)
        if not service.get("serviceable",service.get("is_serviceable",False)):
            reply="That PIN code is not serviceable. Please share another PIN code or choose reschedule." if lang=="English" else t["address"]
            add_message(db,conv,"agent",reply); return [reply]
        # Keep the full address only for the TMS write; it is not copied into logs.
        payload={"line1":text[:300],"landmark":"","city":shipment.city,"pincode":pin}
        await safe_write(db,tms,shipment.awb,"address",payload,make_key(shipment.awb,"address",payload))
        shipment.pincode=pin; shipment.outcome="address_updated"; shipment.status="open"; shipment.rescued=True; conv.active=False; conv.state="closed"; db.commit()
        timeline(db,shipment.awb,"address_updated",f"Address corrected; PIN {pin[:2]}****")
        reply=t["thanks"]; add_message(db,conv,"agent",reply); return [reply]
    if conv.state=="awaiting_prepaid":
        payload={"mode":"prepaid"}
        await safe_write(db,tms,shipment.awb,"payment-mode",payload,make_key(shipment.awb,"payment-mode",payload))
        shipment.outcome="prepaid_requested"; shipment.status="closed"; shipment.rescued=True; conv.active=False; conv.state="closed"; db.commit()
        timeline(db,shipment.awb,"payment_mode_updated","Customer requested prepaid mode")
        reply=t["thanks"]; add_message(db,conv,"agent",reply); return [reply]
    reply=t["thanks"]; add_message(db,conv,"agent",reply); return [reply]

async def safe_write(db, tms, awb, action, payload, key):
    rec=db.query(WriteRecord).filter_by(idempotency_key=key).first()
    if rec and rec.status=="succeeded": return
    if not rec:
        rec=WriteRecord(idempotency_key=key,shipment_awb=awb,action=action,payload=json.dumps(payload),status="pending")
        db.add(rec); db.commit()
    # Same key on every retry, including ambiguous lost responses.
    await tms.write(awb,action,payload,key)
    rec.status="succeeded"; db.commit()
