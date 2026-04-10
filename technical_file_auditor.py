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
    "ISO 13485",
    "ISO 14971",
    "ISO 10993",
    "ISO 20417",
    "IEC 60601",
    "IEC 62304",
    "IEC 62366",
]

TECHNICAL_FILE_SECTIONS = [
    "device_description",
    "intended_purpose",
    "classification",
    "labeling_ifu",
    "design_manufacturing",
    "risk_management",
    "clinical_evaluation",
    "verification_validation",
    "gspr_compliance",
    "pms_pmcf",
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

    extra = find_all_matches(r"\b(?:ISO|IEC)\s*\d{4,5}(?:-\d+)?\b", text)
    found.extend(extra)

    return unique_keep_order(found)


def detect_device_description(text: str) -> bool:
    keywords = [
        "device description",
        "general description",
        "product description",
        "device overview",
        "accessories",
        "variants",
    ]
    return contains_any(text, keywords) or bool(find_device_name(text) or find_model(text) or find_udi(text))


def detect_labeling_ifu(text: str) -> bool:
    keywords = [
        "label",
        "labeling",
        "ifu",
        "instructions for use",
        "package label",
        "symbols",
    ]
    return contains_any(text, keywords)


def detect_design_manufacturing(text: str) -> bool:
    keywords = [
        "manufacturing",
        "manufacture",
        "design",
        "production",
        "assembly",
        "materials",
        "process",
        "supplier",
        "subcontractor",
    ]
    return contains_any(text, keywords)


def detect_risk_management(text: str) -> bool:
    keywords = [
        "risk management",
        "iso 14971",
        "hazard",
        "risk analysis",
        "risk control",
        "residual risk",
        "benefit-risk",
    ]
    return contains_any(text, keywords)


def detect_clinical_evaluation(text: str) -> bool:
    keywords = [
        "clinical evaluation",
        "clinical data",
        "clinical evidence",
        "cer",
        "literature review",
        "clinical performance",
        "pmcf",
    ]
    return contains_any(text, keywords)


def detect_verification_validation(text: str) -> bool:
    keywords = [
        "verification",
        "validation",
        "test report",
        "biocompatibility",
        "electrical safety",
        "software validation",
        "usability",
        "performance testing",
    ]
    return contains_any(text, keywords)


def detect_gspr_compliance(text: str) -> bool:
    keywords = [
        "gspr",
        "general safety and performance requirements",
        "annex i",
        "essential requirements",
        "compliance checklist",
    ]
    return contains_any(text, keywords)


def detect_pms_pmcf(text: str) -> bool:
    keywords = [
        "post-market surveillance",
        "pms",
        "pmcf",
        "vigilance",
        "post market clinical follow-up",
        "trend reporting",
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
        "Device Description",
        "Intended Purpose",
        "Risk Classification",
        "Risk Management",
        "Clinical Evaluation",
        "GSPR Compliance",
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
You are a strict MDR 2017/745 regulatory auditor.

You are reviewing a Technical File for a medical device.

Use the extracted data and the rule-based findings below to produce a strict audit assessment.

Rules:
- Missing MDR reference should lead to Non-Compliant
- Missing intended purpose should lead to Non-Compliant
- Missing risk classification should lead to Non-Compliant
- Missing risk management should lead to Non-Compliant
- Missing clinical evaluation should lead to Non-Compliant
- Missing GSPR compliance should lead to Non-Compliant
- Return JSON only
- Score must be on a 0 to 100 scale
- Do not use markdown
- Do not use triple backticks

IMPORTANT:
- Even if the technical file is compliant, do not leave arrays empty.
- If there are no major issues, return at least: ["No major non-conformity detected."]
- If there are no minor issues, return at least: ["No minor issue detected, but continued regulatory review is recommended."]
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
                    "No minor issue detected, but continued regulatory review is recommended."
                ]
            if not parsed.get("recommendations"):
                parsed["recommendations"] = [
                    "Maintain full traceability between the technical file and supporting evidence.",
                    "Ensure all sections remain updated under document control."
                ]
            return parsed

        return {
            "status": "Partially Compliant",
            "score": 50,
            "summary": "Groq response could not be parsed correctly.",
            "major_issues": ["Could not parse Groq JSON response"],
            "minor_issues": ["AI result format requires manual review."],
            "recommendations": [
                "Review the technical file manually.",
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
                "Review the technical file manually.",
                "Verify Groq API configuration."
            ]
        }


def compute_final_status(rule_status: str, llm_status: Optional[str], findings: List[Dict], final_score: float) -> str:
    critical_failure = any(
        f["section"] in {
            "MDR Reference",
            "Device Description",
            "Intended Purpose",
            "Risk Classification",
            "Risk Management",
            "Clinical Evaluation",
            "GSPR Compliance",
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
def audit_technical_file(text: str) -> Dict:
    text = normalize_text(text)

    regulation_reference = find_regulation_reference(text)
    device_name = find_device_name(text)
    model = find_model(text)
    udi = find_udi(text)
    intended_purpose = find_intended_purpose(text)
    risk_class = find_risk_class(text)
    standards = find_standards(text)

    has_device_description = detect_device_description(text)
    has_labeling_ifu = detect_labeling_ifu(text)
    has_design_manufacturing = detect_design_manufacturing(text)
    has_risk_management = detect_risk_management(text)
    has_clinical_evaluation = detect_clinical_evaluation(text)
    has_verification_validation = detect_verification_validation(text)
    has_gspr = detect_gspr_compliance(text)
    has_pms_pmcf = detect_pms_pmcf(text)

    findings = []

    findings.append({
        "section": "MDR Reference",
        "status": "Compliant" if regulation_reference else "Missing",
        "comment": regulation_reference if regulation_reference else "MDR 2017/745 reference not detected."
    })

    findings.append({
        "section": "Device Description",
        "status": "Compliant" if has_device_description else "Missing",
        "comment": f"Device: {device_name or 'N/A'} | Model: {model or 'N/A'} | UDI: {udi or 'N/A'}"
    })

    findings.append({
        "section": "Intended Purpose",
        "status": "Compliant" if intended_purpose else "Missing",
        "comment": intended_purpose if intended_purpose else "Intended purpose not detected."
    })

    findings.append({
        "section": "Risk Classification",
        "status": "Compliant" if risk_class else "Missing",
        "comment": risk_class if risk_class else "Risk classification not detected."
    })

    findings.append({
        "section": "Labeling and IFU",
        "status": "Compliant" if has_labeling_ifu else "Needs Review",
        "comment": "Labeling / IFU evidence detected." if has_labeling_ifu else "Labeling / IFU section not clearly detected."
    })

    findings.append({
        "section": "Design and Manufacturing Information",
        "status": "Compliant" if has_design_manufacturing else "Needs Review",
        "comment": "Design / manufacturing information detected." if has_design_manufacturing else "Design / manufacturing section not clearly detected."
    })

    findings.append({
        "section": "Risk Management",
        "status": "Compliant" if has_risk_management else "Missing",
        "comment": "Risk management evidence detected." if has_risk_management else "Risk management section not detected."
    })

    findings.append({
        "section": "Clinical Evaluation",
        "status": "Compliant" if has_clinical_evaluation else "Missing",
        "comment": "Clinical evaluation evidence detected." if has_clinical_evaluation else "Clinical evaluation section not detected."
    })

    findings.append({
        "section": "Verification and Validation",
        "status": "Compliant" if has_verification_validation else "Needs Review",
        "comment": "Verification / validation evidence detected." if has_verification_validation else "Verification / validation section not clearly detected."
    })

    findings.append({
        "section": "GSPR Compliance",
        "status": "Compliant" if has_gspr else "Missing",
        "comment": "GSPR / Annex I evidence detected." if has_gspr else "GSPR compliance section not detected."
    })

    findings.append({
        "section": "PMS and PMCF",
        "status": "Compliant" if has_pms_pmcf else "Needs Review",
        "comment": "PMS / PMCF evidence detected." if has_pms_pmcf else "PMS / PMCF section not clearly detected."
    })

    findings.append({
        "section": "Applicable Standards",
        "status": "Compliant" if standards else "Needs Review",
        "comment": ", ".join(standards) if standards else "No standards detected."
    })

    extracted_data = {
        "regulation_reference": regulation_reference,
        "device_name": device_name,
        "model": model,
        "udi": udi,
        "intended_purpose": intended_purpose,
        "risk_class": risk_class,
        "standards": standards,
        "has_device_description": has_device_description,
        "has_labeling_ifu": has_labeling_ifu,
        "has_design_manufacturing": has_design_manufacturing,
        "has_risk_management": has_risk_management,
        "has_clinical_evaluation": has_clinical_evaluation,
        "has_verification_validation": has_verification_validation,
        "has_gspr_compliance": has_gspr,
        "has_pms_pmcf": has_pms_pmcf,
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
            "Device Description",
            "Intended Purpose",
            "Risk Classification",
            "Risk Management",
            "Clinical Evaluation",
            "GSPR Compliance",
        } and f["status"] in ["Missing", "Non-Compliant"]
        for f in findings
    )

    if llm_result and not critical_failure:
        if llm_status == "Compliant" and llm_score >= 90:
            final_score = max(final_score, llm_score)

    final_status = compute_final_status(rule_status, llm_status, findings, final_score)

    return {
        "document_type": "Technical File",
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
    TECHNICAL FILE

    Device Name: Smart Infusion Pump
    Model: SIP-900
    UDI-DI: 12345678901234

    Intended Purpose:
    The device is intended for controlled infusion of fluids in hospital environments.

    Regulation (EU) 2017/745

    Risk Class: Class IIb

    Device Description:
    Active medical device intended for professional healthcare use.
    Accessories and variants are described in the annex.

    Labeling and IFU:
    The label and instructions for use are included in Appendix A.

    Design and Manufacturing:
    Design drawings, BOM, manufacturing flow, and supplier controls are included.

    Risk Management:
    Risk management file prepared according to ISO 14971.

    Clinical Evaluation:
    Clinical evaluation report and literature review included.

    Verification and Validation:
    Electrical safety testing, software validation, usability, and performance testing included.

    GSPR Compliance:
    Annex I GSPR checklist is included.

    PMS and PMCF:
    PMS plan and PMCF plan are included.

    Standards:
    ISO 13485, ISO 14971, IEC 60601, IEC 62304, IEC 62366
    """

    result = audit_technical_file(sample_text)
    print(json.dumps(result, indent=2, ensure_ascii=False))