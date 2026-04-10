from groq import Groq
import os
import re
import json
from datetime import datetime
from typing import Dict, Any, Optional
from dotenv import load_dotenv

load_dotenv()

groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))

KNOWN_MDR_IVDR_REFERENCES = [
    "REGULATION (EU) 2017/745",
    "EU 2017/745",
    "MDR 2017/745",
    "REGULATION (EU) 2017/746",
    "EU 2017/746",
    "IVDR 2017/746",
]

KNOWN_CERTIFICATE_TYPES = [
    "EU Quality Management System Certificate",
    "EU Technical Documentation Assessment Certificate",
    "EU Type-Examination Certificate",
    "EU Quality Assurance Certificate",
    "EC Certificate",
    "CE Certificate",
]

KNOWN_NOTIFIED_BODIES = [
    {"number": "0123", "name": "TÜV SÜD"},
    {"number": "2797", "name": "BSI Group"},
    {"number": "0344", "name": "DEKRA"},
]


# =========================================================
# 1. UTILS
# =========================================================
def normalize_text(text: str) -> str:
    if not text:
        return ""

    text = text.replace("\xa0", " ")
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    lines = [line for line in lines if line]

    return "\n".join(lines)


def extract_first_match(pattern: str, text: str, flags=0) -> Optional[str]:
    match = re.search(pattern, text, flags)
    if match:
        return match.group(1).strip()
    return None


def parse_date(date_str: Optional[str]) -> Optional[datetime]:
    if not date_str:
        return None

    formats = [
        "%d %B %Y",
        "%d %b %Y",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%Y-%m-%d",
    ]

    for fmt in formats:
        try:
            return datetime.strptime(date_str.strip(), fmt)
        except Exception:
            continue

    return None


def safe_parse_json(text: str) -> Optional[dict]:
    if not text:
        return None

    text = text.strip()
    text = re.sub(r"^```json\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^```", "", text)
    text = re.sub(r"```$", "", text)

    try:
        return json.loads(text)
    except Exception:
        return None


# =========================================================
# 2. EXTRACTION
# =========================================================
def extract_regulation_reference(text: str) -> Optional[str]:
    upper_text = text.upper()
    for ref in KNOWN_MDR_IVDR_REFERENCES:
        if ref in upper_text:
            return ref
    return None


def extract_certificate_number(text: str) -> Optional[str]:
    patterns = [
        r"^Certificate Number\s*:\s*([^\n]+)$",
        r"^Certificate No\.?\s*:\s*([^\n]+)$",
        r"^No\.?\s*:\s*([^\n]+)$",
    ]
    for pattern in patterns:
        value = extract_first_match(pattern, text, re.IGNORECASE | re.MULTILINE)
        if value:
            return value
    return None


def extract_notified_body_number(text: str) -> Optional[str]:
    patterns = [
        r"^Notified Body Number\s*:\s*(\d{4})$",
        r"^Notified Body No\.?\s*:\s*(\d{4})$",
        r"^NB Number\s*:\s*(\d{4})$",
    ]
    for pattern in patterns:
        value = extract_first_match(pattern, text, re.IGNORECASE | re.MULTILINE)
        if value:
            return value
    return None


def extract_notified_body_name(text: str) -> Optional[str]:
    patterns = [
        r"^Notified Body\s*:\s*([^\n]+)$",
        r"^Issued by\s*:\s*([^\n]+)$",
        r"^Certificate issued by\s*:\s*([^\n]+)$",
    ]
    for pattern in patterns:
        value = extract_first_match(pattern, text, re.IGNORECASE | re.MULTILINE)
        if value:
            return value

    for nb in KNOWN_NOTIFIED_BODIES:
        if nb["name"].lower() in text.lower():
            return nb["name"]

    return None


def extract_manufacturer_name(text: str) -> Optional[str]:
    patterns = [
        r"^Manufacturer\s*:\s*([^\n]+)$",
        r"^Issued to\s*:\s*([^\n]+)$",
        r"^Certificate Holder\s*:\s*([^\n]+)$",
    ]
    for pattern in patterns:
        value = extract_first_match(pattern, text, re.IGNORECASE | re.MULTILINE)
        if value:
            return value
    return None


def extract_issue_date(text: str) -> Optional[str]:
    patterns = [
        r"^Date of Issue\s*:\s*([^\n]+)$",
        r"^Issue Date\s*:\s*([^\n]+)$",
        r"^Issued on\s*:\s*([^\n]+)$",
    ]
    for pattern in patterns:
        value = extract_first_match(pattern, text, re.IGNORECASE | re.MULTILINE)
        if value:
            return value
    return None


def extract_expiry_date(text: str) -> Optional[str]:
    patterns = [
        r"^Valid Until\s*:\s*([^\n]+)$",
        r"^Expiry Date\s*:\s*([^\n]+)$",
        r"^Expiration Date\s*:\s*([^\n]+)$",
    ]
    for pattern in patterns:
        value = extract_first_match(pattern, text, re.IGNORECASE | re.MULTILINE)
        if value:
            return value
    return None


def extract_scope(text: str) -> Optional[str]:
    patterns = [
        r"^Scope\s*:\s*([^\n]+)$",
        r"^Scope of Certification\s*:\s*([^\n]+)$",
        r"^Devices Covered\s*:\s*([^\n]+)$",
    ]
    for pattern in patterns:
        value = extract_first_match(pattern, text, re.IGNORECASE | re.MULTILINE)
        if value:
            return value
    return None


def extract_certificate_type(text: str) -> Optional[str]:
    lower_text = text.lower()
    for cert_type in KNOWN_CERTIFICATE_TYPES:
        if cert_type.lower() in lower_text:
            return cert_type
    return None


def extract_data(text: str) -> Dict[str, Any]:
    text = normalize_text(text)
    return {
        "regulation_reference": extract_regulation_reference(text),
        "certificate_number": extract_certificate_number(text),
        "notified_body_number": extract_notified_body_number(text),
        "notified_body_name": extract_notified_body_name(text),
        "manufacturer_name": extract_manufacturer_name(text),
        "issue_date": extract_issue_date(text),
        "expiry_date": extract_expiry_date(text),
        "scope": extract_scope(text),
        "certificate_type": extract_certificate_type(text),
    }


# =========================================================
# 3. VALIDATION LOCALE NB
# =========================================================
def validate_notified_body_locally(
    nb_number: Optional[str],
    nb_name: Optional[str]
) -> Dict[str, Any]:
    if not nb_number and not nb_name:
        return {
            "status": "Non-Compliant",
            "known": False,
            "comment": "No notified body information detected."
        }

    for nb in KNOWN_NOTIFIED_BODIES:
        number_match = nb_number and nb["number"] == nb_number
        name_match = nb_name and nb["name"].lower() in nb_name.lower()

        if number_match or name_match:
            return {
                "status": "Compliant",
                "known": True,
                "matched_body": nb,
                "comment": f"Detected notified body matches local reference: {nb['name']} ({nb['number']})."
            }

    return {
        "status": "Unknown",
        "known": False,
        "comment": "Notified body detected but not matched in local reference list."
    }


# =========================================================
# 4. VALIDATION IA NB
# =========================================================
def validate_notified_body_with_ai(
    nb_name: Optional[str],
    nb_number: Optional[str]
) -> Optional[dict]:
    if not nb_name and not nb_number:
        return None

    prompt = f"""
You are a strict medical device regulatory auditor.

Assess whether the following notified body information looks plausible
for a CE certificate under MDR/IVDR.

Notified body name: {nb_name}
Notified body number: {nb_number}

Return ONLY valid JSON:
{{
  "status": "Compliant or Partially Compliant or Non-Compliant",
  "comment": ""
}}
"""

    response = groq_client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "system", "content": prompt}],
        temperature=0.2,
        max_tokens=300,
    )

    return safe_parse_json(response.choices[0].message.content.strip())


# =========================================================
# 5. RULES
# =========================================================
def validate_rules(data: Dict[str, Any]) -> list[dict]:
    findings = []

    def add(requirement: str, status: str, comment: str):
        findings.append({
            "requirement": requirement,
            "status": status,
            "comment": comment
        })

    add(
        "Regulation reference",
        "Compliant" if data["regulation_reference"] else "Non-Compliant",
        f"Detected: {data['regulation_reference']}" if data["regulation_reference"] else "No MDR/IVDR regulation reference detected."
    )

    add(
        "Certificate number",
        "Compliant" if data["certificate_number"] else "Non-Compliant",
        f"Detected: {data['certificate_number']}" if data["certificate_number"] else "No certificate number detected."
    )

    add(
        "Notified body name",
        "Compliant" if data["notified_body_name"] else "Non-Compliant",
        f"Detected: {data['notified_body_name']}" if data["notified_body_name"] else "No notified body name detected."
    )

    add(
        "Notified body number",
        "Compliant" if data["notified_body_number"] else "Non-Compliant",
        f"Detected: {data['notified_body_number']}" if data["notified_body_number"] else "No notified body number detected."
    )

    add(
        "Manufacturer name",
        "Compliant" if data["manufacturer_name"] else "Partially Compliant",
        f"Detected: {data['manufacturer_name']}" if data["manufacturer_name"] else "Manufacturer name not clearly detected."
    )

    add(
        "Certificate type",
        "Compliant" if data["certificate_type"] else "Partially Compliant",
        f"Detected: {data['certificate_type']}" if data["certificate_type"] else "Certificate type not clearly detected."
    )

    add(
        "Scope",
        "Compliant" if data["scope"] else "Partially Compliant",
        f"Detected: {data['scope']}" if data["scope"] else "Scope not clearly detected."
    )

    add(
        "Issue date",
        "Compliant" if data["issue_date"] else "Non-Compliant",
        f"Detected: {data['issue_date']}" if data["issue_date"] else "No issue date detected."
    )

    expiry_dt = parse_date(data["expiry_date"]) if data["expiry_date"] else None
    if expiry_dt:
        if expiry_dt > datetime.now():
            add("Certificate validity", "Compliant", f"Certificate valid until {data['expiry_date']}.")
        else:
            add("Certificate validity", "Non-Compliant", f"Certificate expired since {data['expiry_date']}.")
    else:
        add("Certificate validity", "Non-Compliant", "No readable expiry date detected.")

    return findings


# =========================================================
# 6. SCORE + STATUS
# =========================================================
def compute_score(findings: list[dict]) -> int:
    score = 100

    for f in findings:
        if f["status"] == "Non-Compliant":
            score -= 15
        elif f["status"] == "Partially Compliant":
            score -= 7

    return max(score, 0)


def determine_status(score: int, findings: list[dict]) -> str:
    critical_requirements = {
        "Regulation reference",
        "Certificate number",
        "Notified body number",
        "Certificate validity",
        "Notified body credibility (AI)",
    }

    critical_failure = any(
        f["requirement"] in critical_requirements and f["status"] == "Non-Compliant"
        for f in findings
    )

    if critical_failure:
        return "Non-Compliant"

    if score >= 85:
        return "Compliant"
    if score >= 60:
        return "Partially Compliant"
    return "Non-Compliant"


# =========================================================
# 7. MAIN
# =========================================================
def audit_ce_certificate(text: str) -> Dict[str, Any]:
    data = extract_data(text)
    findings = validate_rules(data)

    nb_local = validate_notified_body_locally(
        data.get("notified_body_number"),
        data.get("notified_body_name")
    )

    nb_ai = None
    if nb_local["status"] == "Unknown":
        nb_ai = validate_notified_body_with_ai(
            data.get("notified_body_name"),
            data.get("notified_body_number")
        )

        ai_status = (nb_ai or {}).get("status", "Non-Compliant")
        findings.append({
            "requirement": "Notified body credibility (AI)",
            "status": ai_status,
            "comment": (nb_ai or {}).get("comment", "No AI comment.")
        })

    score = compute_score(findings)
    status = determine_status(score, findings)

    return {
        "document_type": "CE Certificate",
        "audit_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "status": status,
        "score": score,
        "data": data,
        "notified_body_validation": {
            "local": nb_local,
            "ai": nb_ai
        },
        "findings": findings
    }


# =========================================================
# 8. TEST
# =========================================================
if __name__ == "__main__":
    import sys

    print("\n📄 Paste CE certificate then Ctrl+Z:\n")
    text = sys.stdin.read()

    result = audit_ce_certificate(text)
    print(json.dumps(result, indent=2, ensure_ascii=False))