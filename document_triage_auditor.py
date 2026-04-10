import os
import re
import json
from datetime import datetime
from typing import Dict, List, Optional
from dotenv import load_dotenv

load_dotenv()

# =========================================================
# 0. GROQ CONFIG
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
# 1. REFERENCE DATA
# =========================================================
DOCUMENT_TYPE_PATTERNS = {
    "ISO 13485 Certificate": [
        r"\biso\s*13485\b",
        r"\bcertificate of registration\b",
        r"\bmanagement system\b",
    ],
    "CE Certificate": [
        r"\beu quality management system certificate\b",
        r"\bce certificate\b",
        r"\beu technical documentation assessment certificate\b",
        r"\bannex ix\b",
        r"\bannex xi\b",
    ],
    "EU Declaration of Conformity": [
        r"\beu declaration of conformity\b",
        r"\bdeclaration of conformity\b",
    ],
    "Technical File": [
        r"\btechnical file\b",
        r"\btechnical documentation\b",
        r"\bdevice description\b",
        r"\bdesign and manufacturing\b",
    ],
    "Clinical Evaluation Report": [
        r"\bclinical evaluation report\b",
        r"\bclinical evaluation\b",
        r"\bcer\b",
        r"\bstate of the art\b",
    ],
    "Risk Management File": [
        r"\brisk management file\b",
        r"\brisk management plan\b",
        r"\brisk estimation\b",
        r"\bresidual risk\b",
    ],
    "GSPR Checklist": [
        r"\bgspr checklist\b",
        r"\bannex i\b",
        r"\bgeneral safety and performance requirements\b",
        r"\bconformity method\b",
        r"\bevidence\b",
    ],
    "Instructions for Use (IFU)": [
        r"\binstructions for use\b",
        r"\bifu\b",
        r"\bwarnings and precautions\b",
        r"\bcontraindications\b",
        r"\bindications for use\b",
    ],
}

REQUIRED_CORE_DOCUMENTS = [
    "Technical File",
    "Clinical Evaluation Report",
    "Risk Management File",
    "GSPR Checklist",
    "Instructions for Use (IFU)",
]

OPTIONAL_SUPPORTING_DOCUMENTS = [
    "ISO 13485 Certificate",
    "CE Certificate",
    "EU Declaration of Conformity",
]


# =========================================================
# 2. HELPERS
# =========================================================
def normalize_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\xa0", " ")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    lines = [line for line in lines if line]
    return "\n".join(lines)


def normalize_value(value) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return " ".join(str(v) for v in value if v is not None).strip().lower()
    return str(value).strip().lower()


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


def find_field(pattern: str, text: str) -> Optional[str]:
    match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE | re.DOTALL)
    return match.group(1).strip() if match else None


def any_present(values: List[Optional[str]]) -> bool:
    return any(normalize_value(v) for v in values)


def values_match(values: List[Optional[str]]) -> bool:
    cleaned = [normalize_value(v) for v in values if normalize_value(v)]
    if len(cleaned) <= 1:
        return True
    return len(set(cleaned)) == 1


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
# 3. EXTRACTION
# =========================================================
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
        r"catalog(?:ue)? number\s*:\s*([^\n]+)",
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


def find_manufacturer(text: str) -> Optional[str]:
    patterns = [
        r"manufacturer\s*:\s*([^\n]+)",
        r"legal manufacturer\s*:\s*([^\n]+)",
        r"manufactured by\s*:\s*([^\n]+)",
        r"company name\s*:\s*([^\n]+)",
    ]
    for pattern in patterns:
        value = find_field(pattern, text)
        if value:
            return value
    return None


def find_intended_purpose(text: str) -> Optional[str]:
    patterns = [
        r"intended purpose\s*:\s*([^\n]+)",
        r"intended use\s*:\s*([^\n]+)",
        r"purpose\s*:\s*([^\n]+)",
        r"indications for use\s*:\s*([^\n]+)",
    ]
    for pattern in patterns:
        value = find_field(pattern, text)
        if value:
            return value
    return None


def extract_document_identity(text: str) -> Dict:
    return {
        "device_name": find_device_name(text),
        "model": find_model(text),
        "udi": find_udi(text),
        "manufacturer": find_manufacturer(text),
        "intended_purpose": find_intended_purpose(text),
    }


# =========================================================
# 4. DOCUMENT TYPE DETECTION
# =========================================================
def detect_document_type_scores(text: str) -> Dict[str, int]:
    scores = {}
    for doc_type, patterns in DOCUMENT_TYPE_PATTERNS.items():
        score = 0
        for pattern in patterns:
            if re.search(pattern, text, re.IGNORECASE):
                score += 1
        scores[doc_type] = score
    return scores


def detect_document_type(text: str) -> Dict:
    scores = detect_document_type_scores(text)
    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)

    best_type, best_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0

    if best_score == 0:
        status = "Unknown"
        detected_type = "Unknown"
        comment = "Document type could not be identified by rule-based detection."
    elif best_score == second_score and best_score > 0:
        status = "Needs Review"
        detected_type = best_type
        comment = "Document type detection is ambiguous and requires manual review."
    else:
        status = "Compliant"
        detected_type = best_type
        comment = f"Document type detected as {best_type}."

    return {
        "status": status,
        "document_type": detected_type,
        "score_details": scores,
        "comment": comment,
    }


# =========================================================
# 5. DOSSIER CHECKS
# =========================================================
def check_required_documents(detected_document_types: List[str]) -> Dict:
    unique_types = unique_keep_order(detected_document_types)
    missing_core = [doc for doc in REQUIRED_CORE_DOCUMENTS if doc not in unique_types]
    present_core = [doc for doc in REQUIRED_CORE_DOCUMENTS if doc in unique_types]

    if not missing_core:
        status = "Compliant"
        comment = "All required core dossier documents are present."
    elif len(missing_core) <= 2:
        status = "Needs Review"
        comment = f"Some required core documents are missing: {', '.join(missing_core)}."
    else:
        status = "Non-Compliant"
        comment = f"Multiple required core documents are missing: {', '.join(missing_core)}."

    return {
        "status": status,
        "present_core_documents": present_core,
        "missing_core_documents": missing_core,
        "comment": comment,
    }


def check_device_name_consistency(documents_data: List[Dict]) -> Dict:
    values = [doc.get("device_name") for doc in documents_data]
    if not any_present(values):
        return {
            "status": "Needs Review",
            "comment": "Device name is not sufficiently available across documents."
        }

    if values_match(values):
        return {
            "status": "Compliant",
            "comment": "Device name is consistent across documents."
        }

    return {
        "status": "Non-Compliant",
        "comment": "Device name is inconsistent across documents."
    }


def check_model_consistency(documents_data: List[Dict]) -> Dict:
    values = [doc.get("model") for doc in documents_data]
    if not any_present(values):
        return {
            "status": "Needs Review",
            "comment": "Model is not sufficiently available across documents."
        }

    if values_match(values):
        return {
            "status": "Compliant",
            "comment": "Model is consistent across documents."
        }

    return {
        "status": "Non-Compliant",
        "comment": "Model is inconsistent across documents."
    }


def check_udi_consistency(documents_data: List[Dict]) -> Dict:
    values = [doc.get("udi") for doc in documents_data]
    if not any_present(values):
        return {
            "status": "Needs Review",
            "comment": "UDI is not sufficiently available across documents."
        }

    if values_match(values):
        return {
            "status": "Compliant",
            "comment": "UDI is consistent across documents."
        }

    return {
        "status": "Non-Compliant",
        "comment": "UDI is inconsistent across documents."
    }


def check_manufacturer_consistency(documents_data: List[Dict]) -> Dict:
    values = [doc.get("manufacturer") for doc in documents_data]
    if not any_present(values):
        return {
            "status": "Needs Review",
            "comment": "Manufacturer is not sufficiently available across documents."
        }

    if values_match(values):
        return {
            "status": "Compliant",
            "comment": "Manufacturer is consistent across documents."
        }

    return {
        "status": "Non-Compliant",
        "comment": "Manufacturer is inconsistent across documents."
    }


def check_intended_purpose_consistency(documents_data: List[Dict]) -> Dict:
    values = [doc.get("intended_purpose") for doc in documents_data]
    present = [normalize_value(v) for v in values if normalize_value(v)]

    if not present:
        return {
            "status": "Needs Review",
            "comment": "Intended purpose is not sufficiently available across documents."
        }

    if values_match(values):
        return {
            "status": "Compliant",
            "comment": "Intended purpose is consistent across documents."
        }

    return {
        "status": "Non-Compliant",
        "comment": "Intended purpose is inconsistent across documents."
    }


def build_findings(
    triaged_documents: List[Dict],
    completeness_result: Dict,
    identity_checks: Dict[str, Dict]
) -> List[Dict]:
    findings = []

    findings.append({
        "requirement": "Required Document Set",
        "status": completeness_result["status"],
        "comment": completeness_result["comment"]
    })

    for check_name, result in identity_checks.items():
        findings.append({
            "requirement": check_name,
            "status": result["status"],
            "comment": result["comment"]
        })

    unknown_docs = [d for d in triaged_documents if d["document_detection"]["document_type"] == "Unknown"]
    ambiguous_docs = [d for d in triaged_documents if d["document_detection"]["status"] == "Needs Review"]

    if unknown_docs:
        findings.append({
            "requirement": "Document Type Recognition",
            "status": "Non-Compliant",
            "comment": f"{len(unknown_docs)} document(s) could not be classified."
        })
    elif ambiguous_docs:
        findings.append({
            "requirement": "Document Type Recognition",
            "status": "Needs Review",
            "comment": f"{len(ambiguous_docs)} document(s) have ambiguous document type detection."
        })
    else:
        findings.append({
            "requirement": "Document Type Recognition",
            "status": "Compliant",
            "comment": "All provided documents were classified successfully."
        })

    return findings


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
    critical_requirements = {
        "Required Document Set",
        "Model Consistency",
        "Document Type Recognition",
    }

    if any(
        f["requirement"] in critical_requirements and f["status"] in ["Missing", "Non-Compliant"]
        for f in findings
    ):
        return "Non-Compliant"

    if score >= 85:
        return "Compliant"
    elif score >= 60:
        return "Partially Compliant"
    return "Non-Compliant"


def build_detailed_analysis(findings: List[Dict]) -> Dict:
    analysis = {
        "critical_issues": [],
        "major_issues": [],
        "minor_issues": [],
        "strengths": []
    }

    for f in findings:
        if f["status"] == "Non-Compliant":
            analysis["critical_issues"].append(f["requirement"])
        elif f["status"] == "Missing":
            analysis["major_issues"].append(f["requirement"])
        elif f["status"] == "Needs Review":
            analysis["minor_issues"].append(f["requirement"])
        elif f["status"] == "Compliant":
            analysis["strengths"].append(f["requirement"])

    return analysis


# =========================================================
# 6. GROQ AUDIT
# =========================================================
def build_groq_prompt(triaged_documents: List[Dict], findings: List[Dict]) -> str:
    return f"""
You are a senior medical device regulatory dossier triage auditor.

You are reviewing an intake package of medical device documents.

Your tasks:
- confirm whether each document appears correctly classified
- assess whether the dossier is complete enough for downstream audit
- assess whether the documents appear to relate to the same device/model
- provide a professional triage conclusion

Rules:
- Missing multiple core documents should lead to Non-Compliant
- Model inconsistency should lead to Non-Compliant
- Unknown document types should lead to Non-Compliant
- Ambiguous document types should lead to Partially Compliant or Needs Review
- Return JSON only
- Score must be on a 0 to 100 scale
- Do not use markdown
- Do not use triple backticks

IMPORTANT:
- Even if the dossier is acceptable, do not leave arrays empty.
- If there are no major issues, return at least: ["No major triage issue detected."]
- If there are no minor issues, return at least: ["No minor triage issue detected, but continued review is recommended."]
- Always provide at least 2 recommendations.

Triaged documents:
{json.dumps(triaged_documents, indent=2, ensure_ascii=False)}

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


def call_groq_audit(triaged_documents: List[Dict], findings: List[Dict]) -> Optional[Dict]:
    if not groq_client:
        return None

    prompt = build_groq_prompt(triaged_documents, findings)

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
            if not parsed.get("major_issues"):
                parsed["major_issues"] = ["No major triage issue detected."]
            if not parsed.get("minor_issues"):
                parsed["minor_issues"] = [
                    "No minor triage issue detected, but continued review is recommended."
                ]
            if not parsed.get("recommendations"):
                parsed["recommendations"] = [
                    "Ensure each uploaded document is routed to the correct auditor before regulatory assessment.",
                    "Confirm that all core dossier documents relate to the same device identity, model, and intended purpose."
                ]
            return parsed

        return {
            "status": "Partially Compliant",
            "score": 50,
            "summary": "Groq response could not be parsed correctly.",
            "major_issues": ["Could not parse Groq JSON response"],
            "minor_issues": ["AI result format requires manual review."],
            "recommendations": [
                "Review the triage results manually.",
                "Verify the AI response formatting constraints."
            ]
        }

    except Exception as e:
        return {
            "status": "Partially Compliant",
            "score": 50,
            "summary": f"Groq audit unavailable: {str(e)}",
            "major_issues": ["Groq call failed"],
            "minor_issues": ["AI assessment unavailable."],
            "recommendations": [
                "Review the triage results manually.",
                "Verify Groq API configuration."
            ]
        }


def compute_final_status(rule_status: str, llm_status: Optional[str], findings: List[Dict], final_score: float) -> str:
    critical_failure = any(
        f["requirement"] in {
            "Required Document Set",
            "Model Consistency",
            "Document Type Recognition",
        } and f["status"] in ["Missing", "Non-Compliant"]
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
# 7. MAIN FUNCTION
# =========================================================
def audit_document_triage(documents: List[Dict[str, str]]) -> Dict:
    """
    Expected input:
    documents = [
        {"filename": "tf.txt", "text": "..."},
        {"filename": "rmf.txt", "text": "..."},
        ...
    ]
    """

    triaged_documents = []

    for idx, doc in enumerate(documents, start=1):
        filename = doc.get("filename", f"document_{idx}")
        raw_text = doc.get("text", "")
        text = normalize_text(raw_text)

        detection = detect_document_type(text)
        identity = extract_document_identity(text)

        triaged_documents.append({
            "filename": filename,
            "document_detection": detection,
            "identity": identity,
        })

    detected_document_types = [
        doc["document_detection"]["document_type"]
        for doc in triaged_documents
        if doc["document_detection"]["document_type"] != "Unknown"
    ]

    identities = [doc["identity"] for doc in triaged_documents]

    completeness_result = check_required_documents(detected_document_types)

    identity_checks = {
        "Device Name Consistency": check_device_name_consistency(identities),
        "Model Consistency": check_model_consistency(identities),
        "UDI Consistency": check_udi_consistency(identities),
        "Manufacturer Consistency": check_manufacturer_consistency(identities),
        "Intended Purpose Consistency": check_intended_purpose_consistency(identities),
    }

    findings = build_findings(
        triaged_documents=triaged_documents,
        completeness_result=completeness_result,
        identity_checks=identity_checks,
    )

    detailed_analysis = build_detailed_analysis(findings)
    rule_score = calculate_rule_score(findings)
    rule_status = determine_rule_status(findings, rule_score)

    llm_result = call_groq_audit(triaged_documents, findings)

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
    final_status = compute_final_status(rule_status, llm_status, findings, final_score)

    if llm_result and llm_status == "Compliant" and llm_score >= 90:
        critical_failure = any(
            f["requirement"] in {
                "Required Document Set",
                "Model Consistency",
                "Document Type Recognition",
            } and f["status"] in ["Missing", "Non-Compliant"]
            for f in findings
        )
        if not critical_failure:
            final_score = max(final_score, llm_score)
            final_status = compute_final_status(rule_status, llm_status, findings, final_score)

    if llm_result:
        summary = llm_result.get("summary", f"{final_status} - Score {final_score}/100")
    else:
        if detailed_analysis["critical_issues"]:
            summary = "Critical triage issues were detected in the dossier intake package."
        elif detailed_analysis["major_issues"]:
            summary = "Some major intake gaps were detected and require correction."
        else:
            summary = f"{final_status} - Score {final_score}/100"

    return {
        "document_type": "Document Triage Audit",
        "audit_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "status": final_status,
        "score": final_score,
        "rule_score": rule_score,
        "llm_score": llm_score if llm_result else None,
        "data": {
            "documents_received": len(documents),
            "documents_triaged": len(triaged_documents),
            "detected_document_types": detected_document_types,
            "required_core_documents": REQUIRED_CORE_DOCUMENTS,
            "optional_supporting_documents": OPTIONAL_SUPPORTING_DOCUMENTS,
            "missing_core_documents": completeness_result["missing_core_documents"],
        },
        "triaged_documents": triaged_documents,
        "findings": findings,
        "detailed_analysis": detailed_analysis,
        "llm_audit": llm_result,
        "summary": summary,
    }


# =========================================================
# 8. EXAMPLE USAGE
# =========================================================
if __name__ == "__main__":
    sample_documents = [
        {
            "filename": "technical_file.txt",
            "text": """
            TECHNICAL FILE

            Device Name: Smart Infusion Pump
            Model: SIP-900
            UDI-DI: 12345678901234
            Manufacturer: MedTech Innovation SARL

            Intended Purpose:
            The device is intended for controlled infusion of fluids in hospital environments.

            Regulation (EU) 2017/745
            Risk Class: Class IIb

            Device Description:
            Active medical device intended for professional healthcare use.

            Design and Manufacturing:
            Manufacturing flow and supplier controls are included.
            """
        },
        {
            "filename": "rmf.txt",
            "text": """
            RISK MANAGEMENT FILE

            Device Name: Smart Infusion Pump
            Model: SIP-900
            Manufacturer: MedTech Innovation SARL

            Intended Purpose:
            The device is intended for controlled infusion of fluids in hospital environments.

            Risk Management Plan:
            The risk management process is established according to ISO 14971.
            """
        },
        {
            "filename": "ifu.txt",
            "text": """
            INSTRUCTIONS FOR USE

            Device Name: Smart Infusion Pump
            Model: SIP-900
            Manufacturer: MedTech Innovation SARL

            Intended Purpose:
            This device is intended for controlled infusion of fluids in hospital environments.

            Warnings and Precautions:
            Read all instructions before use.
            """
        },
    ]

    result = audit_document_triage(sample_documents)
    print(json.dumps(result, indent=2, ensure_ascii=False))