import os
import re
import json
from datetime import datetime
from typing import Optional, Dict, List
from dotenv import load_dotenv

load_dotenv()

USE_GROQ = os.getenv("USE_GROQ", "false").lower() == "true"
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

groq_client = None
if USE_GROQ and GROQ_API_KEY:
    try:
        from groq import Groq
        groq_client = Groq(api_key=GROQ_API_KEY)
    except Exception:
        groq_client = None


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
    "IMQ",
    "DNV",
]


def normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.strip() for line in text.split("\n")]
    lines = [line for line in lines if line]
    return "\n".join(lines)


def find_standard(text: str) -> Optional[str]:
    patterns = [
        r"\bISO\s*13485\s*:\s*2016\b",
        r"\bISO\s*13485\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(0).strip()
    return None


def find_certificate_body(text: str) -> Optional[str]:
    for body in RECOGNIZED_CERTIFICATION_BODIES:
        if re.search(rf"\b{re.escape(body)}\b", text, re.IGNORECASE):
            return body
    return None


def extract_field_by_label(text: str, labels: List[str]) -> Optional[str]:
    lines = text.split("\n")
    for line in lines:
        for label in labels:
            pattern = rf"^\s*{label}\s*:\s*(.+?)\s*$"
            match = re.search(pattern, line, re.IGNORECASE)
            if match:
                return match.group(1).strip()
    return None


def find_certificate_number(text: str) -> Optional[str]:
    return extract_field_by_label(
        text,
        [
            r"Certificate\s*No\.?",
            r"Certificate\s*Number",
            r"Certificat\s*No\.?",
            r"Certificat\s*N°",
            r"Registration\s*No\.?",
            r"Registration\s*Number",
        ],
    )


def find_company_name(text: str) -> Optional[str]:
    return extract_field_by_label(
        text,
        [
            r"Company",
            r"Company\s*Name",
            r"Issued\s*to",
            r"Awarded\s*to",
            r"Organisation",
            r"Organization",
        ],
    )


def find_scope(text: str) -> Optional[str]:
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if re.search(r"^\s*Scope(\s+of\s+certification)?\s*:\s*", line, re.IGNORECASE):
            first_line = re.sub(r"^\s*Scope(\s+of\s+certification)?\s*:\s*", "", line, flags=re.IGNORECASE).strip()
            scope_parts = [first_line] if first_line else []

            j = i + 1
            while j < len(lines):
                next_line = lines[j].strip()
                if re.match(
                    r"^(Certificate|Company|Address|Issued by|Issue Date|Expiry Date|Expiration Date|Valid until|Valid to)\b",
                    next_line,
                    re.IGNORECASE,
                ):
                    break
                scope_parts.append(next_line)
                j += 1

            scope = " ".join(part for part in scope_parts if part).strip()
            return scope if scope else None
    return None


def find_issue_date(text: str) -> Optional[str]:
    return extract_field_by_label(
        text,
        [
            r"Issue\s*Date",
            r"Date\s*of\s*Issue",
            r"Issued\s*on",
        ],
    )


def find_expiry_date(text: str) -> Optional[str]:
    return extract_field_by_label(
        text,
        [
            r"Expiry\s*Date",
            r"Expiration\s*Date",
            r"Valid\s*until",
            r"Valid\s*to",
        ],
    )


def parse_date_string(date_str: str) -> Optional[datetime]:
    date_formats = [
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%Y-%m-%d",
        "%d %B %Y",
        "%d %b %Y",
        "%B %d, %Y",
        "%b %d, %Y",
    ]
    for fmt in date_formats:
        try:
            return datetime.strptime(date_str.strip(), fmt)
        except ValueError:
            continue
    return None


def evaluate_scope(scope: Optional[str]) -> Dict[str, str]:
    if not scope:
        return {
            "status": "Missing",
            "severity": "Major",
            "comment": "No scope of certification was detected.",
            "recommendation": "Add or verify the scope in the certificate."
        }

    medical_keywords = [
        "medical device",
        "medical devices",
        "design",
        "development",
        "manufacture",
        "production",
        "distribution",
        "sterilization",
        "quality management system",
    ]

    found = any(keyword in scope.lower() for keyword in medical_keywords)

    if found:
        return {
            "status": "Compliant",
            "severity": "Low",
            "comment": "The scope appears relevant to medical devices or associated activities.",
            "recommendation": "No action needed."
        }

    return {
        "status": "Needs Review",
        "severity": "Medium",
        "comment": "A scope was detected but it does not clearly mention medical devices or regulated activities.",
        "recommendation": "Review whether the scope really covers the concerned device activities."
    }


def check_validity(expiry_date_str: Optional[str]) -> Dict[str, str]:
    if not expiry_date_str:
        return {
            "status": "Missing",
            "severity": "Major",
            "comment": "No expiry/validity date was detected.",
            "recommendation": "Verify that the certificate includes a validity date."
        }

    parsed = parse_date_string(expiry_date_str)
    if not parsed:
        return {
            "status": "Needs Review",
            "severity": "Medium",
            "comment": f"An expiry date was detected ('{expiry_date_str}') but could not be parsed automatically.",
            "recommendation": "Check the date format manually."
        }

    today = datetime.today()
    if parsed.date() >= today.date():
        return {
            "status": "Compliant",
            "severity": "Low",
            "comment": f"The certificate appears valid until {parsed.strftime('%Y-%m-%d')}.",
            "recommendation": "No action needed."
        }

    return {
        "status": "Non-Compliant",
        "severity": "Critical",
        "comment": f"The certificate appears expired since {parsed.strftime('%Y-%m-%d')}.",
        "recommendation": "Obtain a valid current ISO 13485 certificate."
    }


def build_finding(section: str, status: str, severity: str, comment: str, recommendation: str) -> Dict[str, str]:
    return {
        "section": section,
        "status": status,
        "severity": severity,
        "comment": comment,
        "recommendation": recommendation,
    }


def calculate_score(findings: List[Dict[str, str]]) -> float:
    weights = {
        "Compliant": 1.0,
        "Needs Review": 0.5,
        "Missing": 0.0,
        "Non-Compliant": 0.0,
    }

    if not findings:
        return 0.0

    total = sum(weights.get(f["status"], 0.0) for f in findings)
    score = (total / len(findings)) * 100
    return round(score, 2)


def generate_llm_narrative(data: Dict) -> Optional[str]:
    if not groq_client:
        return None

    prompt = f"""
You are a senior medical device regulatory auditor.

Based on the structured ISO 13485 certificate audit result below, write a short professional audit narrative.

Return plain text only.

Structured audit result:
{json.dumps(data, indent=2, ensure_ascii=False)}
"""

    try:
        response = groq_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=700,
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        return f"LLM analysis unavailable: {str(e)}"


def audit_iso13485_certificate(certificate_text: str) -> Dict:
    cleaned_text = normalize_text(certificate_text)
    findings = []

    standard = find_standard(cleaned_text)
    cert_body = find_certificate_body(cleaned_text)
    cert_number = find_certificate_number(cleaned_text)
    company_name = find_company_name(cleaned_text)
    scope = find_scope(cleaned_text)
    issue_date = find_issue_date(cleaned_text)
    expiry_date = find_expiry_date(cleaned_text)

    if standard:
        findings.append(build_finding(
            "ISO Standard",
            "Compliant",
            "Low",
            f"Detected standard: {standard}.",
            "No action needed."
        ))
    else:
        findings.append(build_finding(
            "ISO Standard",
            "Missing",
            "Critical",
            "ISO 13485 was not clearly detected.",
            "Verify that the certificate explicitly mentions ISO 13485:2016."
        ))

    if cert_body:
        findings.append(build_finding(
            "Certification Body",
            "Compliant",
            "Low",
            f"Recognized certification body detected: {cert_body}.",
            "No action needed."
        ))
    else:
        findings.append(build_finding(
            "Certification Body",
            "Needs Review",
            "Major",
            "No recognized certification body was detected automatically.",
            "Check whether the issuing body is legitimate and recognized."
        ))

    if cert_number:
        findings.append(build_finding(
            "Certificate Number",
            "Compliant",
            "Low",
            f"Certificate number detected: {cert_number}.",
            "No action needed."
        ))
    else:
        findings.append(build_finding(
            "Certificate Number",
            "Missing",
            "Major",
            "No certificate number was detected.",
            "Verify the certificate identification number."
        ))

    if company_name:
        findings.append(build_finding(
            "Certified Company",
            "Compliant",
            "Low",
            f"Certified organization detected: {company_name}.",
            "No action needed."
        ))
    else:
        findings.append(build_finding(
            "Certified Company",
            "Missing",
            "Major",
            "No company/organization name was clearly detected.",
            "Verify the certified legal manufacturer name."
        ))

    scope_result = evaluate_scope(scope)
    findings.append(build_finding(
        "Scope of Certification",
        scope_result["status"],
        scope_result["severity"],
        scope_result["comment"],
        scope_result["recommendation"]
    ))

    if issue_date:
        findings.append(build_finding(
            "Issue Date",
            "Compliant",
            "Low",
            f"Issue date detected: {issue_date}.",
            "No action needed."
        ))
    else:
        findings.append(build_finding(
            "Issue Date",
            "Needs Review",
            "Medium",
            "No issue date was detected automatically.",
            "Check whether the issue date is present and readable."
        ))

    validity_result = check_validity(expiry_date)
    findings.append(build_finding(
        "Certificate Validity",
        validity_result["status"],
        validity_result["severity"],
        validity_result["comment"],
        validity_result["recommendation"]
    ))

    result = {
        "document_type": "ISO 13485 Certificate",
        "global_score": calculate_score(findings),
        "summary": (
            f"ISO 13485 certificate compliance analysis completed. "
            f"{sum(1 for f in findings if f['status'] == 'Compliant')} compliant items detected out of {len(findings)} checks."
        ),
        "extracted_fields": {
            "standard": standard,
            "certification_body": cert_body,
            "certificate_number": cert_number,
            "company_name": company_name,
            "scope": scope,
            "issue_date": issue_date,
            "expiry_date": expiry_date,
        },
        "findings": findings,
    }

    llm_narrative = generate_llm_narrative(result)
    if llm_narrative:
        result["llm_narrative"] = llm_narrative

    return result


if __name__ == "__main__":
    sample_certificate_text = """
    ISO 13485:2016 Certificate

    Company: Example MedTech Ltd
    Address: Berlin, Germany

    Scope:
    Design and manufacture of medical devices.

    Certificate Number: MD-45872

    Issued by: BSI

    Issue Date: 2024-02-10
    Expiry Date: 2027-02-10
    """

    result = audit_iso13485_certificate(sample_certificate_text)

    print("\n===== AUDIT RESULT =====\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))
