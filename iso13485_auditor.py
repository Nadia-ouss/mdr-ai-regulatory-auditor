import os
import re
import json
from datetime import datetime
from typing import Optional, Dict, List
from dotenv import load_dotenv

load_dotenv()


USE_GROQ = True
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

groq_client = None
if USE_GROQ and GROQ_API_KEY:
    try:
        from groq import Groq
        groq_client = Groq(api_key=GROQ_API_KEY)
    except Exception:
        groq_client = None


# =========================================================
#  KNOWN CERTIFICATION BODIES
# =========================================================
RECOGNIZED_CERTIFICATION_BODIES = [
    "BSI",
    "TÜV SÜD",
    "TUV SUD",
    "TÜV Rheinland",
    "TUV Rheinland",
    "SGS",
    "DEKRA",
    "Intertek",
    "UL",
    "Bureau Veritas",
    "DNV",
    "Amtivo",
    "Amtivo Group",
    "Amtivo Group Limited",
]


# =========================================================
#  HELPERS
# =========================================================
def normalize_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\xa0", " ")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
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


def parse_date(date_str: str) -> Optional[datetime]:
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


def find_field(pattern: str, text: str) -> Optional[str]:
    match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
    return match.group(1).strip() if match else None


def clean_body_name(body_name: Optional[str]) -> Optional[str]:
    if not body_name:
        return None

    cleaned = body_name.strip()
    cleaned = cleaned.strip(" .,:;-_")

    if not cleaned:
        return None

    if cleaned in {".", "-", ":", ";", ","}:
        return None

    if len(cleaned) < 2:
        return None

    return cleaned


# =========================================================
# EXTRACTION
# =========================================================
def find_standard(text: str) -> Optional[str]:
    patterns = [
        r"ISO\s*13485\s*:\s*2016",
        r"ISO\s*13485",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(0).strip()
    return None


def find_certificate_body(text: str) -> Optional[str]:
    explicit_patterns = [
        r"^certificate issued by\s*:?\s*([^\n]+)$",
        r"^issued by\s*:?\s*([^\n]+)$",
        r"^certified by\s*:?\s*([^\n]+)$",
        r"^certifier\s*:?\s*([^\n]+)$",
    ]

    for pattern in explicit_patterns:
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        if match:
            candidate = clean_body_name(match.group(1))
            if candidate:
                return candidate

    for body in sorted(RECOGNIZED_CERTIFICATION_BODIES, key=len, reverse=True):
        if re.search(rf"\b{re.escape(body)}\b", text, re.IGNORECASE):
            return body

    return None


def find_certificate_number(text: str) -> Optional[str]:
    patterns = [
        r"certificate\s+number\s*[:\-]?\s*([A-Z0-9\-\/\.]+)",
        r"certificate\s+no\.?\s*[:\-]?\s*([A-Z0-9\-\/\.]+)",
        r"registration\s+number\s*[:\-]?\s*([A-Z0-9\-\/\.]+)",
        r"registration\s+no\.?\s*[:\-]?\s*([A-Z0-9\-\/\.]+)",
        r"certificate number\s+([A-Z0-9\-\/\.]+)",
    ]
    for pattern in patterns:
        value = find_field(pattern, text)
        if value:
            return value
    return None


def find_company_name(text: str) -> Optional[str]:
    patterns = [
        r"issued to\s*:\s*(.+)",
        r"company\s*:\s*(.+)",
        r"company name\s*:\s*(.+)",
        r"organisation\s*:\s*(.+)",
        r"organization\s*:\s*(.+)",
    ]
    for pattern in patterns:
        value = find_field(pattern, text)
        if value:
            return value

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    blacklist = [
        "certificate of registration",
        "the management system of certificate number",
        "has been assessed and certified",
        "iso 13485",
        "initial certification",
        "latest issue",
        "expiry date",
        "authorised by",
        "authorized by",
        "chief executive officer",
        "valid from",
        "scope",
        "certificate issued by",
        "issued by",
        "certified by",
    ]

    for line in lines[:10]:
        lower = line.lower()
        if any(b in lower for b in blacklist):
            continue
        if len(line) > 3:
            return line

    return None


def find_issue_date(text: str) -> Optional[str]:
    patterns = [
        r"latest issue\s*:\s*([^\n]+)",
        r"issue date\s*:\s*([^\n]+)",
        r"date of issue\s*:\s*([^\n]+)",
        r"issued on\s*:\s*([^\n]+)",
        r"initial certification\s*:\s*([^\n]+)",
    ]
    for pattern in patterns:
        value = find_field(pattern, text)
        if value:
            return value
    return None


def find_expiry_date(text: str) -> Optional[str]:
    patterns = [
        r"expiry date\s*:\s*([^\n]+)",
        r"expiration date\s*:\s*([^\n]+)",
        r"valid until\s*:\s*([^\n]+)",
        r"valid to\s*:\s*([^\n]+)",
    ]
    for pattern in patterns:
        value = find_field(pattern, text)
        if value:
            return value
    return None


def find_scope(text: str) -> Optional[str]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    forbidden = [
        "further clarifications",
        "regarding the scope",
        "consulting the certifier",
        "valid from",
        "initial certification",
        "latest issue",
        "expiry date",
        "recertification before",
        "subject to annual assessments",
        "authorised by",
        "authorized by",
        "certificate issued by",
        "the validity and status of this certificate",
        "certcheck",
    ]

    # 1. priorité à une vraie ligne Scope:
    for i, line in enumerate(lines):
        if re.match(r"^scope(\s+of\s+certification)?\s*:", line, re.IGNORECASE):
            after = re.sub(r"^scope(\s+of\s+certification)?\s*:\s*", "", line, flags=re.IGNORECASE).strip()
            if after and not any(x in after.lower() for x in forbidden):
                return after

            if i + 1 < len(lines):
                nxt = lines[i + 1].strip()
                if nxt and not any(x in nxt.lower() for x in forbidden):
                    return nxt

    # 2. sinon prendre la ligne après ISO 13485
    for i, line in enumerate(lines):
        if "iso 13485" in line.lower():
            if i + 1 < len(lines):
                candidate = lines[i + 1].strip()
                if candidate and not any(x in candidate.lower() for x in forbidden):
                    return candidate

    return None


# =========================================================
#  RULE-BASED AUDIT
# =========================================================
def calculate_rule_score(findings: List[Dict]) -> float:
    weights = {
        "Compliant": 1.0,
        "Needs Review": 0.5,
        "Missing": 0.0,
        "Non-Compliant": 0.0,
    }

    if not findings:
        return 0.0

    total = sum(weights.get(f["status"], 0.0) for f in findings)
    return round((total / len(findings)) * 100, 2)


def determine_rule_status(findings: List[Dict], score: float) -> str:
    critical_sections = {
        "ISO Standard",
        "Certificate Validity",
    }

    if any(
        f["section"] in critical_sections and f["status"] in ["Missing", "Non-Compliant"]
        for f in findings
    ):
        return "Non-Compliant"

    if score >= 85:
        return "Compliant"
    elif score >= 60:
        return "Partially Compliant"
    return "Non-Compliant"


def validate_certification_body(body_name: Optional[str]) -> Dict:
    if not body_name:
        return {
            "local": {
                "status": "Unknown",
                "known": False,
                "comment": "No certification body detected."
            },
            "ai": None
        }

    known = any(
        body_name.lower() == body.lower() or body.lower() in body_name.lower()
        for body in RECOGNIZED_CERTIFICATION_BODIES
    )

    return {
        "local": {
            "status": "Compliant" if known else "Unknown",
            "known": known,
            "comment": f"Detected body: {body_name}"
        },
        "ai": None
    }


def build_detailed_analysis(findings: List[Dict]) -> Dict:
    analysis = {
        "critical_issues": [],
        "major_issues": [],
        "minor_issues": [],
        "strengths": []
    }

    for f in findings:
        if f["status"] == "Non-Compliant":
            analysis["critical_issues"].append(f["section"])
        elif f["status"] == "Missing":
            analysis["major_issues"].append(f["section"])
        elif f["status"] == "Needs Review":
            analysis["minor_issues"].append(f["section"])
        elif f["status"] == "Compliant":
            analysis["strengths"].append(f["section"])

    return analysis


# =========================================================
#  GROQ AUDIT
# =========================================================
def build_groq_prompt(extracted_data: Dict, findings: List[Dict]) -> str:
    return f"""
You are a strict ISO 13485 regulatory auditor.

You are reviewing an ISO 13485 certificate.

Use the extracted data and the rule-based findings below to produce a strict audit assessment.

Rules:
- Missing critical information should lead to Non-Compliant
- Expired certificate should lead to Non-Compliant
- If the body looks suspicious or unknown, mention it
- Return JSON only
- Do not use markdown
- Do not use triple backticks

Extracted data:
{json.dumps(extracted_data, indent=2, ensure_ascii=False)}

Rule-based findings:
{json.dumps(findings, indent=2, ensure_ascii=False)}

Return ONLY this JSON structure:
{{
  "status": "Compliant or Partially Compliant or Non-Compliant",
  "score": 0,
  "summary": "",
  "major_issues": [],
  "minor_issues": [],
  "recommendations": []
}}
"""


def call_groq_audit(extracted_data: Dict, findings: List[Dict]) -> Optional[Dict]:
    if not groq_client:
        return None

    prompt = build_groq_prompt(extracted_data, findings)

    try:
        response = groq_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "system", "content": prompt}],
            temperature=0.2,
            max_tokens=1200,
        )

        raw = response.choices[0].message.content.strip()
        parsed = safe_parse_json(raw)

        if parsed and isinstance(parsed, dict):
            return parsed

        return {
            "status": "Partially Compliant",
            "score": 50,
            "summary": "Groq response could not be parsed correctly.",
            "major_issues": ["Could not parse Groq JSON response"],
            "minor_issues": [],
            "recommendations": ["Review the certificate manually."]
        }
    except Exception as e:
        return {
            "status": "Partially Compliant",
            "score": 50,
            "summary": f"Groq audit unavailable: {str(e)}",
            "major_issues": ["Groq call failed"],
            "minor_issues": [],
            "recommendations": ["Review the certificate manually."]
        }


def compute_final_status(rule_status: str, llm_status: Optional[str], findings: List[Dict], final_score: float) -> str:
    if any(
        f["section"] == "Certificate Validity" and f["status"] == "Non-Compliant"
        for f in findings
    ):
        return "Non-Compliant"

    if llm_status == "Non-Compliant":
        return "Non-Compliant"

    if rule_status == "Non-Compliant" and final_score < 85:
        return "Non-Compliant"

    if final_score >= 85:
        return "Compliant"
    elif final_score >= 60:
        return "Partially Compliant"
    return "Non-Compliant"


# =========================================================
#  MAIN FUNCTION
# =========================================================
def audit_iso13485_certificate(text: str) -> Dict:
    text = normalize_text(text)

    standard = find_standard(text)
    cert_body = find_certificate_body(text)
    cert_number = find_certificate_number(text)
    company_name = find_company_name(text)
    issue_date = find_issue_date(text)
    expiry_date = find_expiry_date(text)
    scope = find_scope(text)

    body_validation = validate_certification_body(cert_body)

    findings = []

    findings.append({
        "section": "ISO Standard",
        "status": "Compliant" if standard else "Missing",
        "comment": standard if standard else "ISO 13485 reference not detected."
    })

    findings.append({
        "section": "Certification Body",
        "status": "Compliant" if body_validation["local"]["known"] else "Needs Review",
        "comment": cert_body if cert_body else "Certification body not clearly detected."
    })

    findings.append({
        "section": "Certificate Number",
        "status": "Compliant" if cert_number else "Missing",
        "comment": cert_number if cert_number else "Certificate number not detected."
    })

    findings.append({
        "section": "Certified Company",
        "status": "Compliant" if company_name else "Missing",
        "comment": company_name if company_name else "Company name not detected."
    })

    if scope:
        scope_status = "Compliant" if any(
            kw in scope.lower()
            for kw in [
                "medical device", "medical devices", "manufacture",
                "design", "development", "distribution", "dental", "surgical",
                "instrument", "instruments", "quality management system"
            ]
        ) else "Needs Review"
        findings.append({
            "section": "Scope of Certification",
            "status": scope_status,
            "comment": scope
        })
    else:
        findings.append({
            "section": "Scope of Certification",
            "status": "Missing",
            "comment": "Scope not detected."
        })

    findings.append({
        "section": "Issue Date",
        "status": "Compliant" if issue_date else "Needs Review",
        "comment": issue_date if issue_date else "Issue date not detected."
    })

    if expiry_date:
        parsed_expiry = parse_date(expiry_date)
        if parsed_expiry:
            validity_status = "Compliant" if parsed_expiry > datetime.now() else "Non-Compliant"
        else:
            validity_status = "Needs Review"
        findings.append({
            "section": "Certificate Validity",
            "status": validity_status,
            "comment": expiry_date
        })
    else:
        findings.append({
            "section": "Certificate Validity",
            "status": "Missing",
            "comment": "Expiry date not detected."
        })

    extracted_data = {
        "certificate_number": cert_number,
        "standard": standard,
        "certification_body": cert_body,
        "company_name": company_name,
        "scope": scope,
        "issue_date": issue_date,
        "expiry_date": expiry_date,
    }

    detailed_analysis = build_detailed_analysis(findings)

    rule_score = calculate_rule_score(findings)
    rule_status = determine_rule_status(findings, rule_score)

    llm_result = call_groq_audit(extracted_data, findings)
    llm_score = llm_result.get("score", rule_score) if llm_result else rule_score
    llm_status = llm_result.get("status") if llm_result else None

    final_score = round((0.6 * rule_score) + (0.4 * llm_score), 2) if llm_result else rule_score
    final_status = compute_final_status(rule_status, llm_status, findings, final_score)

    return {
        "document_type": "ISO 13485 Certificate",
        "audit_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "status": final_status,
        "score": final_score,
        "rule_score": rule_score,
        "llm_score": llm_score if llm_result else None,
        "data": extracted_data,
        "body_validation": body_validation,
        "findings": [
            {
                "requirement": f["section"],
                "status": f["status"],
                "comment": f["comment"]
            }
            for f in findings
        ],
        "detailed_analysis": detailed_analysis,
        "llm_audit": llm_result,
        "summary": llm_result.get("summary") if llm_result else f"{final_status} - Score {final_score}/100"
    }


if __name__ == "__main__":
    sample_text = """
    CERTIFICATE OF REGISTRATION
    The management system of certificate number 621986
    ABRAHAM BLACKSMITH
    Abrona Street, Small Industrial Estate, Sialkot - 51310 - Pakistan,
    has been assessed and certified as meeting the requirements of:
    BS EN ISO 13485: 2016
    Manufacture and Export of Non-Active Surgical and Dental Instruments
    around the Globe.
    Further clarifications regarding the scope of this certificate and the applicability of requirements may be obtained by
    consulting the certifier.
    Valid from:
    Initial certification: 11 October 2022
    Latest issue: 27 September 2024
    Expiry date: 10 October 2025
    Recertification before: 10 October 2025
    Subject to annual assessments.
    Authorised by
    Mike Tims
    Chief Executive Officer
    amtivo.com
    Certificate issued by Amtivo Group Limited
    """

    result = audit_iso13485_certificate(sample_text)
    print(json.dumps(result, indent=2, ensure_ascii=False))