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
    "ANNEX I",
    "GSPR",
    "GENERAL SAFETY AND PERFORMANCE REQUIREMENTS",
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
    "MDR 2017/745",
]

GSPR_KEYWORDS = {
    "device_identification": ["device name", "product name", "model", "udi", "basic udi-di"],
    "intended_purpose": ["intended purpose", "intended use", "purpose", "indications"],
    "risk_management": ["risk management", "iso 14971", "hazard", "risk control", "residual risk"],
    "clinical_evaluation": ["clinical evaluation", "clinical data", "clinical evidence", "cer"],
    "benefit_risk": ["benefit-risk", "benefit risk", "benefits outweigh", "residual risk"],
    "verification_validation": ["verification", "validation", "test report", "performance testing", "biocompatibility"],
    "biocompatibility": ["biocompatibility", "iso 10993", "cytotoxicity", "sensitization"],
    "software": ["software", "iec 62304", "cybersecurity", "firmware"],
    "usability": ["usability", "iec 62366", "human factors", "use error"],
    "labeling_ifu": ["label", "labeling", "ifu", "instructions for use", "symbols"],
    "sterility": ["sterile", "sterilization", "sterility", "sterile barrier"],
    "electrical_safety": ["electrical safety", "iec 60601", "leakage current", "insulation"],
    "pms_pmcf": ["pms", "post-market surveillance", "pmcf", "post-market clinical follow-up", "vigilance"],
}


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
            return "REGULATION (EU) 2017/745 / ANNEX I GSPR"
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

    extra = find_all_matches(r"\b(?:ISO|IEC)\s*\d{4,5}(?::\d{4})?(?:-\d+)?\b", text)
    found.extend(extra)

    return unique_keep_order(found)


def detect_gspr_checklist(text: str) -> bool:
    keywords = [
        "gspr checklist",
        "annex i checklist",
        "general safety and performance requirements",
        "requirement",
        "conformity method",
        "evidence",
    ]
    return contains_any(text, keywords)


def detect_requirement_mapping(text: str) -> bool:
    patterns = [
        r"\b\d+\.\d+\b",
        r"\bannex i\b",
        r"\bgspr\b",
    ]
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


def detect_keywords_block(text: str, key: str) -> bool:
    return contains_any(text, GSPR_KEYWORDS[key])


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
        "MDR / Annex I Reference",
        "GSPR Checklist Structure",
        "Device Identification",
        "Intended Purpose",
        "Risk Management Evidence",
        "Clinical Evaluation Evidence",
        "Benefit-Risk Evidence",
        "Labeling / IFU Evidence",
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
You are a strict MDR 2017/745 Annex I regulatory auditor.

You are reviewing a GSPR Checklist for a medical device.

Use the extracted data and the rule-based findings below to produce a strict audit assessment.

Rules:
- Missing MDR / Annex I reference should lead to Non-Compliant
- Missing checklist structure should lead to Non-Compliant
- Missing device identification should lead to Non-Compliant
- Missing intended purpose linkage should lead to Non-Compliant
- Missing risk management evidence should lead to Non-Compliant
- Missing clinical evaluation evidence should lead to Non-Compliant
- Missing benefit-risk evidence should lead to Non-Compliant
- Missing labeling/IFU evidence should lead to Non-Compliant
- Return JSON only
- Score must be on a 0 to 100 scale
- Do not use markdown
- Do not use triple backticks

IMPORTANT:
- Even if the GSPR checklist is compliant, do not leave arrays empty.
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
                    "Maintain traceability between each GSPR requirement and objective evidence.",
                    "Keep the checklist aligned with the latest technical documentation, CER, and RMF."
                ]
            return parsed

        return {
            "status": "Partially Compliant",
            "score": 50,
            "summary": "Groq response could not be parsed correctly.",
            "major_issues": ["Could not parse Groq JSON response"],
            "minor_issues": ["AI result format requires manual review."],
            "recommendations": [
                "Review the GSPR checklist manually.",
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
                "Review the GSPR checklist manually.",
                "Verify Groq API configuration."
            ]
        }


def compute_final_status(rule_status: str, llm_status: Optional[str], findings: List[Dict], final_score: float) -> str:
    critical_failure = any(
        f["section"] in {
            "MDR / Annex I Reference",
            "GSPR Checklist Structure",
            "Device Identification",
            "Intended Purpose",
            "Risk Management Evidence",
            "Clinical Evaluation Evidence",
            "Benefit-Risk Evidence",
            "Labeling / IFU Evidence",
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
def audit_gspr_checklist(text: str) -> Dict:
    text = normalize_text(text)

    regulation_reference = find_regulation_reference(text)
    device_name = find_device_name(text)
    model = find_model(text)
    udi = find_udi(text)
    intended_purpose = find_intended_purpose(text)
    risk_class = find_risk_class(text)
    standards = find_standards(text)

    has_checklist = detect_gspr_checklist(text)
    has_mapping = detect_requirement_mapping(text)
    has_device_identification = detect_keywords_block(text, "device_identification")
    has_intended_purpose = detect_keywords_block(text, "intended_purpose")
    has_risk_management = detect_keywords_block(text, "risk_management")
    has_clinical_evaluation = detect_keywords_block(text, "clinical_evaluation")
    has_benefit_risk = detect_keywords_block(text, "benefit_risk")
    has_verification_validation = detect_keywords_block(text, "verification_validation")
    has_biocompatibility = detect_keywords_block(text, "biocompatibility")
    has_software = detect_keywords_block(text, "software")
    has_usability = detect_keywords_block(text, "usability")
    has_labeling_ifu = detect_keywords_block(text, "labeling_ifu")
    has_sterility = detect_keywords_block(text, "sterility")
    has_electrical_safety = detect_keywords_block(text, "electrical_safety")
    has_pms_pmcf = detect_keywords_block(text, "pms_pmcf")

    findings = []

    findings.append({
        "section": "MDR / Annex I Reference",
        "status": "Compliant" if regulation_reference else "Missing",
        "comment": regulation_reference if regulation_reference else "MDR / Annex I GSPR reference not detected."
    })

    findings.append({
        "section": "GSPR Checklist Structure",
        "status": "Compliant" if has_checklist else "Missing",
        "comment": "Checklist structure detected." if has_checklist else "GSPR checklist structure not clearly detected."
    })

    findings.append({
        "section": "Requirement Mapping / Traceability",
        "status": "Compliant" if has_mapping else "Needs Review",
        "comment": "Requirement mapping detected." if has_mapping else "Requirement numbering or traceability not clearly detected."
    })

    device_identified = bool(device_name or model or udi or has_device_identification)
    findings.append({
        "section": "Device Identification",
        "status": "Compliant" if device_identified else "Missing",
        "comment": f"Device: {device_name or 'N/A'} | Model: {model or 'N/A'} | UDI: {udi or 'N/A'}"
    })

    findings.append({
        "section": "Intended Purpose",
        "status": "Compliant" if (intended_purpose or has_intended_purpose) else "Missing",
        "comment": intended_purpose if intended_purpose else "Intended purpose linkage not clearly detected."
    })

    findings.append({
        "section": "Risk Management Evidence",
        "status": "Compliant" if has_risk_management else "Missing",
        "comment": "Risk management evidence detected." if has_risk_management else "Risk management evidence not detected."
    })

    findings.append({
        "section": "Clinical Evaluation Evidence",
        "status": "Compliant" if has_clinical_evaluation else "Missing",
        "comment": "Clinical evaluation evidence detected." if has_clinical_evaluation else "Clinical evaluation evidence not detected."
    })

    findings.append({
        "section": "Benefit-Risk Evidence",
        "status": "Compliant" if has_benefit_risk else "Missing",
        "comment": "Benefit-risk evidence detected." if has_benefit_risk else "Benefit-risk evidence not detected."
    })

    findings.append({
        "section": "Verification / Validation Evidence",
        "status": "Compliant" if has_verification_validation else "Needs Review",
        "comment": "Verification / validation evidence detected." if has_verification_validation else "Verification / validation evidence not clearly detected."
    })

    findings.append({
        "section": "Biocompatibility Evidence",
        "status": "Compliant" if has_biocompatibility else "Needs Review",
        "comment": "Biocompatibility evidence detected." if has_biocompatibility else "Biocompatibility evidence not clearly detected."
    })

    findings.append({
        "section": "Software / Cybersecurity Evidence",
        "status": "Compliant" if has_software else "Needs Review",
        "comment": "Software / cybersecurity evidence detected." if has_software else "Software / cybersecurity evidence not clearly detected."
    })

    findings.append({
        "section": "Usability Evidence",
        "status": "Compliant" if has_usability else "Needs Review",
        "comment": "Usability evidence detected." if has_usability else "Usability evidence not clearly detected."
    })

    findings.append({
        "section": "Labeling / IFU Evidence",
        "status": "Compliant" if has_labeling_ifu else "Missing",
        "comment": "Labeling / IFU evidence detected." if has_labeling_ifu else "Labeling / IFU evidence not detected."
    })

    findings.append({
        "section": "Sterility / Reprocessing Evidence",
        "status": "Compliant" if has_sterility else "Needs Review",
        "comment": "Sterility / reprocessing evidence detected." if has_sterility else "Sterility / reprocessing evidence not clearly detected."
    })

    findings.append({
        "section": "Electrical Safety Evidence",
        "status": "Compliant" if has_electrical_safety else "Needs Review",
        "comment": "Electrical safety evidence detected." if has_electrical_safety else "Electrical safety evidence not clearly detected."
    })

    findings.append({
        "section": "PMS / PMCF Evidence",
        "status": "Compliant" if has_pms_pmcf else "Needs Review",
        "comment": "PMS / PMCF evidence detected." if has_pms_pmcf else "PMS / PMCF evidence not clearly detected."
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
        "has_checklist": has_checklist,
        "has_mapping": has_mapping,
        "has_risk_management": has_risk_management,
        "has_clinical_evaluation": has_clinical_evaluation,
        "has_benefit_risk": has_benefit_risk,
        "has_verification_validation": has_verification_validation,
        "has_biocompatibility": has_biocompatibility,
        "has_software": has_software,
        "has_usability": has_usability,
        "has_labeling_ifu": has_labeling_ifu,
        "has_sterility": has_sterility,
        "has_electrical_safety": has_electrical_safety,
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
            "MDR / Annex I Reference",
            "GSPR Checklist Structure",
            "Device Identification",
            "Intended Purpose",
            "Risk Management Evidence",
            "Clinical Evaluation Evidence",
            "Benefit-Risk Evidence",
            "Labeling / IFU Evidence",
        } and f["status"] in ["Missing", "Non-Compliant"]
        for f in findings
    )

    if llm_result and not critical_failure:
        if llm_status == "Compliant" and llm_score >= 90:
            final_score = max(final_score, llm_score)

    final_status = compute_final_status(rule_status, llm_status, findings, final_score)

    return {
        "document_type": "GSPR Checklist",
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
    GSPR CHECKLIST

    Regulation (EU) 2017/745
    Annex I - General Safety and Performance Requirements

    Device Name: Smart Infusion Pump
    Model: SIP-900
    UDI-DI: 12345678901234

    Intended Purpose:
    The device is intended for controlled infusion of fluids in hospital environments.

    Risk Class: Class IIb

    GSPR 1. Device design and manufacture shall ensure safety and performance.
    Conformity Method: Risk management file, verification testing
    Evidence: ISO 14971 RMF, V&V reports

    GSPR 5. Risks shall be reduced as far as possible.
    Conformity Method: Risk control measures
    Evidence: Hazard analysis, residual risk evaluation

    Clinical Evaluation:
    CER available and linked as objective evidence.

    Benefit-Risk:
    Benefits outweigh residual risks.

    Verification and Validation:
    Performance testing, electrical safety, software validation completed.

    Biocompatibility:
    ISO 10993 evaluation available.

    Software:
    IEC 62304 software lifecycle evidence available.

    Usability:
    IEC 62366 usability engineering file available.

    Labeling and IFU:
    Label and IFU linked as evidence.

    Sterility:
    Sterility validation available.

    Electrical Safety:
    IEC 60601 reports available.

    PMS and PMCF:
    PMS and PMCF plans linked as evidence.

    Standards:
    ISO 14971, ISO 10993, IEC 60601, IEC 62304, IEC 62366, ISO 20417
    """

    result = audit_gspr_checklist(sample_text)
    print(json.dumps(result, indent=2, ensure_ascii=False))