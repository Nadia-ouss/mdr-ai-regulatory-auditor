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
# 1. HELPERS
# =========================================================
def normalize_value(value) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return " ".join(str(v) for v in value if v is not None).strip().lower()
    return str(value).strip().lower()


def values_match(values: List[Optional[str]]) -> bool:
    cleaned = [normalize_value(v) for v in values if normalize_value(v)]
    if len(cleaned) <= 1:
        return True
    return len(set(cleaned)) == 1


def any_present(values: List[Optional[str]]) -> bool:
    return any(normalize_value(v) for v in values)


def get_doc_data(result: Optional[Dict]) -> Dict:
    if not result or not isinstance(result, dict):
        return {}
    data = result.get("data", {})
    return data if isinstance(data, dict) else {}


def get_doc_status(result: Optional[Dict]) -> str:
    if not result or not isinstance(result, dict):
        return "Missing"
    return str(result.get("status", "Unknown"))


def collect_present_docs(documents: Dict[str, Optional[Dict]]) -> List[str]:
    present = []
    for name, result in documents.items():
        if result and isinstance(result, dict):
            present.append(name)
    return present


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
        "Document Set Completeness",
        "Device Identification Consistency",
        "Intended Purpose Consistency",
        "Risk Class Consistency",
        "Risk Management to IFU Consistency",
        "GSPR Evidence Traceability",
    }

    if any(
        f["requirement"] in critical_sections and f["status"] in ["Missing", "Non-Compliant"]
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
# 2. RULE-BASED CROSS-DOCUMENT CHECKS
# =========================================================
def check_document_set_completeness(documents: Dict[str, Optional[Dict]]) -> Dict:
    required_docs = [
        "Technical File",
        "Clinical Evaluation Report",
        "Risk Management File",
        "GSPR Checklist",
        "Instructions for Use",
    ]

    present_docs = collect_present_docs(documents)
    missing_docs = [doc for doc in required_docs if doc not in present_docs]

    if not missing_docs:
        status = "Compliant"
        comment = "All critical documents are available for cross-document review."
    elif len(missing_docs) <= 2:
        status = "Needs Review"
        comment = f"Some critical documents are missing: {', '.join(missing_docs)}."
    else:
        status = "Missing"
        comment = f"Multiple critical documents are missing: {', '.join(missing_docs)}."

    return {
        "requirement": "Document Set Completeness",
        "status": status,
        "comment": comment
    }


def check_device_identification_consistency(documents: Dict[str, Optional[Dict]]) -> Dict:
    device_names = []
    models = []

    for result in documents.values():
        data = get_doc_data(result)
        device_names.append(data.get("device_name"))
        models.append(data.get("model"))

    name_match = values_match(device_names)
    model_match = values_match(models)

    if not any_present(device_names) and not any_present(models):
        status = "Missing"
        comment = "Device name and model are not sufficiently available across documents."
    elif name_match and model_match:
        status = "Compliant"
        comment = "Device identification is aligned across the reviewed documents."
    else:
        status = "Non-Compliant"
        comment = "Device name and/or model are inconsistent between documents."

    return {
        "requirement": "Device Identification Consistency",
        "status": status,
        "comment": comment
    }


def check_intended_purpose_consistency(documents: Dict[str, Optional[Dict]]) -> Dict:
    purposes = []
    for result in documents.values():
        data = get_doc_data(result)
        purposes.append(data.get("intended_purpose"))

    present_purposes = [normalize_value(p) for p in purposes if normalize_value(p)]

    if not present_purposes:
        status = "Missing"
        comment = "Intended purpose is not sufficiently available across documents."
    elif values_match(purposes):
        status = "Compliant"
        comment = "Intended purpose is consistent across the reviewed documents."
    elif len(present_purposes) >= 2:
        status = "Non-Compliant"
        comment = "Intended purpose differs between documents."
    else:
        status = "Needs Review"
        comment = "Intended purpose is only partially available and requires manual review."

    return {
        "requirement": "Intended Purpose Consistency",
        "status": status,
        "comment": comment
    }


def check_risk_class_consistency(documents: Dict[str, Optional[Dict]]) -> Dict:
    risk_classes = []
    for result in documents.values():
        data = get_doc_data(result)
        risk_classes.append(data.get("risk_class"))

    present_classes = [normalize_value(c) for c in risk_classes if normalize_value(c)]

    if not present_classes:
        status = "Needs Review"
        comment = "Risk class is not clearly available across documents."
    elif values_match(risk_classes):
        status = "Compliant"
        comment = "Risk classification is consistent across the reviewed documents."
    elif len(present_classes) >= 2:
        status = "Non-Compliant"
        comment = "Risk classification is inconsistent between documents."
    else:
        status = "Needs Review"
        comment = "Risk class is only partially documented and requires manual review."

    return {
        "requirement": "Risk Class Consistency",
        "status": status,
        "comment": comment
    }


def check_risk_management_to_ifu_consistency(
    rmf_result: Optional[Dict],
    ifu_result: Optional[Dict]
) -> Dict:
    if not rmf_result or not ifu_result:
        return {
            "requirement": "Risk Management to IFU Consistency",
            "status": "Missing",
            "comment": "Risk Management File and/or IFU are missing for cross-check."
        }

    rmf_data = get_doc_data(rmf_result)
    ifu_data = get_doc_data(ifu_result)

    rmf_has_residual = bool(rmf_data.get("has_residual_risk"))
    rmf_has_benefit_risk = bool(rmf_data.get("has_benefit_risk"))
    ifu_has_residual = bool(ifu_data.get("has_residual_risks"))
    ifu_has_warnings = bool(ifu_data.get("has_warnings"))

    if rmf_has_residual and rmf_has_benefit_risk and ifu_has_residual and ifu_has_warnings:
        status = "Compliant"
        comment = "RMF residual risks and benefit-risk elements are reflected in the IFU."
    elif rmf_has_residual and (not ifu_has_residual or not ifu_has_warnings):
        status = "Non-Compliant"
        comment = "RMF indicates residual risks, but IFU risk communication appears insufficient."
    else:
        status = "Needs Review"
        comment = "Risk communication linkage between RMF and IFU requires manual review."

    return {
        "requirement": "Risk Management to IFU Consistency",
        "status": status,
        "comment": comment
    }


def check_clinical_to_ifu_consistency(
    cer_result: Optional[Dict],
    ifu_result: Optional[Dict]
) -> Dict:
    if not cer_result or not ifu_result:
        return {
            "requirement": "Clinical Evaluation to IFU Consistency",
            "status": "Missing",
            "comment": "CER and/or IFU are missing for cross-check."
        }

    cer_data = get_doc_data(cer_result)
    ifu_data = get_doc_data(ifu_result)

    cer_purpose = cer_data.get("intended_purpose")
    ifu_purpose = ifu_data.get("intended_purpose")

    cer_has_benefit_risk = bool(cer_data.get("has_benefit_risk"))
    ifu_has_indications = bool(ifu_data.get("has_indications"))

    purpose_match = values_match([cer_purpose, ifu_purpose])

    if purpose_match and cer_has_benefit_risk and ifu_has_indications:
        status = "Compliant"
        comment = "CER and IFU are aligned on intended purpose and clinical use context."
    elif not purpose_match and normalize_value(cer_purpose) and normalize_value(ifu_purpose):
        status = "Non-Compliant"
        comment = "CER and IFU present inconsistent intended purpose statements."
    else:
        status = "Needs Review"
        comment = "Clinical alignment between CER and IFU requires manual review."

    return {
        "requirement": "Clinical Evaluation to IFU Consistency",
        "status": status,
        "comment": comment
    }


def check_gspr_evidence_traceability(
    gspr_result: Optional[Dict],
    technical_file_result: Optional[Dict],
    cer_result: Optional[Dict],
    rmf_result: Optional[Dict],
    ifu_result: Optional[Dict]
) -> Dict:
    if not gspr_result:
        return {
            "requirement": "GSPR Evidence Traceability",
            "status": "Missing",
            "comment": "GSPR Checklist is missing for cross-check."
        }

    gspr_data = get_doc_data(gspr_result)

    has_risk_management = bool(gspr_data.get("has_risk_management"))
    has_clinical_evaluation = bool(gspr_data.get("has_clinical_evaluation"))
    has_labeling_ifu = bool(gspr_data.get("has_labeling_ifu"))

    supporting_docs_present = all([
        technical_file_result is not None,
        cer_result is not None,
        rmf_result is not None,
        ifu_result is not None,
    ])

    if has_risk_management and has_clinical_evaluation and has_labeling_ifu and supporting_docs_present:
        status = "Compliant"
        comment = "GSPR evidence appears traceable to RMF, CER, IFU, and Technical File."
    elif (has_risk_management or has_clinical_evaluation or has_labeling_ifu) and not supporting_docs_present:
        status = "Non-Compliant"
        comment = "GSPR references evidence categories not fully supported by corresponding documents."
    else:
        status = "Needs Review"
        comment = "GSPR traceability is not sufficiently demonstrated and requires manual review."

    return {
        "requirement": "GSPR Evidence Traceability",
        "status": status,
        "comment": comment
    }


def check_document_status_alignment(documents: Dict[str, Optional[Dict]]) -> Dict:
    statuses = {name: get_doc_status(result) for name, result in documents.items() if result}

    if not statuses:
        return {
            "requirement": "Individual Audit Status Alignment",
            "status": "Missing",
            "comment": "No individual audit results available."
        }

    non_compliant_docs = [name for name, status in statuses.items() if status.lower() == "non-compliant"]
    partially_docs = [name for name, status in statuses.items() if "partially" in status.lower()]

    if non_compliant_docs:
        status = "Needs Review"
        comment = f"Some individual document audits are already non-compliant: {', '.join(non_compliant_docs)}."
    elif partially_docs:
        status = "Needs Review"
        comment = f"Some individual document audits are partially compliant: {', '.join(partially_docs)}."
    else:
        status = "Compliant"
        comment = "All available individual document audits are compliant."

    return {
        "requirement": "Individual Audit Status Alignment",
        "status": status,
        "comment": comment
    }


# =========================================================
# 3. GROQ AUDIT
# =========================================================
def build_groq_prompt(
    documents_summary: Dict,
    findings: List[Dict],
    rule_status: str,
    rule_score: float
) -> str:
    return f"""
You are a senior MDR 2017/745 regulatory auditor performing a CROSS-DOCUMENT CONSISTENCY AUDIT.

You are reviewing the overall consistency of a medical device regulatory dossier composed of:
- Technical File
- Clinical Evaluation Report (CER)
- Risk Management File (RMF)
- GSPR Checklist
- Instructions for Use (IFU)

Your task is to provide a PROFESSIONAL GLOBAL CONCLUSION on the whole dossier.

IMPORTANT:
- Focus on dossier-level consistency
- Focus on regulatory coherence between documents
- Focus on intended purpose alignment, device identity alignment, risk communication alignment, and evidence traceability
- Return JSON only
- Do not use markdown
- Do not use triple backticks
- Score must be from 0 to 100

STRICT RULES:
- If device identification is inconsistent across documents, this should lead to Non-Compliant
- If intended purpose is inconsistent across documents, this should lead to Non-Compliant
- If risk class is inconsistent across documents, this should lead to Non-Compliant
- If RMF residual risks are not reflected in the IFU, this should lead to Non-Compliant
- If GSPR evidence is not traceable to supporting documents, this should lead to Partially Compliant or Non-Compliant depending on severity
- If multiple critical cross-document inconsistencies exist, final status should be Non-Compliant

Even if the dossier is compliant:
- do not leave arrays empty
- if no major issues, return ["No major cross-document non-conformity detected."]
- if no minor issues, return ["No minor issue detected, but continued dossier consistency review is recommended."]
- always provide at least 2 recommendations

Documents summary:
{json.dumps(documents_summary, indent=2, ensure_ascii=False)}

Rule-based cross-document findings:
{json.dumps(findings, indent=2, ensure_ascii=False)}

Rule-based status: {rule_status}
Rule-based score: {rule_score}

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


def call_groq_audit(
    documents_summary: Dict,
    findings: List[Dict],
    rule_status: str,
    rule_score: float
) -> Optional[Dict]:
    if not groq_client:
        return None

    prompt = build_groq_prompt(documents_summary, findings, rule_status, rule_score)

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
                parsed["major_issues"] = ["No major cross-document non-conformity detected."]
            if not parsed.get("minor_issues"):
                parsed["minor_issues"] = [
                    "No minor issue detected, but continued dossier consistency review is recommended."
                ]
            if not parsed.get("recommendations"):
                parsed["recommendations"] = [
                    "Maintain alignment of intended purpose, risk information, and device identity across all dossier documents.",
                    "Ensure GSPR evidence remains fully traceable to RMF, CER, IFU, and supporting technical documentation."
                ]
            return parsed

        return {
            "status": "Partially Compliant",
            "score": 50,
            "summary": "Groq response could not be parsed correctly.",
            "major_issues": ["Could not parse Groq JSON response"],
            "minor_issues": ["AI result format requires manual review."],
            "recommendations": [
                "Review the dossier consistency manually.",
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
                "Review the dossier consistency manually.",
                "Verify Groq API configuration."
            ]
        }


def compute_final_status(rule_status: str, llm_status: Optional[str], findings: List[Dict], final_score: float) -> str:
    critical_failure = any(
        f["requirement"] in {
            "Document Set Completeness",
            "Device Identification Consistency",
            "Intended Purpose Consistency",
            "Risk Class Consistency",
            "Risk Management to IFU Consistency",
            "GSPR Evidence Traceability",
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
# 4. MAIN FUNCTION
# =========================================================
def audit_cross_document_consistency(
    technical_file_result: Optional[Dict] = None,
    cer_result: Optional[Dict] = None,
    rmf_result: Optional[Dict] = None,
    gspr_result: Optional[Dict] = None,
    ifu_result: Optional[Dict] = None
) -> Dict:
    documents = {
        "Technical File": technical_file_result,
        "Clinical Evaluation Report": cer_result,
        "Risk Management File": rmf_result,
        "GSPR Checklist": gspr_result,
        "Instructions for Use": ifu_result,
    }

    findings = []
    findings.append(check_document_set_completeness(documents))
    findings.append(check_device_identification_consistency(documents))
    findings.append(check_intended_purpose_consistency(documents))
    findings.append(check_risk_class_consistency(documents))
    findings.append(check_risk_management_to_ifu_consistency(rmf_result, ifu_result))
    findings.append(check_clinical_to_ifu_consistency(cer_result, ifu_result))
    findings.append(
        check_gspr_evidence_traceability(
            gspr_result,
            technical_file_result,
            cer_result,
            rmf_result,
            ifu_result
        )
    )
    findings.append(check_document_status_alignment(documents))

    detailed_analysis = build_detailed_analysis(findings)
    rule_score = calculate_rule_score(findings)
    rule_status = determine_rule_status(findings, rule_score)

    documents_summary = {
        "documents_reviewed": collect_present_docs(documents),
        "technical_file_status": get_doc_status(technical_file_result) if technical_file_result else None,
        "cer_status": get_doc_status(cer_result) if cer_result else None,
        "rmf_status": get_doc_status(rmf_result) if rmf_result else None,
        "gspr_status": get_doc_status(gspr_result) if gspr_result else None,
        "ifu_status": get_doc_status(ifu_result) if ifu_result else None,
        "technical_file_data": get_doc_data(technical_file_result),
        "cer_data": get_doc_data(cer_result),
        "rmf_data": get_doc_data(rmf_result),
        "gspr_data": get_doc_data(gspr_result),
        "ifu_data": get_doc_data(ifu_result),
    }

    llm_result = call_groq_audit(
        documents_summary=documents_summary,
        findings=findings,
        rule_status=rule_status,
        rule_score=rule_score
    )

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
                "Document Set Completeness",
                "Device Identification Consistency",
                "Intended Purpose Consistency",
                "Risk Class Consistency",
                "Risk Management to IFU Consistency",
                "GSPR Evidence Traceability",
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
            summary = "Critical cross-document inconsistencies were detected in the dossier."
        elif detailed_analysis["major_issues"]:
            summary = "Some major cross-document gaps were detected and require correction."
        else:
            summary = f"{final_status} - Score {final_score}/100"

    return {
        "document_type": "Cross-Document Consistency Audit",
        "audit_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "status": final_status,
        "score": final_score,
        "rule_score": rule_score,
        "llm_score": llm_score if llm_result else None,
        "data": {
            "documents_reviewed": collect_present_docs(documents),
            "technical_file_status": get_doc_status(technical_file_result) if technical_file_result else None,
            "cer_status": get_doc_status(cer_result) if cer_result else None,
            "rmf_status": get_doc_status(rmf_result) if rmf_result else None,
            "gspr_status": get_doc_status(gspr_result) if gspr_result else None,
            "ifu_status": get_doc_status(ifu_result) if ifu_result else None,
        },
        "findings": findings,
        "detailed_analysis": detailed_analysis,
        "llm_audit": llm_result,
        "summary": summary
    }


# =========================================================
# 5. EXAMPLE USAGE
# =========================================================
if __name__ == "__main__":
    technical_file_result = {
        "status": "Compliant",
        "data": {
            "device_name": "Smart Infusion Pump",
            "model": "SIP-900",
            "intended_purpose": "The device is intended for controlled infusion of fluids in hospital environments.",
            "risk_class": "Class IIb"
        }
    }

    cer_result = {
        "status": "Compliant",
        "data": {
            "device_name": "Smart Infusion Pump",
            "model": "SIP-900",
            "intended_purpose": "The device is intended for controlled infusion of fluids in hospital environments.",
            "risk_class": "Class IIb",
            "has_benefit_risk": True
        }
    }

    rmf_result = {
        "status": "Compliant",
        "data": {
            "device_name": "Smart Infusion Pump",
            "model": "SIP-900",
            "intended_purpose": "The device is intended for controlled infusion of fluids in hospital environments.",
            "risk_class": "Class IIb",
            "has_residual_risk": True,
            "has_benefit_risk": True
        }
    }

    gspr_result = {
        "status": "Compliant",
        "data": {
            "device_name": "Smart Infusion Pump",
            "model": "SIP-900",
            "intended_purpose": "The device is intended for controlled infusion of fluids in hospital environments.",
            "risk_class": "Class IIb",
            "has_risk_management": True,
            "has_clinical_evaluation": True,
            "has_labeling_ifu": True,
        }
    }

    ifu_result = {
        "status": "Compliant",
        "data": {
            "device_name": "Smart Infusion Pump",
            "model": "SIP-900",
            "manufacturer": "MedTech Innovation SARL",
            "intended_purpose": "The device is intended for controlled infusion of fluids in hospital environments.",
            "risk_class": "Class IIb",
            "has_indications": True,
            "has_warnings": True,
            "has_residual_risks": True
        }
    }

    result = audit_cross_document_consistency(
        technical_file_result=technical_file_result,
        cer_result=cer_result,
        rmf_result=rmf_result,
        gspr_result=gspr_result,
        ifu_result=ifu_result
    )

    print(json.dumps(result, indent=2, ensure_ascii=False))