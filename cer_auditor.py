import os
import re
import json
from datetime import datetime
from typing import Optional, Dict, List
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
KNOWN_MDR_REFERENCES = [
    "REGULATION (EU) 2017/745",
    "EU 2017/745",
    "MDR 2017/745",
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

KNOWN_STANDARDS = [
    "MEDDEV 2.7/1",
    "MEDDEV 2.7/1 REVISION 4",
    "ISO 14971",
    "ISO 14155",
    "MDR 2017/745",
]

CER_REQUIRED_SECTIONS = [
    "device_identification",
    "intended_purpose",
    "clinical_background",
    "state_of_the_art",
    "clinical_data",
    "literature_review",
    "benefit_risk",
    "conclusion",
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


def contains_any(text: str, keywords: List[str]) -> bool:
    lower = text.lower()
    return any(k.lower() in lower for k in keywords)


# =========================================================
# 3. EXTRACTION
# =========================================================
def find_regulation_reference(text: str) -> Optional[str]:
    upper_text = text.upper()
    for ref in KNOWN_MDR_REFERENCES:
        if ref in upper_text:
            return "REGULATION (EU) 2017/745"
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
        r"catalog(?:ue)? number\s*:\s*([^\n]+)",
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


def find_standards(text: str) -> List[str]:
    found = []
    upper_text = text.upper()

    for standard in KNOWN_STANDARDS:
        if standard.upper() in upper_text:
            found.append(standard)

    extra = find_all_matches(r"\b(?:ISO|IEC|MEDDEV)\s*[A-Z0-9\./\- ]+\b", text)
    found.extend(extra)

    return unique_keep_order(found)


def detect_clinical_background(text: str) -> bool:
    keywords = [
        "clinical background",
        "background",
        "medical condition",
        "clinical context",
        "disease",
        "therapy context",
    ]
    return contains_any(text, keywords)


def detect_state_of_the_art(text: str) -> bool:
    keywords = [
        "state of the art",
        "current knowledge",
        "available alternatives",
        "clinical practice",
        "benchmark",
        "comparator",
    ]
    return contains_any(text, keywords)


def detect_clinical_data(text: str) -> bool:
    keywords = [
        "clinical data",
        "clinical evidence",
        "clinical study",
        "clinical investigation",
        "post-market clinical data",
        "real world data",
        "performance data",
    ]
    return contains_any(text, keywords)


def detect_literature_review(text: str) -> bool:
    keywords = [
        "literature review",
        "bibliography",
        "publication",
        "published study",
        "scientific literature",
        "database search",
    ]
    return contains_any(text, keywords)


def detect_equivalence(text: str) -> bool:
    keywords = [
        "equivalence",
        "equivalent device",
        "substantial equivalence",
        "comparison with",
    ]
    return contains_any(text, keywords)


def detect_benefit_risk(text: str) -> bool:
    keywords = [
        "benefit-risk",
        "benefit / risk",
        "benefit risk",
        "residual risk",
        "clinical benefit",
        "favorable benefit",
    ]
    return contains_any(text, keywords)


def detect_conclusion(text: str) -> bool:
    keywords = [
        "conclusion",
        "final conclusion",
        "clinical conclusion",
        "the device is safe",
        "the device performs as intended",
    ]
    return contains_any(text, keywords)


def detect_pms_pmcf(text: str) -> bool:
    keywords = [
        "pms",
        "post-market surveillance",
        "pmcf",
        "post-market clinical follow-up",
        "vigilance",
    ]
    return contains_any(text, keywords)


def detect_evaluator_identity(text: str) -> bool:
    keywords = [
        "evaluator",
        "author",
        "reviewer",
        "clinical evaluator",
        "qualified evaluator",
        "signature",
    ]
    return contains_any(text, keywords)


# =========================================================
# 4. RULE-BASED AUDIT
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
        "MDR Reference",
        "Device Identification",
        "Intended Purpose",
        "Clinical Data",
        "Benefit-Risk Evaluation",
        "Clinical Conclusion",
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
You are a strict MDR 2017/745 clinical evaluation auditor.

You are reviewing a Clinical Evaluation Report (CER) for a medical device.

Use the extracted data and the rule-based findings below to produce a strict audit assessment.

Rules:
- Missing device identification should lead to Non-Compliant
- Missing intended purpose should lead to Non-Compliant
- Missing clinical data should lead to Non-Compliant
- Missing benefit-risk evaluation should lead to Non-Compliant
- Missing clinical conclusion should lead to Non-Compliant
- Missing MDR reference should lead to Partially Compliant or Non-Compliant depending on context
- Return JSON only
- Score must be on a 0 to 100 scale
- Do not use markdown
- Do not use triple backticks

IMPORTANT:
- Even if the CER is compliant, do not leave arrays empty.
- If there are no major issues, return at least: ["No major non-conformity detected."]
- If there are no minor issues, return at least: ["No minor issue detected, but continued clinical review is recommended."]
- Always provide at least 2 recommendations.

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
            if not parsed.get("major_issues"):
                parsed["major_issues"] = ["No major non-conformity detected."]
            if not parsed.get("minor_issues"):
                parsed["minor_issues"] = [
                    "No minor issue detected, but continued clinical review is recommended."
                ]
            if not parsed.get("recommendations"):
                parsed["recommendations"] = [
                    "Maintain traceability between the CER, risk management file, and technical documentation.",
                    "Ensure the CER is periodically updated with PMS and PMCF data."
                ]
            return parsed

        return {
            "status": "Partially Compliant",
            "score": 50,
            "summary": "Groq response could not be parsed correctly.",
            "major_issues": ["Could not parse Groq JSON response"],
            "minor_issues": ["AI result format requires manual review."],
            "recommendations": [
                "Review the CER manually.",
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
                "Review the CER manually.",
                "Verify Groq API configuration."
            ]
        }


def compute_final_status(rule_status: str, llm_status: Optional[str], findings: List[Dict], final_score: float) -> str:
    critical_failure = any(
        f["section"] in {
            "Device Identification",
            "Intended Purpose",
            "Clinical Data",
            "Benefit-Risk Evaluation",
            "Clinical Conclusion",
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
# 6. MAIN FUNCTION
# =========================================================
def audit_cer(text: str) -> Dict:
    text = normalize_text(text)

    regulation_reference = find_regulation_reference(text)
    device_name = find_device_name(text)
    model = find_model(text)
    intended_purpose = find_intended_purpose(text)
    risk_class = find_risk_class(text)
    standards = find_standards(text)

    has_clinical_background = detect_clinical_background(text)
    has_state_of_the_art = detect_state_of_the_art(text)
    has_clinical_data = detect_clinical_data(text)
    has_literature_review = detect_literature_review(text)
    has_equivalence = detect_equivalence(text)
    has_benefit_risk = detect_benefit_risk(text)
    has_conclusion = detect_conclusion(text)
    has_pms_pmcf = detect_pms_pmcf(text)
    has_evaluator_identity = detect_evaluator_identity(text)

    findings = []

    findings.append({
        "section": "MDR Reference",
        "status": "Compliant" if regulation_reference else "Needs Review",
        "comment": regulation_reference if regulation_reference else "MDR 2017/745 reference not clearly detected."
    })

    device_identified = bool(device_name or model)
    findings.append({
        "section": "Device Identification",
        "status": "Compliant" if device_identified else "Missing",
        "comment": f"Device: {device_name or 'N/A'} | Model: {model or 'N/A'}"
    })

    findings.append({
        "section": "Intended Purpose",
        "status": "Compliant" if intended_purpose else "Missing",
        "comment": intended_purpose if intended_purpose else "Intended purpose not detected."
    })

    findings.append({
        "section": "Risk Classification",
        "status": "Compliant" if risk_class else "Needs Review",
        "comment": risk_class if risk_class else "Risk class not clearly detected."
    })

    findings.append({
        "section": "Clinical Background",
        "status": "Compliant" if has_clinical_background else "Needs Review",
        "comment": "Clinical background section detected." if has_clinical_background else "Clinical background not clearly detected."
    })

    findings.append({
        "section": "State of the Art",
        "status": "Compliant" if has_state_of_the_art else "Needs Review",
        "comment": "State of the art section detected." if has_state_of_the_art else "State of the art not clearly detected."
    })

    findings.append({
        "section": "Clinical Data",
        "status": "Compliant" if has_clinical_data else "Missing",
        "comment": "Clinical data evidence detected." if has_clinical_data else "Clinical data section not detected."
    })

    findings.append({
        "section": "Literature Review",
        "status": "Compliant" if has_literature_review else "Needs Review",
        "comment": "Literature review detected." if has_literature_review else "Literature review not clearly detected."
    })

    findings.append({
        "section": "Equivalence Assessment",
        "status": "Compliant" if has_equivalence else "Needs Review",
        "comment": "Equivalence discussion detected." if has_equivalence else "Equivalence not clearly discussed or not applicable."
    })

    findings.append({
        "section": "Benefit-Risk Evaluation",
        "status": "Compliant" if has_benefit_risk else "Missing",
        "comment": "Benefit-risk evaluation detected." if has_benefit_risk else "Benefit-risk evaluation not detected."
    })

    findings.append({
        "section": "Clinical Conclusion",
        "status": "Compliant" if has_conclusion else "Missing",
        "comment": "Clinical conclusion detected." if has_conclusion else "Clinical conclusion not detected."
    })

    findings.append({
        "section": "PMS and PMCF Integration",
        "status": "Compliant" if has_pms_pmcf else "Needs Review",
        "comment": "PMS / PMCF integration detected." if has_pms_pmcf else "PMS / PMCF integration not clearly detected."
    })

    findings.append({
        "section": "Evaluator Identification",
        "status": "Compliant" if has_evaluator_identity else "Needs Review",
        "comment": "Evaluator / author identification detected." if has_evaluator_identity else "Evaluator identity or qualification not clearly detected."
    })

    findings.append({
        "section": "Applicable Standards / Guidance",
        "status": "Compliant" if standards else "Needs Review",
        "comment": ", ".join(standards) if standards else "No standards or guidance references clearly detected."
    })

    extracted_data = {
        "regulation_reference": regulation_reference,
        "device_name": device_name,
        "model": model,
        "intended_purpose": intended_purpose,
        "risk_class": risk_class,
        "standards": standards,
        "has_clinical_background": has_clinical_background,
        "has_state_of_the_art": has_state_of_the_art,
        "has_clinical_data": has_clinical_data,
        "has_literature_review": has_literature_review,
        "has_equivalence": has_equivalence,
        "has_benefit_risk": has_benefit_risk,
        "has_conclusion": has_conclusion,
        "has_pms_pmcf": has_pms_pmcf,
        "has_evaluator_identity": has_evaluator_identity,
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
            "Device Identification",
            "Intended Purpose",
            "Clinical Data",
            "Benefit-Risk Evaluation",
            "Clinical Conclusion",
        } and f["status"] in ["Missing", "Non-Compliant"]
        for f in findings
    )

    if llm_result and not critical_failure:
        if llm_status == "Compliant" and llm_score >= 90:
            final_score = max(final_score, llm_score)

    final_status = compute_final_status(rule_status, llm_status, findings, final_score)

    return {
        "document_type": "Clinical Evaluation Report",
        "audit_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "status": final_status,
        "score": final_score,
        "rule_score": rule_score,
        "llm_score": llm_score if llm_result else None,
        "data": extracted_data,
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
    CLINICAL EVALUATION REPORT

    Device Name: Smart Infusion Pump
    Model: SIP-900

    Intended Purpose:
    The device is intended for controlled infusion of fluids in hospital environments.

    Regulation (EU) 2017/745

    Risk Class: Class IIb

    Clinical Background:
    The device is used in acute and chronic care settings for infusion therapy.

    State of the Art:
    Current infusion technologies and comparator devices were reviewed.

    Clinical Data:
    Clinical evidence includes post-market data, complaint analysis, and published performance studies.

    Literature Review:
    A structured literature search was conducted in scientific databases.

    Equivalence:
    Equivalent marketed infusion devices were considered for comparison.

    Benefit-Risk:
    The clinical benefits outweigh the residual risks when the device is used as intended.

    Conclusion:
    The device is considered clinically safe and performs as intended.

    PMS and PMCF:
    PMS and PMCF activities are integrated into the evaluation plan.

    Evaluator:
    Clinical evaluator with documented qualifications.

    Standards:
    MEDDEV 2.7/1 Rev 4, ISO 14971
    """

    result = audit_cer(sample_text)
    print(json.dumps(result, indent=2, ensure_ascii=False))