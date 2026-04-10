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
    "GSPR 23.4",
]

KNOWN_STANDARDS = [
    "ISO 20417",
    "ISO 20417:2021",
    "MDR 2017/745",
    "IEC 60601",
    "IEC 62366",
    "ISO 14971",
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

MAX_IFU_CHARS_FOR_AUDIT = 30000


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
            return "MDR 2017/745 / Annex I / GSPR 23.4"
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


def find_manufacturer(text: str) -> Optional[str]:
    patterns = [
        r"manufacturer\s*:\s*([^\n]+)",
        r"legal manufacturer\s*:\s*([^\n]+)",
        r"manufactured by\s*:\s*([^\n]+)",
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


def detect_indications(text: str) -> bool:
    keywords = [
        "indications",
        "indications for use",
        "intended patient population",
        "clinical indication",
    ]
    return contains_any(text, keywords)


def detect_contraindications(text: str) -> bool:
    keywords = [
        "contraindication",
        "contraindications",
        "must not be used",
        "do not use",
    ]
    return contains_any(text, keywords)


def detect_warnings_precautions(text: str) -> bool:
    keywords = [
        "warning",
        "warnings",
        "precaution",
        "precautions",
        "caution",
        "attention",
    ]
    return contains_any(text, keywords)


def detect_target_users(text: str) -> bool:
    keywords = [
        "intended user",
        "target user",
        "operator",
        "healthcare professional",
        "lay user",
        "patient population",
    ]
    return contains_any(text, keywords)


def detect_instructions_for_use(text: str) -> bool:
    keywords = [
        "instructions for use",
        "how to use",
        "procedure",
        "step-by-step",
        "operating instructions",
        "directions for use",
    ]
    return contains_any(text, keywords)


def detect_installation_setup(text: str) -> bool:
    keywords = [
        "installation",
        "setup",
        "initial configuration",
        "assembly",
        "before first use",
    ]
    return contains_any(text, keywords)


def detect_cleaning_disinfection(text: str) -> bool:
    keywords = [
        "cleaning",
        "disinfection",
        "sterilization",
        "reprocessing",
        "decontamination",
    ]
    return contains_any(text, keywords)


def detect_maintenance_calibration(text: str) -> bool:
    keywords = [
        "maintenance",
        "calibration",
        "service",
        "inspection",
        "periodic check",
    ]
    return contains_any(text, keywords)


def detect_residual_risks(text: str) -> bool:
    keywords = [
        "residual risk",
        "residual risks",
        "remaining risk",
        "unavoidable risk",
    ]
    return contains_any(text, keywords)


def detect_side_effects(text: str) -> bool:
    keywords = [
        "side effect",
        "side effects",
        "undesirable side effects",
        "adverse effect",
    ]
    return contains_any(text, keywords)


def detect_storage_conditions(text: str) -> bool:
    keywords = [
        "storage",
        "storage conditions",
        "temperature",
        "humidity",
        "keep dry",
        "transport conditions",
    ]
    return contains_any(text, keywords)


def detect_lifetime_expiry(text: str) -> bool:
    keywords = [
        "shelf life",
        "expiry",
        "expiration",
        "lifetime",
        "service life",
        "use by",
    ]
    return contains_any(text, keywords)


def detect_disposal(text: str) -> bool:
    keywords = [
        "disposal",
        "discard",
        "waste",
        "end of life",
        "recycle",
    ]
    return contains_any(text, keywords)


def detect_accessories_compatibility(text: str) -> bool:
    keywords = [
        "accessories",
        "compatible with",
        "compatibility",
        "approved accessories",
        "use only with",
    ]
    return contains_any(text, keywords)


def detect_language_clarity(text: str) -> bool:
    keywords = [
        "symbols",
        "definitions",
        "clear instructions",
        "illustration",
        "diagram",
        "readability",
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
        "Manufacturer Identification",
        "Intended Purpose",
        "Warnings and Precautions",
        "Instructions for Use",
        "Residual Risks",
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
def build_groq_prompt(extracted_data: Dict, findings: List[Dict], language: str) -> str:
    return f"""
You are a senior regulatory auditor specialized in medical device IFU compliance.

You are reviewing an Instructions for Use (IFU) according to:
- Regulation (EU) 2017/745
- Annex I — GSPR 23.4
- ISO 20417:2021

Write the full answer strictly in {language}.

Use the extracted data and rule-based findings below to produce a strict audit assessment.

Rules:
- Missing device identification should lead to Non-Compliant
- Missing manufacturer identification should lead to Non-Compliant
- Missing intended purpose should lead to Non-Compliant
- Missing warnings and precautions should lead to Non-Compliant
- Missing instructions for use should lead to Non-Compliant
- Missing residual risks should lead to Non-Compliant
- Return JSON only
- Score must be on a 0 to 100 scale
- Do not use markdown
- Do not use triple backticks

IMPORTANT:
- Even if the IFU is compliant, do not leave arrays empty.
- If there are no major issues, return at least: ["No major non-conformity detected."]
- If there are no minor issues, return at least: ["No minor issue detected, but continued IFU review is recommended."]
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


def call_groq_audit(extracted_data: Dict, findings: List[Dict], language: str) -> Optional[Dict]:
    if not groq_client:
        return None

    prompt = build_groq_prompt(extracted_data, findings, language)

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
                    "No minor issue detected, but continued IFU review is recommended."
                ]
            if not parsed.get("recommendations"):
                parsed["recommendations"] = [
                    "Ensure the IFU remains aligned with the latest risk management and clinical documentation.",
                    "Update user instructions and warnings whenever design or safety information changes."
                ]
            return parsed

        return {
            "status": "Partially Compliant",
            "score": 50,
            "summary": "Groq response could not be parsed correctly.",
            "major_issues": ["Could not parse Groq JSON response"],
            "minor_issues": ["AI result format requires manual review."],
            "recommendations": [
                "Review the IFU manually.",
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
                "Review the IFU manually.",
                "Verify Groq API configuration."
            ]
        }


def compute_final_status(rule_status: str, llm_status: Optional[str], findings: List[Dict], final_score: float) -> str:
    critical_failure = any(
        f["section"] in {
            "Device Identification",
            "Manufacturer Identification",
            "Intended Purpose",
            "Warnings and Precautions",
            "Instructions for Use",
            "Residual Risks",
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
def audit_ifu(text: str, language: str = "English") -> Dict:
    text = normalize_text(text)

    if len(text) > MAX_IFU_CHARS_FOR_AUDIT:
        text = text[:MAX_IFU_CHARS_FOR_AUDIT]

    regulation_reference = find_regulation_reference(text)
    device_name = find_device_name(text)
    model = find_model(text)
    manufacturer = find_manufacturer(text)
    intended_purpose = find_intended_purpose(text)
    risk_class = find_risk_class(text)
    standards = find_standards(text)

    has_indications = detect_indications(text)
    has_contraindications = detect_contraindications(text)
    has_warnings = detect_warnings_precautions(text)
    has_target_users = detect_target_users(text)
    has_instructions = detect_instructions_for_use(text)
    has_installation = detect_installation_setup(text)
    has_cleaning = detect_cleaning_disinfection(text)
    has_maintenance = detect_maintenance_calibration(text)
    has_residual_risks = detect_residual_risks(text)
    has_side_effects = detect_side_effects(text)
    has_storage = detect_storage_conditions(text)
    has_lifetime = detect_lifetime_expiry(text)
    has_disposal = detect_disposal(text)
    has_accessories = detect_accessories_compatibility(text)
    has_clarity = detect_language_clarity(text)

    findings = []

    findings.append({
        "section": "MDR / GSPR Reference",
        "status": "Compliant" if regulation_reference else "Needs Review",
        "comment": regulation_reference if regulation_reference else "MDR / GSPR reference not clearly detected."
    })

    device_identified = bool(device_name or model)
    findings.append({
        "section": "Device Identification",
        "status": "Compliant" if device_identified else "Missing",
        "comment": f"Device: {device_name or 'N/A'} | Model: {model or 'N/A'}"
    })

    findings.append({
        "section": "Manufacturer Identification",
        "status": "Compliant" if manufacturer else "Missing",
        "comment": manufacturer if manufacturer else "Manufacturer not clearly identified."
    })

    findings.append({
        "section": "Intended Purpose",
        "status": "Compliant" if intended_purpose else "Missing",
        "comment": intended_purpose if intended_purpose else "Intended purpose not detected."
    })

    findings.append({
        "section": "Indications for Use",
        "status": "Compliant" if has_indications else "Needs Review",
        "comment": "Indications for use detected." if has_indications else "Indications for use not clearly detected."
    })

    findings.append({
        "section": "Contraindications",
        "status": "Compliant" if has_contraindications else "Needs Review",
        "comment": "Contraindications detected." if has_contraindications else "Contraindications not clearly detected."
    })

    findings.append({
        "section": "Warnings and Precautions",
        "status": "Compliant" if has_warnings else "Missing",
        "comment": "Warnings / precautions detected." if has_warnings else "Warnings / precautions not detected."
    })

    findings.append({
        "section": "Target Users / Patient Population",
        "status": "Compliant" if has_target_users else "Needs Review",
        "comment": "Target users / patient population detected." if has_target_users else "Target users / patient population not clearly detected."
    })

    findings.append({
        "section": "Instructions for Use",
        "status": "Compliant" if has_instructions else "Missing",
        "comment": "Instructions for use detected." if has_instructions else "Instructions for use not detected."
    })

    findings.append({
        "section": "Installation / Setup",
        "status": "Compliant" if has_installation else "Needs Review",
        "comment": "Installation / setup detected." if has_installation else "Installation / setup not clearly detected."
    })

    findings.append({
        "section": "Cleaning / Disinfection / Sterilization",
        "status": "Compliant" if has_cleaning else "Needs Review",
        "comment": "Cleaning / disinfection / sterilization detected." if has_cleaning else "Cleaning / disinfection / sterilization not clearly detected."
    })

    findings.append({
        "section": "Maintenance / Calibration",
        "status": "Compliant" if has_maintenance else "Needs Review",
        "comment": "Maintenance / calibration detected." if has_maintenance else "Maintenance / calibration not clearly detected."
    })

    findings.append({
        "section": "Residual Risks",
        "status": "Compliant" if has_residual_risks else "Missing",
        "comment": "Residual risks detected." if has_residual_risks else "Residual risks not detected."
    })

    findings.append({
        "section": "Undesirable Side Effects",
        "status": "Compliant" if has_side_effects else "Needs Review",
        "comment": "Undesirable side effects detected." if has_side_effects else "Undesirable side effects not clearly detected."
    })

    findings.append({
        "section": "Storage Conditions",
        "status": "Compliant" if has_storage else "Needs Review",
        "comment": "Storage conditions detected." if has_storage else "Storage conditions not clearly detected."
    })

    findings.append({
        "section": "Expected Lifetime / Expiry",
        "status": "Compliant" if has_lifetime else "Needs Review",
        "comment": "Expected lifetime / expiry detected." if has_lifetime else "Expected lifetime / expiry not clearly detected."
    })

    findings.append({
        "section": "Disposal Instructions",
        "status": "Compliant" if has_disposal else "Needs Review",
        "comment": "Disposal instructions detected." if has_disposal else "Disposal instructions not clearly detected."
    })

    findings.append({
        "section": "Accessories / Compatibility",
        "status": "Compliant" if has_accessories else "Needs Review",
        "comment": "Accessories / compatibility information detected." if has_accessories else "Accessories / compatibility not clearly detected."
    })

    findings.append({
        "section": "Language Clarity / Readability",
        "status": "Compliant" if has_clarity else "Needs Review",
        "comment": "Language clarity / readability evidence detected." if has_clarity else "Language clarity / readability not clearly detected."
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
        "manufacturer": manufacturer,
        "intended_purpose": intended_purpose,
        "risk_class": risk_class,
        "standards": standards,
        "has_indications": has_indications,
        "has_contraindications": has_contraindications,
        "has_warnings": has_warnings,
        "has_target_users": has_target_users,
        "has_instructions": has_instructions,
        "has_installation": has_installation,
        "has_cleaning": has_cleaning,
        "has_maintenance": has_maintenance,
        "has_residual_risks": has_residual_risks,
        "has_side_effects": has_side_effects,
        "has_storage": has_storage,
        "has_lifetime": has_lifetime,
        "has_disposal": has_disposal,
        "has_accessories": has_accessories,
        "has_clarity": has_clarity,
    }

    detailed_analysis = build_detailed_analysis(findings)

    rule_score = calculate_rule_score(findings)
    rule_status = determine_rule_status(findings, rule_score)

    llm_result = call_groq_audit(extracted_data, findings, language)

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
            "Manufacturer Identification",
            "Intended Purpose",
            "Warnings and Precautions",
            "Instructions for Use",
            "Residual Risks",
        } and f["status"] in ["Missing", "Non-Compliant"]
        for f in findings
    )

    if llm_result and not critical_failure:
        if llm_status == "Compliant" and llm_score >= 90:
            final_score = max(final_score, llm_score)

    final_status = compute_final_status(rule_status, llm_status, findings, final_score)

    return {
        "document_type": "Instructions for Use",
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
# 7. OPTIONAL REGENERATION
# =========================================================
def regenerate_ifu(ifu_text: str, report: str, user_comment: Optional[str] = None) -> str:
    try:
        prompt = f"""
You are a senior regulatory documentation specialist.

Your task is to regenerate a fully compliant Instructions for Use (IFU)
according to:
- MDR 2017/745 — Annex I §23.4
- ISO 20417:2021

OBJECTIVES:
1. Correct all non-conformities identified in the audit
2. Integrate user-provided corrections
3. Use professional regulatory language
4. Produce ONLY the corrected IFU

=== AUDIT REPORT ===
{report}

=== USER CORRECTIONS ===
{user_comment}

=== ORIGINAL IFU ===
{ifu_text}

Return ONLY the final corrected IFU.
"""

        response = groq_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "system", "content": prompt}],
            temperature=0.3,
            max_tokens=6000,
        )

        return response.choices[0].message.content.strip()

    except Exception as e:
        return f"❌ Error during IFU regeneration: {str(e)}"