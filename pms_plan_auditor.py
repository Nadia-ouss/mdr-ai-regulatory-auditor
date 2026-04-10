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
    "ANNEX III",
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
    "MDR 2017/745",
]

PMS_KEYWORDS = {
    "pms_plan": [
        "post-market surveillance plan",
        "pms plan",
        "post market surveillance plan",
    ],
    "device_identification": [
        "device name",
        "product name",
        "model",
        "udi",
        "basic udi-di",
    ],
    "intended_purpose": [
        "intended purpose",
        "intended use",
        "indications for use",
    ],
    "objectives": [
        "objective",
        "objectives",
        "purpose of the pms plan",
        "aim of this plan",
    ],
    "data_sources": [
        "complaints",
        "vigilance",
        "feedback",
        "literature",
        "post-market data",
        "service reports",
        "trend reporting",
        "customer feedback",
        "field safety corrective action",
        "fsca",
    ],
    "methods_procedures": [
        "method",
        "procedure",
        "data collection",
        "data analysis",
        "statistical analysis",
        "review process",
        "evaluation process",
    ],
    "indicators": [
        "indicator",
        "indicators",
        "kpi",
        "threshold",
        "signal",
        "trend",
        "trend analysis",
    ],
    "responsibilities": [
        "responsibility",
        "responsibilities",
        "person responsible",
        "regulatory affairs",
        "quality manager",
        "pms team",
    ],
    "frequency": [
        "frequency",
        "periodic",
        "monthly",
        "quarterly",
        "annually",
        "review interval",
        "review frequency",
    ],
    "reporting": [
        "report",
        "psur",
        "pms report",
        "management review",
        "regulatory reporting",
    ],
    "capa_link": [
        "capa",
        "corrective action",
        "preventive action",
        "escalation",
        "nonconformity",
    ],
    "rmf_cer_link": [
        "risk management",
        "clinical evaluation",
        "cer",
        "benefit-risk",
        "update the risk management file",
        "update the clinical evaluation",
    ],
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
# 3. EXTRACTION / DETECTION
# =========================================================
def find_regulation_reference(text: str) -> Optional[str]:
    upper_text = text.upper()
    for ref in KNOWN_MDR_REFERENCES:
        if ref in upper_text:
            return "REGULATION (EU) 2017/745 / ANNEX III"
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


def detect_block(text: str, key: str) -> bool:
    return contains_any(text, PMS_KEYWORDS[key])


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
        "PMS Plan Presence",
        "Device Identification",
        "Intended Purpose",
        "PMS Objectives",
        "Data Sources",
        "Methods and Procedures",
        "Responsibilities",
        "Frequency of Review",
        "Reporting and Escalation",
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
You are a strict MDR 2017/745 regulatory auditor specialized in Post-Market Surveillance.

You are reviewing a PMS Plan for a medical device.

Use the extracted data and the rule-based findings below to produce a strict audit assessment.

Rules:
- Missing PMS plan presence should lead to Non-Compliant
- Missing device identification should lead to Non-Compliant
- Missing intended purpose should lead to Non-Compliant
- Missing PMS objectives should lead to Non-Compliant
- Missing data sources should lead to Non-Compliant
- Missing methods/procedures should lead to Non-Compliant
- Missing responsibilities should lead to Non-Compliant
- Missing review frequency should lead to Non-Compliant
- Missing reporting/escalation logic should lead to Non-Compliant
- Return JSON only
- Score must be on a 0 to 100 scale
- Do not use markdown
- Do not use triple backticks

IMPORTANT:
- Even if the PMS Plan is compliant, do not leave arrays empty.
- If there are no major issues, return at least: ["No major PMS Plan non-conformity detected."]
- If there are no minor issues, return at least: ["No minor issue detected, but continued PMS review is recommended."]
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
                parsed["major_issues"] = ["No major PMS Plan non-conformity detected."]
            if not parsed.get("minor_issues"):
                parsed["minor_issues"] = [
                    "No minor issue detected, but continued PMS review is recommended."
                ]
            if not parsed.get("recommendations"):
                parsed["recommendations"] = [
                    "Ensure the PMS Plan remains aligned with complaint handling, vigilance, RMF, and CER updates.",
                    "Define clear review intervals, escalation thresholds, and responsibilities for PMS data evaluation."
                ]
            return parsed

        return {
            "status": "Partially Compliant",
            "score": 50,
            "summary": "Groq response could not be parsed correctly.",
            "major_issues": ["Could not parse Groq JSON response"],
            "minor_issues": ["AI result format requires manual review."],
            "recommendations": [
                "Review the PMS Plan manually.",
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
                "Review the PMS Plan manually.",
                "Verify Groq API configuration."
            ]
        }


def compute_final_status(rule_status: str, llm_status: Optional[str], findings: List[Dict], final_score: float) -> str:
    critical_failure = any(
        f["section"] in {
            "PMS Plan Presence",
            "Device Identification",
            "Intended Purpose",
            "PMS Objectives",
            "Data Sources",
            "Methods and Procedures",
            "Responsibilities",
            "Frequency of Review",
            "Reporting and Escalation",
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
def audit_pms_plan(text: str) -> Dict:
    text = normalize_text(text)

    regulation_reference = find_regulation_reference(text)
    device_name = find_device_name(text)
    model = find_model(text)
    udi = find_udi(text)
    intended_purpose = find_intended_purpose(text)
    risk_class = find_risk_class(text)
    standards = find_standards(text)

    has_pms_plan = detect_block(text, "pms_plan")
    has_device_identification = detect_block(text, "device_identification")
    has_intended_purpose = detect_block(text, "intended_purpose")
    has_objectives = detect_block(text, "objectives")
    has_data_sources = detect_block(text, "data_sources")
    has_methods = detect_block(text, "methods_procedures")
    has_indicators = detect_block(text, "indicators")
    has_responsibilities = detect_block(text, "responsibilities")
    has_frequency = detect_block(text, "frequency")
    has_reporting = detect_block(text, "reporting")
    has_capa_link = detect_block(text, "capa_link")
    has_rmf_cer_link = detect_block(text, "rmf_cer_link")

    findings = []

    findings.append({
        "section": "MDR / Annex III Reference",
        "status": "Compliant" if regulation_reference else "Needs Review",
        "comment": regulation_reference if regulation_reference else "MDR / Annex III reference not clearly detected."
    })

    device_identified = bool(device_name or model or udi or has_device_identification)
    findings.append({
        "section": "PMS Plan Presence",
        "status": "Compliant" if has_pms_plan else "Missing",
        "comment": "PMS Plan structure detected." if has_pms_plan else "PMS Plan structure not clearly detected."
    })

    findings.append({
        "section": "Device Identification",
        "status": "Compliant" if device_identified else "Missing",
        "comment": f"Device: {device_name or 'N/A'} | Model: {model or 'N/A'} | UDI: {udi or 'N/A'}"
    })

    findings.append({
        "section": "Intended Purpose",
        "status": "Compliant" if (intended_purpose or has_intended_purpose) else "Missing",
        "comment": intended_purpose if intended_purpose else "Intended purpose not clearly detected."
    })

    findings.append({
        "section": "Risk Classification",
        "status": "Compliant" if risk_class else "Needs Review",
        "comment": risk_class if risk_class else "Risk class not clearly detected."
    })

    findings.append({
        "section": "PMS Objectives",
        "status": "Compliant" if has_objectives else "Missing",
        "comment": "PMS objectives detected." if has_objectives else "PMS objectives not detected."
    })

    findings.append({
        "section": "Data Sources",
        "status": "Compliant" if has_data_sources else "Missing",
        "comment": "PMS data sources detected." if has_data_sources else "PMS data sources not detected."
    })

    findings.append({
        "section": "Methods and Procedures",
        "status": "Compliant" if has_methods else "Missing",
        "comment": "Methods/procedures for PMS data collection and evaluation detected." if has_methods else "Methods/procedures not detected."
    })

    findings.append({
        "section": "Indicators / Trend Criteria",
        "status": "Compliant" if has_indicators else "Needs Review",
        "comment": "Indicators / trend criteria detected." if has_indicators else "Indicators / trend criteria not clearly detected."
    })

    findings.append({
        "section": "Responsibilities",
        "status": "Compliant" if has_responsibilities else "Missing",
        "comment": "Responsibilities detected." if has_responsibilities else "Responsibilities not detected."
    })

    findings.append({
        "section": "Frequency of Review",
        "status": "Compliant" if has_frequency else "Missing",
        "comment": "Review frequency detected." if has_frequency else "Review frequency not detected."
    })

    findings.append({
        "section": "Reporting and Escalation",
        "status": "Compliant" if has_reporting else "Missing",
        "comment": "Reporting / escalation logic detected." if has_reporting else "Reporting / escalation logic not detected."
    })

    findings.append({
        "section": "CAPA Linkage",
        "status": "Compliant" if has_capa_link else "Needs Review",
        "comment": "CAPA linkage detected." if has_capa_link else "CAPA linkage not clearly detected."
    })

    findings.append({
        "section": "RMF / CER Linkage",
        "status": "Compliant" if has_rmf_cer_link else "Needs Review",
        "comment": "RMF / CER linkage detected." if has_rmf_cer_link else "RMF / CER linkage not clearly detected."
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
        "has_pms_plan": has_pms_plan,
        "has_objectives": has_objectives,
        "has_data_sources": has_data_sources,
        "has_methods": has_methods,
        "has_indicators": has_indicators,
        "has_responsibilities": has_responsibilities,
        "has_frequency": has_frequency,
        "has_reporting": has_reporting,
        "has_capa_link": has_capa_link,
        "has_rmf_cer_link": has_rmf_cer_link,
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
            "PMS Plan Presence",
            "Device Identification",
            "Intended Purpose",
            "PMS Objectives",
            "Data Sources",
            "Methods and Procedures",
            "Responsibilities",
            "Frequency of Review",
            "Reporting and Escalation",
        } and f["status"] in ["Missing", "Non-Compliant"]
        for f in findings
    )

    if llm_result and not critical_failure:
        if llm_status == "Compliant" and llm_score >= 90:
            final_score = max(final_score, llm_score)

    final_status = compute_final_status(rule_status, llm_status, findings, final_score)

    return {
        "document_type": "PMS Plan",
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


# =========================================================
# 7. EXAMPLE USAGE
# =========================================================
if __name__ == "__main__":
    sample_text = """
    POST-MARKET SURVEILLANCE PLAN

    Device Name: Smart Infusion Pump
    Model: SIP-900
    UDI-DI: 12345678901234

    Intended Purpose:
    The device is intended for controlled infusion of fluids in hospital environments.

    Regulation (EU) 2017/745
    Annex III

    Risk Class: Class IIb

    Objectives:
    The purpose of this PMS Plan is to actively and systematically collect, record, and analyze post-market data.

    Data Sources:
    Complaints, vigilance reports, literature review, customer feedback, service reports, and trend reporting.

    Methods and Procedures:
    PMS data are collected monthly and reviewed through defined procedures for trend analysis and escalation.

    Indicators:
    Complaint rates, incident frequency, service issues, and safety signals are monitored.

    Responsibilities:
    Regulatory Affairs Manager and Quality Manager are responsible for PMS implementation and review.

    Frequency:
    PMS data are reviewed monthly, with annual formal review.

    Reporting:
    PMS results are incorporated into PMS reports / PSUR and management review, with escalation to CAPA when needed.

    CAPA:
    Signals and negative trends are escalated into the CAPA system.

    Risk Management and Clinical Evaluation:
    Relevant findings are used to update the Risk Management File and Clinical Evaluation Report.

    Standards:
    ISO 13485, ISO 14971
    """

    result = audit_pms_plan(sample_text)
    print(json.dumps(result, indent=2, ensure_ascii=False))