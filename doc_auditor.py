import os
import re
import json
from datetime import datetime
from typing import Optional, Dict, List
from dotenv import load_dotenv

load_dotenv()

# =========================================================
# GROQ CONFIG
# =========================================================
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
# REFERENCE DATA
# =========================================================
KNOWN_MDR_REFERENCES = [
    "REGULATION (EU) 2017/745",
    "EU 2017/745",
    "MDR 2017/745",
]

KNOWN_IVDR_REFERENCES = [
    "REGULATION (EU) 2017/746",
    "EU 2017/746",
    "IVDR 2017/746",
]

KNOWN_RISK_CLASSES = [
    "CLASS I",
    "CLASS IS",
    "CLASS IM",
    "CLASS IR",
    "CLASS IIA",
    "CLASS IIB",
    "CLASS III",
]

KNOWN_NOTIFIED_BODIES = [
    {"number": "0123", "name": "TÜV SÜD"},
    {"number": "2797", "name": "BSI Group"},
    {"number": "0344", "name": "DEKRA"},
    {"number": "0459", "name": "GMED"},
]

KNOWN_STANDARDS = [
    "ISO 13485",
    "ISO 14971",
    "IEC 60601",
    "IEC 62366",
    "IEC 62304",
    "ISO 10993",
    "ISO 20417",
]


# =========================================================
# HELPERS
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
        "%B %d, %Y",
        "%b %d, %Y",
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


def find_all_matches(pattern: str, text: str) -> List[str]:
    matches = re.findall(pattern, text, re.IGNORECASE | re.MULTILINE)
    cleaned = []
    for m in matches:
        if isinstance(m, tuple):
            m = " ".join([x for x in m if x]).strip()
        m = str(m).strip()
        if m:
            cleaned.append(m)
    return cleaned


def unique_keep_order(items: List[str]) -> List[str]:
    seen = set()
    result = []
    for item in items:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


# =========================================================
#  EXTRACTION
# =========================================================
def find_regulation_reference(text: str) -> Optional[str]:
    upper_text = text.upper()

    for ref in KNOWN_MDR_REFERENCES:
        if ref in upper_text:
            return "REGULATION (EU) 2017/745"

    for ref in KNOWN_IVDR_REFERENCES:
        if ref in upper_text:
            return "REGULATION (EU) 2017/746"

    return None


def find_manufacturer_name(text: str) -> Optional[str]:
    patterns = [
        r"manufacturer\s*:\s*([^\n]+)",
        r"legal manufacturer\s*:\s*([^\n]+)",
        r"company name\s*:\s*([^\n]+)",
    ]
    for pattern in patterns:
        value = find_field(pattern, text)
        if value:
            return value

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    blacklist = [
        "eu declaration of conformity",
        "declaration of conformity",
        "regulation (eu)",
        "class",
        "device name",
        "model",
        "signature",
        "date",
        "authorized representative",
        "notified body",
        "applied standards",
    ]

    for line in lines[:10]:
        lower = line.lower()
        if any(b in lower for b in blacklist):
            continue
        if len(line) > 3:
            return line

    return None


def find_manufacturer_address(text: str) -> Optional[str]:
    patterns = [
        r"manufacturer address\s*:\s*([^\n]+)",
        r"address\s*:\s*([^\n]+)",
        r"registered address\s*:\s*([^\n]+)",
    ]
    for pattern in patterns:
        value = find_field(pattern, text)
        if value:
            return value
    return None


def find_authorized_representative(text: str) -> Optional[str]:
    patterns = [
        r"authorized representative\s*:\s*([^\n]+)",
        r"eu representative\s*:\s*([^\n]+)",
        r"ec rep\s*:\s*([^\n]+)",
    ]
    for pattern in patterns:
        value = find_field(pattern, text)
        if value:
            return value
    return None


def find_device_name(text: str) -> Optional[str]:
    patterns = [
        r"device name\s*:\s*([^\n]+)",
        r"product name\s*:\s*([^\n]+)",
        r"trade name\s*:\s*([^\n]+)",
        r"device\s*:\s*([^\n]+)",
    ]
    for pattern in patterns:
        value = find_field(pattern, text)
        if value:
            return value
    return None


def find_model(text: str) -> Optional[str]:
    patterns = [
        r"model\s*:\s*([^\n]+)",
        r"reference\s*:\s*([^\n]+)",
        r"ref\.?\s*:\s*([^\n]+)",
        r"catalogue number\s*:\s*([^\n]+)",
    ]
    for pattern in patterns:
        value = find_field(pattern, text)
        if value:
            return value
    return None


def find_udi(text: str) -> Optional[str]:
    patterns = [
        r"basic udi-di\s*:\s*([^\n]+)",
        r"udi-di\s*:\s*([^\n]+)",
        r"udi\s*:\s*([^\n]+)",
    ]
    for pattern in patterns:
        value = find_field(pattern, text)
        if value:
            return value
    return None


def find_risk_class(text: str) -> Optional[str]:
    upper_text = text.upper()

    for risk_class in KNOWN_RISK_CLASSES:
        if risk_class in upper_text:
            return risk_class.title().replace("Iia", "IIa").replace("Iib", "IIb").replace("Iii", "III")

    pattern = r"\bclass\s+(i|is|im|ir|iia|iib|iii)\b"
    match = re.search(pattern, text, re.IGNORECASE)
    if match:
        value = match.group(0).upper()
        return value.replace("CLASS ", "Class ")

    return None


def find_notified_body_number(text: str) -> Optional[str]:
    patterns = [
        r"notified body number\s*:\s*(\d{4})",
        r"notified body no\.?\s*:\s*(\d{4})",
        r"notified body\s*[:\-]?\s*[^\n]*?\b(\d{4})\b",
    ]

    for pattern in patterns:
        value = find_field(pattern, text)
        if value:
            return value

    return None


def find_notified_body_name(text: str) -> Optional[str]:
    patterns = [
        r"notified body\s*:\s*([^\n]+)",
    ]

    for pattern in patterns:
        value = find_field(pattern, text)
        if value:
            return value

    for nb in sorted(KNOWN_NOTIFIED_BODIES, key=lambda x: len(x["name"]), reverse=True):
        if re.search(rf"\b{re.escape(nb['name'])}\b", text, re.IGNORECASE):
            return nb["name"]

    return None


def find_standards(text: str) -> List[str]:
    found = []
    upper_text = text.upper()

    for standard in KNOWN_STANDARDS:
        if standard.upper() in upper_text:
            found.append(standard)

    extra = find_all_matches(r"\b(?:ISO|IEC)\s*\d{4,5}(?:-\d+)?\b", text)
    found.extend(extra)

    return unique_keep_order(found)


def find_issue_date(text: str) -> Optional[str]:
    patterns = [
        r"issue date\s*:\s*([^\n]+)",
        r"date of issue\s*:\s*([^\n]+)",
        r"issued on\s*:\s*([^\n]+)",
        r"date\s*:\s*([^\n]+)",
    ]
    for pattern in patterns:
        value = find_field(pattern, text)
        if value:
            return value
    return None


def detect_signature_present(text: str) -> bool:
    signature_keywords = [
        "signed",
        "signature",
        "signed by",
        "name and function",
        "authorized signatory",
        "authorised signatory",
    ]
    lower = text.lower()
    return any(k in lower for k in signature_keywords)


# =========================================================
# RULE-BASED AUDIT
# =========================================================
def is_high_risk_device(risk_class: Optional[str]) -> bool:
    if not risk_class:
        return False
    return risk_class.upper() in ["CLASS IIA", "CLASS IIB", "CLASS III"]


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
        "MDR Reference",
        "Manufacturer Identification",
        "Device Identification",
        "Risk Class",
        "Signature",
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


def validate_notified_body(nb_name: Optional[str], nb_number: Optional[str]) -> Dict:
    if not nb_name and not nb_number:
        return {
            "local": {
                "status": "Unknown",
                "known": False,
                "comment": "No notified body detected."
            },
            "ai": {
                "status": "Not Needed",
                "comment": "No AI validation triggered because no notified body data was detected."
            }
        }

    for nb in KNOWN_NOTIFIED_BODIES:
        number_match = nb_number and nb["number"] == nb_number
        name_match = nb_name and nb["name"].lower() in nb_name.lower()

        if number_match or name_match:
            return {
                "local": {
                    "status": "Compliant",
                    "known": True,
                    "comment": f"Matched notified body: {nb['name']} ({nb['number']})"
                },
                "ai": {
                    "status": "Not Needed",
                    "comment": "Local validation was sufficient. AI validation not triggered."
                }
            }

    return {
        "local": {
            "status": "Unknown",
            "known": False,
            "comment": f"Detected NB but not matched locally: {nb_name or 'N/A'} / {nb_number or 'N/A'}"
        },
        "ai": None
    }


def validate_notified_body_with_ai(nb_name: Optional[str], nb_number: Optional[str]) -> Optional[Dict]:
    if not groq_client:
        return {
            "status": "Unavailable",
            "comment": "Groq client unavailable. AI notified body validation not performed."
        }

    if not nb_name and not nb_number:
        return {
            "status": "Not Needed",
            "comment": "No notified body data provided for AI validation."
        }

    prompt = f"""
You are a strict medical device regulatory auditor.

Assess whether the following notified body information looks plausible
for an EU Declaration of Conformity under MDR/IVDR.

Notified body name: {nb_name}
Notified body number: {nb_number}

Return ONLY valid JSON:
{{
  "status": "Compliant or Partially Compliant or Non-Compliant",
  "comment": ""
}}
"""

    try:
        response = groq_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "system", "content": prompt}],
            temperature=0.2,
            max_tokens=300,
        )

        parsed = safe_parse_json(response.choices[0].message.content.strip())
        if parsed and isinstance(parsed, dict):
            return parsed

        return {
            "status": "Partially Compliant",
            "comment": "AI response could not be parsed correctly for notified body validation."
        }
    except Exception as e:
        return {
            "status": "Unavailable",
            "comment": f"AI notified body validation failed: {str(e)}"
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
# 5. GROQ AUDIT
# =========================================================
def build_groq_prompt(extracted_data: Dict, findings: List[Dict]) -> str:
    return f"""
You are a strict MDR 2017/745 regulatory auditor.

You are reviewing an EU Declaration of Conformity for a medical device.

Use the extracted data and the rule-based findings below to produce a strict audit assessment.

Rules:
- Missing MDR reference should lead to Non-Compliant
- Missing manufacturer identification should lead to Non-Compliant
- Missing device identification should lead to Non-Compliant
- Missing risk class should lead to Non-Compliant
- Missing signature should lead to Non-Compliant
- If class is IIa, IIb, or III and notified body is missing, this should lead to Non-Compliant
- Return JSON only
- Score must be on a 0 to 100 scale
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
            "recommendations": ["Review the declaration manually."]
        }
    except Exception as e:
        return {
            "status": "Partially Compliant",
            "score": 50,
            "summary": f"Groq audit unavailable: {str(e)}",
            "major_issues": ["Groq call failed"],
            "minor_issues": [],
            "recommendations": ["Review the declaration manually."]
        }


def compute_final_status(rule_status: str, llm_status: Optional[str], findings: List[Dict], final_score: float) -> str:
    critical_failure = any(
        f["section"] in {
            "MDR Reference",
            "Manufacturer Identification",
            "Device Identification",
            "Risk Class",
            "Signature",
            "Notified Body"
        } and f["status"] == "Non-Compliant"
        for f in findings
    )

    if critical_failure:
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
# 6. MAIN FUNCTION
# =========================================================
def audit_doc_certificate(text: str) -> Dict:
    text = normalize_text(text)

    regulation_reference = find_regulation_reference(text)
    manufacturer_name = find_manufacturer_name(text)
    manufacturer_address = find_manufacturer_address(text)
    authorized_representative = find_authorized_representative(text)
    device_name = find_device_name(text)
    model = find_model(text)
    udi = find_udi(text)
    risk_class = find_risk_class(text)
    notified_body_name = find_notified_body_name(text)
    notified_body_number = find_notified_body_number(text)
    standards = find_standards(text)
    issue_date = find_issue_date(text)
    signature_present = detect_signature_present(text)

    nb_validation = validate_notified_body(notified_body_name, notified_body_number)

    if nb_validation["local"]["status"] == "Unknown":
        nb_validation["ai"] = validate_notified_body_with_ai(
            notified_body_name,
            notified_body_number
        )

    findings = []

    findings.append({
        "section": "MDR Reference",
        "status": "Compliant" if regulation_reference == "REGULATION (EU) 2017/745" else "Non-Compliant",
        "comment": regulation_reference if regulation_reference else "MDR 2017/745 reference not detected."
    })

    findings.append({
        "section": "Manufacturer Identification",
        "status": "Compliant" if manufacturer_name else "Missing",
        "comment": manufacturer_name if manufacturer_name else "Manufacturer name not detected."
    })

    findings.append({
        "section": "Manufacturer Address",
        "status": "Compliant" if manufacturer_address else "Needs Review",
        "comment": manufacturer_address if manufacturer_address else "Manufacturer address not clearly detected."
    })

    device_identified = bool(device_name or model or udi)
    findings.append({
        "section": "Device Identification",
        "status": "Compliant" if device_identified else "Missing",
        "comment": f"Device: {device_name or 'N/A'} | Model: {model or 'N/A'} | UDI: {udi or 'N/A'}"
    })

    findings.append({
        "section": "Risk Class",
        "status": "Compliant" if risk_class else "Missing",
        "comment": risk_class if risk_class else "Risk class not detected."
    })

    if is_high_risk_device(risk_class):
        if notified_body_name and notified_body_number and nb_validation["local"]["known"]:
            nb_status = "Compliant"
            nb_comment = f"{notified_body_name} / {notified_body_number}"
        elif notified_body_name or notified_body_number:
            ai_nb_status = (nb_validation.get("ai") or {}).get("status")
            if ai_nb_status == "Compliant":
                nb_status = "Needs Review"
                nb_comment = f"Notified body plausible by AI but not matched locally: {notified_body_name or 'N/A'} / {notified_body_number or 'N/A'}"
            else:
                nb_status = "Non-Compliant"
                nb_comment = f"Incomplete or unrecognized notified body: {notified_body_name or 'N/A'} / {notified_body_number or 'N/A'}"
        else:
            nb_status = "Non-Compliant"
            nb_comment = "Notified body required for this class but not detected."
    else:
        if notified_body_name or notified_body_number:
            nb_status = "Needs Review"
            nb_comment = f"Notified body detected: {notified_body_name or 'N/A'} / {notified_body_number or 'N/A'}"
        else:
            nb_status = "Compliant"
            nb_comment = "No notified body required based on currently detected class."

    findings.append({
        "section": "Notified Body",
        "status": nb_status,
        "comment": nb_comment
    })

    findings.append({
        "section": "Applied Standards",
        "status": "Compliant" if standards else "Needs Review",
        "comment": ", ".join(standards) if standards else "No standards detected."
    })

    findings.append({
        "section": "Issue Date",
        "status": "Compliant" if issue_date else "Missing",
        "comment": issue_date if issue_date else "Issue date not detected."
    })

    findings.append({
        "section": "Signature",
        "status": "Compliant" if signature_present else "Non-Compliant",
        "comment": "Signature-related indication detected." if signature_present else "No signature indication detected."
    })

    findings.append({
        "section": "Authorized Representative",
        "status": "Compliant" if authorized_representative else "Needs Review",
        "comment": authorized_representative if authorized_representative else "Authorized representative not clearly detected."
    })

    extracted_data = {
        "manufacturer_name": manufacturer_name,
        "manufacturer_address": manufacturer_address,
        "authorized_representative": authorized_representative,
        "device_name": device_name,
        "model": model,
        "udi": udi,
        "risk_class": risk_class,
        "regulation_reference": regulation_reference,
        "notified_body_name": notified_body_name,
        "notified_body_number": notified_body_number,
        "standards": standards,
        "issue_date": issue_date,
        "signature_present": signature_present,
    }

    detailed_analysis = build_detailed_analysis(findings)

    rule_score = calculate_rule_score(findings)
    rule_status = determine_rule_status(findings, rule_score)

    llm_result = call_groq_audit(extracted_data, findings)

    if llm_result:
        llm_score_raw = llm_result.get("score", rule_score)

        if isinstance(llm_score_raw, (int, float)) and llm_score_raw <= 10:
            llm_score = llm_score_raw * 10
        else:
            llm_score = llm_score_raw

        llm_status = llm_result.get("status")
    else:
        llm_score = rule_score
        llm_status = None

    final_score = round((0.4 * rule_score) + (0.6 * llm_score), 2) if llm_result else rule_score

    critical_failure = any(
        f["section"] in {
            "MDR Reference",
            "Manufacturer Identification",
            "Device Identification",
            "Risk Class",
            "Signature",
            "Notified Body"
        } and f["status"] == "Non-Compliant"
        for f in findings
    )

    if llm_result and not critical_failure:
        if llm_status == "Compliant" and llm_score >= 90:
            final_score = max(final_score, llm_score)

    final_status = compute_final_status(rule_status, llm_status, findings, final_score)

    return {
        "document_type": "EU Declaration of Conformity",
        "audit_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "status": final_status,
        "score": final_score,
        "rule_score": rule_score,
        "llm_score": llm_score if llm_result else None,
        "data": extracted_data,
        "notified_body_validation": nb_validation,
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
    EU DECLARATION OF CONFORMITY

    Manufacturer: MEDTECH INNOVATION SARL
    Manufacturer Address: 12 Avenue de la Santé, 75013 Paris, France

    Authorized Representative: EURO REP SERVICES GmbH

    Device Name: Advanced Surgical Pump
    Model: ASP-200
    UDI-DI: 12345678901234

    Risk Class: Class IIb

    Regulation (EU) 2017/745 on Medical Devices

    Notified Body: BSI Group The Netherlands B.V.
    Notified Body Number: 2797

    Applied Standards: ISO 13485, ISO 14971, IEC 60601

    Date: 10 January 2026

    Signed by:
    Regulatory Affairs Director
    """

    result = audit_doc_certificate(sample_text)
    print(json.dumps(result, indent=2, ensure_ascii=False))