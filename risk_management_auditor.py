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
    "ISO 14971",
    "ISO 14971:2019",
    "ISO 13485",
    "IEC 60601",
    "IEC 62304",
    "IEC 62366",
    "ISO 10993",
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

    extra = find_all_matches(r"\b(?:ISO|IEC)\s*\d{4,5}(?::\d{4})?(?:-\d+)?\b", text)
    found.extend(extra)

    return unique_keep_order(found)


def detect_risk_management_plan(text: str) -> bool:
    keywords = [
        "risk management plan",
        "rm plan",
        "risk plan",
        "risk management procedure",
        "risk management process",
    ]
    return contains_any(text, keywords)


def detect_hazards(text: str) -> bool:
    keywords = [
        "hazard",
        "hazards",
        "hazardous situation",
        "foreseeable misuse",
        "source of harm",
    ]
    return contains_any(text, keywords)


def detect_harms(text: str) -> bool:
    keywords = [
        "harm",
        "harms",
        "injury",
        "patient harm",
        "user harm",
        "damage to health",
    ]
    return contains_any(text, keywords)


def detect_risk_estimation(text: str) -> bool:
    keywords = [
        "risk estimation",
        "probability",
        "severity",
        "risk index",
        "risk level",
        "risk evaluation matrix",
    ]
    return contains_any(text, keywords)


def detect_risk_controls(text: str) -> bool:
    keywords = [
        "risk control",
        "control measure",
        "mitigation",
        "protective measure",
        "inherent safety by design",
        "information for safety",
    ]
    return contains_any(text, keywords)


def detect_residual_risk(text: str) -> bool:
    keywords = [
        "residual risk",
        "remaining risk",
        "residual risks",
        "overall residual risk",
    ]
    return contains_any(text, keywords)


def detect_benefit_risk(text: str) -> bool:
    keywords = [
        "benefit-risk",
        "benefit risk",
        "benefit / risk",
        "favorable benefit-risk",
        "benefits outweigh the risks",
    ]
    return contains_any(text, keywords)


def detect_risk_acceptability(text: str) -> bool:
    keywords = [
        "acceptable risk",
        "risk acceptability",
        "acceptability criteria",
        "risk is acceptable",
    ]
    return contains_any(text, keywords)


def detect_post_production_info(text: str) -> bool:
    keywords = [
        "post-production",
        "post production",
        "post-market surveillance",
        "pms",
        "field data",
        "complaint data",
        "vigilance",
        "feedback",
    ]
    return contains_any(text, keywords)


def detect_traceability_to_controls(text: str) -> bool:
    keywords = [
        "traceability",
        "linked to verification",
        "linked to validation",
        "verification of risk control",
        "control effectiveness",
    ]
    return contains_any(text, keywords)


def detect_overall_conclusion(text: str) -> bool:
    keywords = [
        "conclusion",
        "overall conclusion",
        "risk management conclusion",
        "overall residual risk is acceptable",
        "device is acceptable",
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
        "Device Identification",
        "Intended Purpose",
        "Risk Management Plan",
        "Hazard Identification",
        "Risk Estimation",
        "Risk Control Measures",
        "Residual Risk",
        "Benefit-Risk Evaluation",
        "Overall Conclusion",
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
You are a strict MDR 2017/745 and ISO 14971 regulatory auditor.

You are reviewing a Risk Management File for a medical device.

Use the extracted data and the rule-based findings below to produce a strict audit assessment.

Rules:
- Missing device identification should lead to Non-Compliant
- Missing intended purpose should lead to Non-Compliant
- Missing risk management plan should lead to Non-Compliant
- Missing hazard identification should lead to Non-Compliant
- Missing risk estimation should lead to Non-Compliant
- Missing risk control measures should lead to Non-Compliant
- Missing residual risk should lead to Non-Compliant
- Missing benefit-risk evaluation should lead to Non-Compliant
- Missing overall conclusion should lead to Non-Compliant
- Return JSON only
- Score must be on a 0 to 100 scale
- Do not use markdown
- Do not use triple backticks

IMPORTANT:
- Even if the RMF is compliant, do not leave arrays empty.
- If there are no major issues, return at least: ["No major non-conformity detected."]
- If there are no minor issues, return at least: ["No minor issue detected, but continued risk review is recommended."]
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
                    "No minor issue detected, but continued risk review is recommended."
                ]
            if not parsed.get("recommendations"):
                parsed["recommendations"] = [
                    "Maintain traceability between hazards, controls, and verification evidence.",
                    "Ensure the risk management file is updated with PMS and complaint data."
                ]
            return parsed

        return {
            "status": "Partially Compliant",
            "score": 50,
            "summary": "Groq response could not be parsed correctly.",
            "major_issues": ["Could not parse Groq JSON response"],
            "minor_issues": ["AI result format requires manual review."],
            "recommendations": [
                "Review the risk management file manually.",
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
                "Review the risk management file manually.",
                "Verify Groq API configuration."
            ]
        }


def compute_final_status(rule_status: str, llm_status: Optional[str], findings: List[Dict], final_score: float) -> str:
    critical_failure = any(
        f["section"] in {
            "Device Identification",
            "Intended Purpose",
            "Risk Management Plan",
            "Hazard Identification",
            "Risk Estimation",
            "Risk Control Measures",
            "Residual Risk",
            "Benefit-Risk Evaluation",
            "Overall Conclusion",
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
def audit_risk_management_file(text: str) -> Dict:
    text = normalize_text(text)

    regulation_reference = find_regulation_reference(text)
    device_name = find_device_name(text)
    model = find_model(text)
    intended_purpose = find_intended_purpose(text)
    risk_class = find_risk_class(text)
    standards = find_standards(text)

    has_risk_management_plan = detect_risk_management_plan(text)
    has_hazards = detect_hazards(text)
    has_harms = detect_harms(text)
    has_risk_estimation = detect_risk_estimation(text)
    has_risk_controls = detect_risk_controls(text)
    has_residual_risk = detect_residual_risk(text)
    has_benefit_risk = detect_benefit_risk(text)
    has_risk_acceptability = detect_risk_acceptability(text)
    has_post_production_info = detect_post_production_info(text)
    has_traceability = detect_traceability_to_controls(text)
    has_overall_conclusion = detect_overall_conclusion(text)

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
        "section": "Risk Management Plan",
        "status": "Compliant" if has_risk_management_plan else "Missing",
        "comment": "Risk management plan detected." if has_risk_management_plan else "Risk management plan not detected."
    })

    findings.append({
        "section": "Hazard Identification",
        "status": "Compliant" if has_hazards else "Missing",
        "comment": "Hazard identification detected." if has_hazards else "Hazards not clearly detected."
    })

    findings.append({
        "section": "Harms Identification",
        "status": "Compliant" if has_harms else "Needs Review",
        "comment": "Harms identified." if has_harms else "Harms not clearly detected."
    })

    findings.append({
        "section": "Risk Estimation",
        "status": "Compliant" if has_risk_estimation else "Missing",
        "comment": "Risk estimation criteria detected." if has_risk_estimation else "Risk estimation not detected."
    })

    findings.append({
        "section": "Risk Control Measures",
        "status": "Compliant" if has_risk_controls else "Missing",
        "comment": "Risk control measures detected." if has_risk_controls else "Risk controls not detected."
    })

    findings.append({
        "section": "Residual Risk",
        "status": "Compliant" if has_residual_risk else "Missing",
        "comment": "Residual risk evaluation detected." if has_residual_risk else "Residual risk not detected."
    })

    findings.append({
        "section": "Benefit-Risk Evaluation",
        "status": "Compliant" if has_benefit_risk else "Missing",
        "comment": "Benefit-risk evaluation detected." if has_benefit_risk else "Benefit-risk evaluation not detected."
    })

    findings.append({
        "section": "Risk Acceptability Criteria",
        "status": "Compliant" if has_risk_acceptability else "Needs Review",
        "comment": "Risk acceptability criteria detected." if has_risk_acceptability else "Risk acceptability criteria not clearly detected."
    })

    findings.append({
        "section": "Post-Production Information",
        "status": "Compliant" if has_post_production_info else "Needs Review",
        "comment": "Post-production / PMS information detected." if has_post_production_info else "Post-production information not clearly detected."
    })

    findings.append({
        "section": "Traceability to Controls and Verification",
        "status": "Compliant" if has_traceability else "Needs Review",
        "comment": "Traceability to controls/verification detected." if has_traceability else "Traceability to controls not clearly detected."
    })

    findings.append({
        "section": "Overall Conclusion",
        "status": "Compliant" if has_overall_conclusion else "Missing",
        "comment": "Overall risk management conclusion detected." if has_overall_conclusion else "Overall conclusion not detected."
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
        "intended_purpose": intended_purpose,
        "risk_class": risk_class,
        "standards": standards,
        "has_risk_management_plan": has_risk_management_plan,
        "has_hazards": has_hazards,
        "has_harms": has_harms,
        "has_risk_estimation": has_risk_estimation,
        "has_risk_controls": has_risk_controls,
        "has_residual_risk": has_residual_risk,
        "has_benefit_risk": has_benefit_risk,
        "has_risk_acceptability": has_risk_acceptability,
        "has_post_production_info": has_post_production_info,
        "has_traceability": has_traceability,
        "has_overall_conclusion": has_overall_conclusion,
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
            "Risk Management Plan",
            "Hazard Identification",
            "Risk Estimation",
            "Risk Control Measures",
            "Residual Risk",
            "Benefit-Risk Evaluation",
            "Overall Conclusion",
        } and f["status"] in ["Missing", "Non-Compliant"]
        for f in findings
    )

    if llm_result and not critical_failure:
        if llm_status == "Compliant" and llm_score >= 90:
            final_score = max(final_score, llm_score)

    final_status = compute_final_status(rule_status, llm_status, findings, final_score)

    return {
        "document_type": "Risk Management File",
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
    RISK MANAGEMENT FILE

    Device Name: Smart Infusion Pump
    Model: SIP-900

    Intended Purpose:
    The device is intended for controlled infusion of fluids in hospital environments.

    Regulation (EU) 2017/745

    Risk Class: Class IIb

    Risk Management Plan:
    The risk management process is established according to ISO 14971:2019.

    Hazard Identification:
    Hazards include electrical hazards, software failure, flow interruption, overdose, and misuse.

    Harms:
    Potential harms include delayed therapy, incorrect dosing, and patient injury.

    Risk Estimation:
    Severity and probability are evaluated using a predefined risk matrix.

    Risk Control Measures:
    Alarms, software controls, labeling, and preventive maintenance are implemented.

    Residual Risk:
    Residual risks were evaluated after implementation of controls.

    Benefit-Risk:
    The clinical benefits outweigh the residual risks when the device is used as intended.

    Risk Acceptability:
    Risks are evaluated against predefined acceptability criteria.

    Post-Production Information:
    Complaint trending, vigilance, and PMS data are integrated into the file.

    Traceability:
    Each hazard is linked to control measures and verification evidence.

    Overall Conclusion:
    The overall residual risk is acceptable and the device is suitable for intended use.

    Standards:
    ISO 14971:2019, ISO 13485, IEC 60601, IEC 62304, IEC 62366
    """

    result = audit_risk_management_file(sample_text)
    print(json.dumps(result, indent=2, ensure_ascii=False))