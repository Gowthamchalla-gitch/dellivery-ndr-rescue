import re

PHONE = re.compile(r'(?<!\d)(?:\+?91[-\s]?)?[6-9]\d{9}(?!\d)')
EMAIL = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b')
def mask_pii(value: str) -> str:
    value = PHONE.sub("[PHONE]", value or "")
    return EMAIL.sub("[EMAIL]", value)
