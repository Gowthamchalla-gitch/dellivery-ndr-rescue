import argparse, json, csv, asyncio
from pathlib import Path
from .db import SessionLocal, init_db, Shipment, Conversation
from .tms import TMSClient
from .agent import start_conversation, handle_message

def load_rows(path):
    p=Path(path)
    if p.suffix.lower()==".csv":
        with p.open(encoding="utf-8-sig",newline="") as f: return list(csv.DictReader(f))
    raw=p.read_text(encoding="utf-8")
    try:
        obj=json.loads(raw)
        return obj if isinstance(obj,list) else obj.get("conversations",obj.get("data",[]))
    except json.JSONDecodeError: return [json.loads(line) for line in raw.splitlines() if line.strip()]

async def run(path):
    init_db(); rows=load_rows(path); db=SessionLocal(); tms=TMSClient(); labeled=0; correct=0
    try:
        for row in rows:
            awb=str(row.get("awb") or f"EVAL-{labeled+1}")
            s=db.query(Shipment).filter_by(awb=awb).first() or Shipment(awb=awb)
            s.language=row.get("language","English"); s.reason=row.get("reason_code",row.get("reason","unreachable")); db.add(s); db.commit()
            conv,_=await start_conversation(db,s,tms)
            msgs=row.get("messages",row.get("conversation",[]))
            if isinstance(msgs,str): msgs=[{"text":x} for x in msgs.split("|")]
            for m in msgs:
                txt=m if isinstance(m,str) else m.get("text",m.get("message",""))
                if txt: await handle_message(db,conv,txt,tms)
            expected=row.get("expected_outcome")
            if expected:
                labeled+=1
                if s.outcome==expected: correct+=1
        print(json.dumps({"conversations":len(rows),"labeled":labeled,"correct":correct,"outcome_accuracy":round(correct/labeled,4) if labeled else None},indent=2))
    finally: await tms.close(); db.close()

if __name__=="__main__":
    ap=argparse.ArgumentParser(); ap.add_argument("--input",required=True); args=ap.parse_args(); asyncio.run(run(args.input))
