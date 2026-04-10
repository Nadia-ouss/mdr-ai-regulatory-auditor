from groq import Groq
import os
import re
import json
from datetime import datetime
from typing import Dict, Any, List, Optional
from dotenv import load_dotenv

load_dotenv()

groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))

# =========================================================
# 1) LISTE LOCALE DES ORGANISMES CONNUS
# =========================================================
KNOWN_CERTIFICATION_BODIES = [
    "BSI",
    "TÜV SÜD",
    "TUV SUD",
    "TÜV Rheinland",
    "TUV Rheinland",
    "TÜV Nord",
    "TUV Nord",
    "SGS",
    "Bureau Veritas",
    "DEKRA",
    "Intertek",
    "DQS",
    "LRQA",
    "DNV",
    "Kiwa",
    "NSAI",
    "UL",
    "IMQ",
    "SQS",
    "Amtivo",
    "Amtivo Group",
    "Amtivo Group Limited",
]

ACCREDITATION_KEYWORDS = [
    "UKAS",
    "COFRAC",
    "DAkkS",
    "ANAB",
    "RvA",
    "IAS",
    "JAS-ANZ",
    "ACCREDIA",
    "accredited",
    "accreditation"
]


# =========================================================
# 2) OUTILS GÉNÉRAUX
# =========================================================
def normalize_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n+", "\n", text)
    return text.strip()


def safe_parse_json(text: str) -> Optional[dict]:
    if not text:
        return None

    cleaned = text.strip()
    cleaned = re.sub(r"^```json\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^```\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        return json.loads(cleaned)
    except Exception:
        return None


def parse_date(date_str: Optional[str]) -> Optional[datetime]:
    if not date_str:
        return None

    date_str = date_str.strip()

    formats = [
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%Y-%m-%d",
        "%d.%m.%Y",
        "%d %B %Y",
        "%d %b %Y",
        "%B %d, %Y",
        "%b %d, %Y",
    ]

    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt)
        except ValueError:
            continue

    return None


# =========================================================
# 3) EXTRACTION DES INFORMATIONS
# =========================================================
def extract_certificate_number(text: str) -> Optional[str]:
    patterns = [
        r"(?:certificate\s*(?:number|no\.?|#)\s*[:\-]?\s*)([A-Z0-9\-\/\.]{3,50})",
        r"(?:certificate\s+of\s+registration\s*(?:number|no\.?)?\s*[:\-]?\s*)([A-Z0-9\-\/\.]{3,50})",
    ]
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return None


def extract_standard(text: str) -> Optional[str]:
    patterns = [
        r"(BS\s+EN\s+ISO\s*13485\s*:\s*2016)",
        r"(EN\s+ISO\s*13485\s*:\s*2016)",
        r"(ISO\s*13485\s*:\s*2016)",
        r"(ISO\s*13485)"
    ]
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return None


def extract_issue_date(text: str) -> Optional[str]:
    patterns = [
        r"(?:issue\s+date\s*[:\-]?\s*)(\d{1,2}[\/\-.]\d{1,2}[\/\-.]\d{4})",
        r"(?:issued\s+on\s*[:\-]?\s*)(\d{1,2}[\/\-.]\d{1,2}[\/\-.]\d{4})",
        r"(?:initial\s+certification\s*[:\-]?\s*)(\d{1,2}\s+[A-Za-z]+\s+\d{4})",
        r"(?:latest\s+issue\s*[:\-]?\s*)(\d{1,2}\s+[A-Za-z]+\s+\d{4})",
    ]
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return None


def extract_expiry_date(text: str) -> Optional[str]:
    patterns = [
        r"(?:expiry\s+date\s*[:\-]?\s*)(\d{1,2}\s+[A-Za-z]+\s+\d{4})",
        r"(?:expiry\s+date\s*[:\-]?\s*)(\d{1,2}[\/\-.]\d{1,2}[\/\-.]\d{4})",
        r"(?:valid\s+until\s*[:\-]?\s*)(\d{1,2}\s+[A-Za-z]+\s+\d{4})",
        r"(?:valid\s+until\s*[:\-]?\s*)(\d{1,2}[\/\-.]\d{1,2}[\/\-.]\d{4})",
    ]
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return None


def extract_scope(text: str) -> Optional[str]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for i, line in enumerate(lines):
        if "iso 13485" in line.lower():
            if i + 1 < len(lines):
                candidate = lines[i + 1]
                if len(candidate) > 10:
                    return candidate
    return None


def extract_company_name(text: str) -> Optional[str]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    blacklist = [
        "certificate of registration",
        "the management system",
        "bs en iso",
        "iso 13485",
        "expiry date",
        "initial certification",
        "latest issue",
        "authorised by",
        "authorized by",
        "chief executive officer",
    ]

    for line in lines[:8]:
        lower = line.lower()
        if any(b in lower for b in blacklist):
            continue
        if len(line) > 2 and len(line) < 120:
            return line
    return None


def extract_certification_body_name(text: str) -> Optional[str]:
    patterns = [
        r"(?:certificate\s+issued\s+by\s+)([A-Za-z0-9&,\.\-\(\) ]{3,120})",
        r"(?:issued\s+by\s+)([A-Za-z0-9&,\.\-\(\) ]{3,120})",
        r"(?:certifier\s*[:\-]?\s*)([A-Za-z0-9&,\.\-\(\) ]{3,120})",
        r"(?:certified\s+by\s+)([A-Za-z0-9&,\.\-\(\) ]{3,120})",
    ]

    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            return m.group(1).strip(" .:-")

    for body in KNOWN_CERTIFICATION_BODIES:
        if body.lower() in text.lower():
            return body

    return None


def detect_accreditation(text: str) -> List[str]:
    found = []
    lower = text.lower()
    for keyword in ACCREDITATION_KEYWORDS:
        if keyword.lower() in lower:
            found.append(keyword)
    return found


# =========================================================
# 4) VALIDATION DU CERTIFICATE BODY
# =========================================================
def validate_body_locally(body_name: Optional[str]) -> Dict[str, Any]:
    if not body_name:
        return {
            "detected": False,
            "known": False,
            "matched_body": None,
            "status": "Non-Compliant",
            "comment": "Aucun organisme certificateur n'a été détecté."
        }

    for body in KNOWN_CERTIFICATION_BODIES:
        if body.lower() in body_name.lower() or body_name.lower() in body.lower():
            return {
                "detected": True,
                "known": True,
                "matched_body": body,
                "status": "Compliant",
                "comment": f"Organisme certificateur détecté et reconnu localement : {body}."
            }

    return {
        "detected": True,
        "known": False,
        "matched_body": None,
        "status": "Unknown",
        "comment": f"Organisme détecté mais non présent dans la base locale : {body_name}."
    }


def call_groq(prompt: str) -> str:
    response = groq_client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "system", "content": prompt}],
        temperature=0.2,
        max_tokens=1200,
    )
    return response.choices[0].message.content.strip()


def validate_body_with_groq(body_name: str, full_text: str) -> Dict[str, Any]:
    prompt = f"""
You are a strict regulatory auditor specialized in ISO 13485 certificates.

Evaluate the following certification body name extracted from a certificate.

Certification body name:
{body_name}

Certificate text excerpt:
{full_text[:2500]}

Rules:
- Return JSON only
- Do not use markdown
- If the body seems real but accreditation is unclear, use "Partially Compliant"
- If the body seems fake, missing, or highly suspicious, use "Non-Compliant"
- If the body appears legitimate, use "Compliant"

Return ONLY:
{{
  "status": "Compliant or Partially Compliant or Non-Compliant",
  "credibility": "High or Medium or Low",
  "comment": "",
  "reason": ""
}}
"""
    raw = call_groq(prompt)
    parsed = safe_parse_json(raw)

    if parsed and isinstance(parsed, dict):
        return parsed

    return {
        "status": "Partially Compliant",
        "credibility": "Low",
        "comment": "Impossible d'interpréter correctement la réponse Groq.",
        "reason": raw
    }


# =========================================================
# 5) EXTRACTION GLOBALE
# =========================================================
def extract_certificate_data(text: str) -> Dict[str, Any]:
    text = normalize_text(text)
    body_name = extract_certification_body_name(text)

    return {
        "company_name": extract_company_name(text),
        "certificate_number": extract_certificate_number(text),
        "standard": extract_standard(text),
        "scope": extract_scope(text),
        "issue_date_raw": extract_issue_date(text),
        "expiry_date_raw": extract_expiry_date(text),
        "certification_body_name": body_name,
        "accreditation_keywords": detect_accreditation(text),
    }


# =========================================================
# 6) RÈGLES MÉTIER
# =========================================================
def validate_certificate(data: Dict[str, Any]) -> List[Dict[str, str]]:
    findings = []

    def add(req: str, status: str, comment: str):
        findings.append({
            "requirement": req,
            "status": status,
            "comment": comment
        })

    issue_date = parse_date(data.get("issue_date_raw"))
    expiry_date = parse_date(data.get("expiry_date_raw"))

    add(
        "Certificate structure",
        "Compliant" if data.get("certificate_number") or data.get("standard") else "Partially Compliant",
        "Structure générale du certificat détectée."
    )

    add(
        "Company name present",
        "Compliant" if data.get("company_name") else "Non-Compliant",
        f"Nom détecté: {data.get('company_name')}" if data.get("company_name") else "Nom de l'entreprise non détecté."
    )

    add(
        "Certificate number present",
        "Compliant" if data.get("certificate_number") else "Non-Compliant",
        f"Numéro détecté: {data.get('certificate_number')}" if data.get("certificate_number") else "Numéro de certificat non détecté."
    )

    add(
        "ISO 13485 reference present",
        "Compliant" if data.get("standard") else "Non-Compliant",
        f"Référence détectée: {data.get('standard')}" if data.get("standard") else "Référence ISO 13485 non détectée."
    )

    add(
        "Scope present",
        "Compliant" if data.get("scope") else "Partially Compliant",
        f"Scope détecté: {data.get('scope')}" if data.get("scope") else "Scope non clairement détecté."
    )

    add(
        "Issue date present",
        "Compliant" if issue_date else "Non-Compliant",
        f"Date détectée: {data.get('issue_date_raw')}" if issue_date else "Date d'émission non détectée."
    )

    if expiry_date:
        if expiry_date >= datetime.now():
            add("Certificate validity", "Compliant", f"Certificat valide jusqu'au {data.get('expiry_date_raw')}.")
        else:
            add("Certificate validity", "Non-Compliant", f"Certificat expiré depuis le {data.get('expiry_date_raw')}.")
    else:
        add("Certificate validity", "Non-Compliant", "Date d'expiration non détectée.")

    if issue_date and expiry_date:
        if expiry_date > issue_date:
            add("Date coherence", "Compliant", "Les dates sont cohérentes.")
        else:
            add("Date coherence", "Non-Compliant", "Les dates sont incohérentes.")
    else:
        add("Date coherence", "Partially Compliant", "Cohérence impossible à confirmer complètement.")

    return findings


# =========================================================
# 7) SCORE
# =========================================================
def compute_rule_score(findings: List[Dict[str, str]]) -> int:
    score = 100
    for f in findings:
        if f["status"] == "Non-Compliant":
            score -= 15
        elif f["status"] == "Partially Compliant":
            score -= 7
    return max(0, min(score, 100))


def compute_hybrid_score(rule_score: int, body_local: Dict[str, Any], body_ai: Optional[Dict[str, Any]]) -> int:
    score = rule_score

    # résultat local
    if body_local["status"] == "Compliant":
        score += 0
    elif body_local["status"] == "Unknown":
        score -= 8
    elif body_local["status"] == "Non-Compliant":
        score -= 20

    # résultat IA si organisme inconnu localement
    if body_ai:
        ai_status = body_ai.get("status", "Partially Compliant")
        if ai_status == "Compliant":
            score += 0
        elif ai_status == "Partially Compliant":
            score -= 5
        else:
            score -= 15

    return max(0, min(score, 100))


def determine_final_status(score: int) -> str:
    if score >= 85:
        return "Compliant"
    if score >= 60:
        return "Partially Compliant"
    return "Non-Compliant"


# =========================================================
# 8) FONCTION PRINCIPALE
# =========================================================
def audit_iso13485_certificate(text: str) -> Dict[str, Any]:
    if not text or not text.strip():
        return {
            "document_type": "ISO 13485 Certificate",
            "status": "Non-Compliant",
            "score": 0,
            "message": "Aucun texte fourni."
        }

    text = normalize_text(text)
    extracted_data = extract_certificate_data(text)
    findings = validate_certificate(extracted_data)
    rule_score = compute_rule_score(findings)

    # Validation locale du certificate body
    body_local = validate_body_locally(extracted_data.get("certification_body_name"))

    # Validation IA seulement si inconnu localement mais détecté
    body_ai = None
    if body_local["detected"] and not body_local["known"]:
        body_ai = validate_body_with_groq(extracted_data["certification_body_name"], text)

    hybrid_score = compute_hybrid_score(rule_score, body_local, body_ai)
    final_status = determine_final_status(hybrid_score)

    # Ajout findings sur l’organisme certificateur
    findings.append({
        "requirement": "Certification body identified",
        "status": body_local["status"] if body_local["status"] != "Unknown" else "Partially Compliant",
        "comment": body_local["comment"]
    })

    if extracted_data.get("accreditation_keywords"):
        findings.append({
            "requirement": "Accreditation evidence",
            "status": "Compliant",
            "comment": f"Indices d’accréditation détectés: {', '.join(extracted_data['accreditation_keywords'])}."
        })
    else:
        findings.append({
            "requirement": "Accreditation evidence",
            "status": "Partially Compliant",
            "comment": "Aucun indice clair d’accréditation détecté dans le texte."
        })

    if body_ai:
        findings.append({
            "requirement": "Certification body credibility (AI)",
            "status": body_ai.get("status", "Partially Compliant"),
            "comment": body_ai.get("comment", "Pas de commentaire IA.")
        })

    return {
        "document_type": "ISO 13485 Certificate",
        "audit_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "status": final_status,
        "rule_score": rule_score,
        "hybrid_score": hybrid_score,
        "extracted_data": extracted_data,
        "certification_body_validation": {
            "local_validation": body_local,
            "ai_validation": body_ai
        },
        "findings": findings,
        "summary": f"Audit terminé. Statut final: {final_status}. Score hybride: {hybrid_score}/100."
    }


# =========================================================
# 9) TEST LOCAL
# =========================================================
if __name__ == "__main__":
    import sys

    print("\n📄 Paste your ISO 13485 certificate (press ENTER then Ctrl+Z then ENTER):\n")
    text = sys.stdin.read()

    result = audit_iso13485_certificate(text)
    print(json.dumps(result, indent=2, ensure_ascii=False))