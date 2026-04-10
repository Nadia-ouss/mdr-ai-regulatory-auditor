from groq import Groq
import os
import re
import json
from datetime import datetime
from typing import Dict, Any, Optional
from dotenv import load_dotenv

load_dotenv()

groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))

KNOWN_CERTIFICATION_BODIES = [
    "BSI",
    "TÜV SÜD",
    "TUV SUD",
    "TÜV Rheinland",
    "TUV Rheinland",
    "SGS",
    "Bureau Veritas",
    "DEKRA",
    "Intertek",
    "DQS",
    "LRQA",
    "DNV",
    "Kiwa",
    "NSAI",
    "Amtivo",
    "Amtivo Group",
    "Amtivo Group Limited",
]

ACCREDITATION_KEYWORDS = [
    "UKAS",
    "COFRAC",
    "DAkkS",
    "ANAB",
    "accredited",
    "certcheck"
]


# =========================================================
# 1. UTILS
# =========================================================
def normalize_text(text: str) -> str:
    if not text:
        return ""

    text = text.replace("\xa0", " ")
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # nettoyer chaque ligne sans supprimer les retours à la ligne
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    lines = [line for line in lines if line]

    return "\n".join(lines)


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


def parse_date(date_str: Optional[str]) -> Optional[datetime]:
    if not date_str:
        return None

    date_str = date_str.strip()

    formats = [
        "%d %B %Y",
        "%d %b %Y",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%Y-%m-%d",
    ]

    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt)
        except Exception:
            continue

    return None


def extract_first_match(pattern: str, text: str, flags=0) -> Optional[str]:
    match = re.search(pattern, text, flags)
    if match:
        return match.group(1).strip()
    return None


# =========================================================
# 2. EXTRACTION
# =========================================================
def extract_certificate_number(text: str) -> Optional[str]:
    patterns = [
        r"certificate number\s*[:\-]?\s*([A-Z0-9\-\/\.]+)",
        r"certificate no\.?\s*[:\-]?\s*([A-Z0-9\-\/\.]+)",
        r"cert\.?\s*no\.?\s*[:\-]?\s*([A-Z0-9\-\/\.]+)",
    ]

    for pattern in patterns:
        value = extract_first_match(pattern, text, re.IGNORECASE)
        if value:
            return value
    return None


def extract_standard(text: str) -> Optional[str]:
    patterns = [
        r"^(BS\s+EN\s+ISO\s*13485\s*:\s*2016)\s*$",
        r"^(EN\s+ISO\s*13485\s*:\s*2016)\s*$",
        r"^(ISO\s*13485\s*:\s*2016)\s*$",
        r"^(ISO\s*13485)\s*$",
    ]

    for pattern in patterns:
        value = extract_first_match(pattern, text, re.IGNORECASE | re.MULTILINE)
        if value:
            return value
    return None


def extract_expiry_date(text: str) -> Optional[str]:
    patterns = [
        r"^Expiry date\s*:\s*([^\n]+)$",
        r"^Valid until\s*:\s*([^\n]+)$",
    ]

    for pattern in patterns:
        value = extract_first_match(pattern, text, re.IGNORECASE | re.MULTILINE)
        if value:
            return value
    return None


def extract_issue_date(text: str) -> Optional[str]:
    patterns = [
        r"^Latest issue\s*:\s*([^\n]+)$",
        r"^Issue date\s*:\s*([^\n]+)$",
        r"^Initial certification\s*:\s*([^\n]+)$",
    ]

    for pattern in patterns:
        value = extract_first_match(pattern, text, re.IGNORECASE | re.MULTILINE)
        if value:
            return value
    return None


def extract_certification_body(text: str) -> Optional[str]:
    patterns = [
        r"^Certificate issued by\s+([^\n]+)$",
        r"^Issued by\s+([^\n]+)$",
        r"^Certified by\s+([^\n]+)$",
        r"^Certifier\s*:\s*([^\n]+)$",
    ]

    for pattern in patterns:
        value = extract_first_match(pattern, text, re.IGNORECASE | re.MULTILINE)
        if value:
            return value

    # fallback: chercher un organisme connu dans le texte
    lower_text = text.lower()
    for body in KNOWN_CERTIFICATION_BODIES:
        if body.lower() in lower_text:
            return body

    return None


def extract_company_name(text: str) -> Optional[str]:
    lines = [line.strip() for line in text.split("\n") if line.strip()]

    blacklist = {
        "certificate of registration",
        "the management system of certificate number",
        "has been assessed and certified as meeting the requirements of:",
        "valid from:",
        "subject to annual assessments.",
        "authorised by",
        "authorized by",
        "chief executive officer",
    }

    for i, line in enumerate(lines[:8]):
        lower = line.lower()

        if lower in blacklist:
            continue
        if "certificate number" in lower:
            continue
        if "iso 13485" in lower:
            continue
        if "issued by" in lower:
            continue
        if "amtivo" in lower:
            continue
        if len(line) < 3:
            continue

        return line

    return None


def extract_scope(text: str) -> Optional[str]:
    lines = [line.strip() for line in text.split("\n") if line.strip()]

    for i, line in enumerate(lines):
        if "iso 13485" in line.lower() and i + 1 < len(lines):
            candidate = lines[i + 1]
            if len(candidate) > 10:
                return candidate

    return None


def detect_accreditation_keywords(text: str) -> list[str]:
    lower = text.lower()
    found = []

    for keyword in ACCREDITATION_KEYWORDS:
        if keyword.lower() in lower:
            found.append(keyword)

    return found


def extract_data(text: str) -> Dict[str, Any]:
    text = normalize_text(text)

    return {
        "company_name": extract_company_name(text),
        "certificate_number": extract_certificate_number(text),
        "standard": extract_standard(text),
        "scope": extract_scope(text),
        "issue_date": extract_issue_date(text),
        "expiry_date": extract_expiry_date(text),
        "certification_body": extract_certification_body(text),
        "accreditation_keywords": detect_accreditation_keywords(text),
    }


# =========================================================
# 3. VALIDATION RULES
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
        "ISO 13485 reference",
        "Compliant" if data["standard"] else "Non-Compliant",
        f"Référence détectée: {data['standard']}" if data["standard"] else "Référence ISO 13485 absente."
    )

    add(
        "Certificate number",
        "Compliant" if data["certificate_number"] else "Non-Compliant",
        f"Numéro détecté: {data['certificate_number']}" if data["certificate_number"] else "Numéro de certificat absent."
    )

    add(
        "Company name",
        "Compliant" if data["company_name"] else "Partially Compliant",
        f"Entreprise détectée: {data['company_name']}" if data["company_name"] else "Nom de l’entreprise non détecté clairement."
    )

    add(
        "Scope",
        "Compliant" if data["scope"] else "Partially Compliant",
        f"Scope détecté: {data['scope']}" if data["scope"] else "Scope non détecté clairement."
    )

    add(
        "Issue date",
        "Compliant" if data["issue_date"] else "Non-Compliant",
        f"Date détectée: {data['issue_date']}" if data["issue_date"] else "Date d’émission absente."
    )

    expiry_dt = parse_date(data["expiry_date"]) if data["expiry_date"] else None
    if expiry_dt:
        if expiry_dt > datetime.now():
            add(
                "Certificate validity",
                "Compliant",
                f"Certificat valide jusqu’au {data['expiry_date']}."
            )
        else:
            add(
                "Certificate validity",
                "Non-Compliant",
                f"Certificat expiré depuis le {data['expiry_date']}."
            )
    else:
        add(
            "Certificate validity",
            "Non-Compliant",
            "Date d’expiration absente ou non lisible."
        )

    add(
        "Certification body",
        "Compliant" if data["certification_body"] else "Non-Compliant",
        f"Organisme détecté: {data['certification_body']}" if data["certification_body"] else "Organisme certificateur absent."
    )

    add(
        "Accreditation evidence",
        "Compliant" if data["accreditation_keywords"] else "Partially Compliant",
        f"Indices détectés: {', '.join(data['accreditation_keywords'])}" if data["accreditation_keywords"] else "Aucun indice d’accréditation détecté."
    )

    return findings


# =========================================================
# 4. CERTIFICATION BODY VALIDATION
# =========================================================
def validate_body(body_name: Optional[str]) -> Dict[str, Any]:
    if not body_name:
        return {
            "status": "Non-Compliant",
            "known": False,
            "matched_body": None,
            "comment": "Aucun organisme certificateur détecté."
        }

    for body in KNOWN_CERTIFICATION_BODIES:
        if body.lower() in body_name.lower() or body_name.lower() in body.lower():
            return {
                "status": "Compliant",
                "known": True,
                "matched_body": body,
                "comment": f"Organisme reconnu localement: {body}."
            }

    return {
        "status": "Unknown",
        "known": False,
        "matched_body": None,
        "comment": f"Organisme détecté mais non reconnu localement: {body_name}."
    }


def validate_body_with_ai(body_name: str) -> Optional[dict]:
    prompt = f"""
You are a strict regulatory auditor.

Check whether this certification body appears legitimate.

Certification body:
{body_name}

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
        max_tokens=300
    )

    return safe_parse_json(response.choices[0].message.content.strip())


# =========================================================
# 5. SCORING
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
    # règle critique
    for f in findings:
        if f["requirement"] == "Certificate validity" and f["status"] == "Non-Compliant":
            return "Non-Compliant"

    if score >= 85:
        return "Compliant"
    if score >= 60:
        return "Partially Compliant"
    return "Non-Compliant"


# =========================================================
# 6. MAIN FUNCTION
# =========================================================
def audit_iso13485(text: str) -> Dict[str, Any]:
    data = extract_data(text)
    findings = validate_rules(data)

    body_local = validate_body(data["certification_body"])
    body_ai = None

    if body_local["status"] == "Unknown":
        body_ai = validate_body_with_ai(data["certification_body"])

        if body_ai and body_ai.get("status") == "Non-Compliant":
            findings.append({
                "requirement": "Certification body credibility (AI)",
                "status": "Non-Compliant",
                "comment": body_ai.get("comment", "")
            })
        elif body_ai and body_ai.get("status") == "Partially Compliant":
            findings.append({
                "requirement": "Certification body credibility (AI)",
                "status": "Partially Compliant",
                "comment": body_ai.get("comment", "")
            })
        elif body_ai and body_ai.get("status") == "Compliant":
            findings.append({
                "requirement": "Certification body credibility (AI)",
                "status": "Compliant",
                "comment": body_ai.get("comment", "")
            })

    score = compute_score(findings)
    status = determine_status(score, findings)

    return {
        "status": status,
        "score": score,
        "data": data,
        "body_validation": {
            "local": body_local,
            "ai": body_ai
        },
        "findings": findings
    }


# =========================================================
# 7. TEST
# =========================================================
if __name__ == "__main__":
    import sys

    print("\n📄 Paste certificate then Ctrl+Z:\n")
    text = sys.stdin.read()

    result = audit_iso13485(text)

    print("\nRESULT:\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))