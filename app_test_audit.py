import tempfile
from pathlib import Path

import streamlit as st

from iso13485_auditor import audit_iso13485_certificate
from certificat_ce import audit_ce_certificate
from doc_auditor import audit_doc_certificate
from technical_file_auditor import audit_technical_file
from cer_auditor import audit_cer
from risk_management_auditor import audit_risk_management_file
from gspr_auditor import audit_gspr_checklist
from ifu_auditor import audit_ifu
from pms_plan_auditor import audit_pms_plan
from cross_document_auditor import audit_cross_document_consistency
from document_triage_auditor import audit_document_triage

try:
    import pdfplumber
    PDF_SUPPORT = True
except ImportError:
    PDF_SUPPORT = False


st.set_page_config(
    page_title="MDR AI Regulatory Auditor - Test Interface",
    page_icon="📄",
    layout="wide"
)


# =========================================================
# HELPERS
# =========================================================
def extract_text_from_pdf(uploaded_file) -> str:
    if not PDF_SUPPORT:
        raise RuntimeError("pdfplumber is not installed.")

    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
        tmp.write(uploaded_file.read())
        tmp_path = tmp.name

    try:
        full_text = []
        with pdfplumber.open(tmp_path) as pdf:
            for page in pdf.pages:
                text = page.extract_text()
                if text:
                    full_text.append(text)
        return "\n".join(full_text).strip()
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def get_status_color(status: str) -> str:
    if not status:
        return "#6b7280"

    s = status.lower()
    if s == "compliant":
        return "#16a34a"
    if "partially" in s:
        return "#f59e0b"
    if s == "non-compliant":
        return "#dc2626"
    if s == "missing":
        return "#dc2626"
    return "#6b7280"


def render_status_card(status: str, score=None):
    color = get_status_color(status)
    score_text = f"<p style='font-size:18px;margin:0;'>Score: <b>{score}</b></p>" if score is not None else ""

    st.markdown(
        f"""
        <div style="
            border: 2px solid {color};
            border-radius: 12px;
            padding: 16px;
            margin-bottom: 16px;
            background-color: #fafafa;
        ">
            <p style="margin:0;font-size:14px;color:#666;">Final Status</p>
            <h2 style="margin:4px 0;color:{color};">{status}</h2>
            {score_text}
        </div>
        """,
        unsafe_allow_html=True
    )


def run_audit(doc_type: str, text: str):
    if doc_type == "ISO 13485 Certificate":
        return audit_iso13485_certificate(text)
    elif doc_type == "CE Certificate":
        return audit_ce_certificate(text)
    elif doc_type == "EU Declaration of Conformity":
        return audit_doc_certificate(text)
    elif doc_type == "Technical File":
        return audit_technical_file(text)
    elif doc_type == "Clinical Evaluation Report":
        return audit_cer(text)
    elif doc_type == "Risk Management File":
        return audit_risk_management_file(text)
    elif doc_type == "GSPR Checklist":
        return audit_gspr_checklist(text)
    elif doc_type == "Instructions for Use (IFU)":
        return audit_ifu(text, language="English")
    elif doc_type == "PMS Plan":
        return audit_pms_plan(text)
    else:
        raise ValueError("Unsupported document type")


def render_result(result: dict, document_type: str):
    st.markdown("---")
    st.subheader("Résultat de l’audit")

    status = result.get("status", "Unknown")
    score = result.get("score")
    render_status_card(status, score)

    tabs = st.tabs([
        "Summary",
        "Extracted Data",
        "Findings",
        "Detailed Analysis",
        "AI Audit",
        "Full JSON"
    ])

    with tabs[0]:
        st.write(f"**Document type:** {result.get('document_type', document_type)}")
        if "audit_date" in result:
            st.write(f"**Audit date:** {result.get('audit_date')}")
        if "summary" in result:
            st.write(f"**Summary:** {result.get('summary')}")
        if "rule_score" in result:
            st.write(f"**Rule score:** {result.get('rule_score')}")
        if "llm_score" in result:
            st.write(f"**LLM score:** {result.get('llm_score')}")

        if "body_validation" in result:
            st.write("**Body validation:**")
            st.json(result["body_validation"])

        if "notified_body_validation" in result:
            st.write("**Notified body validation:**")
            st.json(result["notified_body_validation"])

    with tabs[1]:
        if "data" in result:
            st.json(result["data"])
        else:
            st.info("No extracted data available.")

    with tabs[2]:
        findings = result.get("findings", [])
        if findings:
            for item in findings:
                req = item.get("requirement", "Unknown requirement")
                item_status = item.get("status", "Unknown")
                comment = item.get("comment", "")
                color = get_status_color(item_status)

                st.markdown(
                    f"""
                    <div style="
                        border-left: 6px solid {color};
                        padding: 10px 14px;
                        margin-bottom: 10px;
                        background: #f9fafb;
                        border-radius: 8px;
                    ">
                        <p style="margin:0;"><b>{req}</b></p>
                        <p style="margin:4px 0;color:{color};"><b>{item_status}</b></p>
                        <p style="margin:0;">{comment}</p>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
        else:
            st.info("No findings available.")

    with tabs[3]:
        if "detailed_analysis" in result and result["detailed_analysis"]:
            st.json(result["detailed_analysis"])
        else:
            st.info("No detailed analysis available.")

    with tabs[4]:
        if "llm_audit" in result and result["llm_audit"]:
            st.json(result["llm_audit"])
        else:
            st.info("No AI audit available.")

    with tabs[5]:
        st.json(result)


# =========================================================
# DEFAULT TEXTS
# =========================================================
default_iso_text = """CERTIFICATE OF REGISTRATION

The management system of certificate number 621986
ABRAHAM BLACKSMITH
Abrona Street, Small Industrial Estate, Sialkot - 51310 - Pakistan,
has been assessed and certified as meeting the requirements of:
BS EN ISO 13485: 2016
Manufacture and Export of Non-Active Surgical and Dental Instruments
around the Globe.
Initial certification: 11 October 2022
Latest issue: 27 September 2024
Expiry date: 10 October 2025
Authorised by
Mike Tims
Chief Executive Officer
Certificate issued by Amtivo Group Limited"""

default_ce_text = """EU QUALITY MANAGEMENT SYSTEM CERTIFICATE

Certificate Number: CE-2797-2026-001

Issued to:
MEDTECH INNOVATION SARL
12 Avenue de la Santé
75013 Paris
France

Notified Body:
BSI Group The Netherlands B.V.
Notified Body Number: 2797

Regulation (EU) 2017/745 on Medical Devices (MDR)

Scope:
Design, manufacture and distribution of Class IIa and IIb medical devices including surgical instruments and diagnostic equipment.

Certificate Type:
EU Quality Management System Certificate

Date of Issue: 15 January 2026
Valid Until: 15 January 2031"""

default_doc_text = """EU DECLARATION OF CONFORMITY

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
Regulatory Affairs Director"""

default_technical_file_text = """TECHNICAL FILE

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
ISO 13485, ISO 14971, IEC 60601, IEC 62304, IEC 62366"""

default_cer_text = """CLINICAL EVALUATION REPORT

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
MEDDEV 2.7/1 Rev 4, ISO 14971"""

default_rmf_text = """RISK MANAGEMENT FILE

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
ISO 14971:2019, ISO 13485, IEC 60601, IEC 62304, IEC 62366"""

default_gspr_text = """GSPR CHECKLIST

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
ISO 14971, ISO 10993, IEC 60601, IEC 62304, IEC 62366, ISO 20417"""

default_ifu_text = """INSTRUCTIONS FOR USE

Device Name: Smart Infusion Pump
Model: SIP-900
Manufacturer: MedTech Innovation SARL

Intended Purpose:
This device is intended for controlled infusion of fluids in hospital environments.

Indications for Use:
For professional healthcare use in adult and pediatric patients under medical supervision.

Contraindications:
Do not use for flammable anesthetic delivery.

Warnings and Precautions:
Read all instructions before use.
Do not use if the device is damaged.
Monitor the patient during infusion.

Target Users:
Healthcare professionals trained in infusion therapy.

Instructions for Use:
1. Connect the device to power.
2. Install the infusion set.
3. Program the infusion parameters.
4. Start infusion and monitor the patient.

Installation / Setup:
Check accessories before first use and complete initial setup according to hospital procedure.

Cleaning / Disinfection:
Clean external surfaces with approved disinfectant after each use.

Maintenance / Calibration:
Perform preventive maintenance every 12 months.

Residual Risks:
Residual risks include interruption of infusion due to misuse or technical failure.

Undesirable Side Effects:
Incorrect flow delivery may result in delayed therapy.

Storage Conditions:
Store between 5°C and 35°C in a dry environment.

Expected Lifetime:
Service life is 5 years.

Disposal Instructions:
Dispose of the device according to local regulations for electronic medical equipment.

Accessories and Compatibility:
Use only approved infusion sets and accessories.

Symbols:
Refer to labeling symbols section for device markings and warnings.

Standards:
ISO 20417, ISO 14971, IEC 60601, IEC 62366"""

default_pms_plan_text = """POST-MARKET SURVEILLANCE PLAN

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
ISO 13485, ISO 14971"""

default_triage_docs = {
    "technical_file.txt": default_technical_file_text,
    "cer.txt": default_cer_text,
    "rmf.txt": default_rmf_text,
    "gspr.txt": default_gspr_text,
    "ifu.txt": default_ifu_text,
    "pms_plan.txt": default_pms_plan_text,
}


# =========================================================
# UI
# =========================================================
st.title("📄 MDR AI Regulatory Auditor - Test Interface")
st.caption(
    "Audit de certificats ISO 13485, certificats CE, Déclarations de Conformité, "
    "Technical Files, CER, Risk Management Files, GSPR Checklists, IFU, PMS Plan, "
    "Document Triage Audit et Cross-Document Audit"
)

col1, col2 = st.columns([1, 2])

with col1:
    st.subheader("Configuration")

    document_type = st.selectbox(
        "Type d’audit",
        [
            "ISO 13485 Certificate",
            "CE Certificate",
            "EU Declaration of Conformity",
            "Technical File",
            "Clinical Evaluation Report",
            "Risk Management File",
            "GSPR Checklist",
            "Instructions for Use (IFU)",
            "PMS Plan",
            "Document Triage Audit",
            "Cross-Document Audit",
        ]
    )

    if document_type not in ["Cross-Document Audit", "Document Triage Audit"]:
        input_mode = st.radio("Mode d’entrée", ["Paste Text", "Upload PDF"])
    else:
        input_mode = "Paste Text"

    uploaded_file = None

    if input_mode == "Upload PDF":
        uploaded_file = st.file_uploader("Upload PDF", type=["pdf"])

        if uploaded_file and not PDF_SUPPORT:
            st.error("pdfplumber n'est pas installé. Installe-le avec: pip install pdfplumber")

    st.markdown("---")
    st.info("Conseil : commence par tester avec du texte brut, puis passe au PDF.")


with col2:
    st.subheader("Contenu du document")

    if document_type == "Cross-Document Audit":
        st.markdown("### Technical File")
        tf_text = st.text_area("Technical File", value=default_technical_file_text, height=180)

        st.markdown("### Clinical Evaluation Report")
        cer_text = st.text_area("Clinical Evaluation Report", value=default_cer_text, height=180)

        st.markdown("### Risk Management File")
        rmf_text = st.text_area("Risk Management File", value=default_rmf_text, height=180)

        st.markdown("### GSPR Checklist")
        gspr_text = st.text_area("GSPR Checklist", value=default_gspr_text, height=180)

        st.markdown("### Instructions for Use (IFU)")
        ifu_text = st.text_area("Instructions for Use (IFU)", value=default_ifu_text, height=180)

        audit_clicked = st.button("🚀 Run Cross-Document Audit", use_container_width=True)

    elif document_type == "Document Triage Audit":
        st.markdown("### Document 1")
        triage_filename_1 = st.text_input("Filename 1", value="technical_file.txt")
        triage_text_1 = st.text_area("Text 1", value=default_technical_file_text, height=180)

        st.markdown("### Document 2")
        triage_filename_2 = st.text_input("Filename 2", value="cer.txt")
        triage_text_2 = st.text_area("Text 2", value=default_cer_text, height=180)

        st.markdown("### Document 3")
        triage_filename_3 = st.text_input("Filename 3", value="rmf.txt")
        triage_text_3 = st.text_area("Text 3", value=default_rmf_text, height=180)

        st.markdown("### Document 4")
        triage_filename_4 = st.text_input("Filename 4", value="gspr.txt")
        triage_text_4 = st.text_area("Text 4", value=default_gspr_text, height=180)

        st.markdown("### Document 5")
        triage_filename_5 = st.text_input("Filename 5", value="ifu.txt")
        triage_text_5 = st.text_area("Text 5", value=default_ifu_text, height=180)

        st.markdown("### Document 6 (optionnel)")
        triage_filename_6 = st.text_input("Filename 6", value="pms_plan.txt")
        triage_text_6 = st.text_area("Text 6", value=default_pms_plan_text, height=180)

        audit_clicked = st.button("🚀 Run Document Triage Audit", use_container_width=True)

    else:
        if document_type == "ISO 13485 Certificate":
            default_text = default_iso_text
        elif document_type == "CE Certificate":
            default_text = default_ce_text
        elif document_type == "EU Declaration of Conformity":
            default_text = default_doc_text
        elif document_type == "Technical File":
            default_text = default_technical_file_text
        elif document_type == "Clinical Evaluation Report":
            default_text = default_cer_text
        elif document_type == "Risk Management File":
            default_text = default_rmf_text
        elif document_type == "GSPR Checklist":
            default_text = default_gspr_text
        elif document_type == "PMS Plan":
            default_text = default_pms_plan_text
        else:
            default_text = default_ifu_text

        if input_mode == "Paste Text":
            document_text = st.text_area(
                "Colle ici le texte du document",
                value=default_text,
                height=360
            )
        else:
            document_text = ""
            if uploaded_file and PDF_SUPPORT:
                try:
                    document_text = extract_text_from_pdf(uploaded_file)
                    st.success("Texte extrait du PDF avec succès.")
                    st.text_area("Texte extrait", value=document_text, height=360)
                except Exception as e:
                    st.error(f"Erreur lors de l’extraction PDF: {e}")

        audit_clicked = st.button("🚀 Run Audit", use_container_width=True)


# =========================================================
# EXECUTION
# =========================================================
if audit_clicked:
    try:
        if document_type == "Cross-Document Audit":
            if not tf_text.strip() or not cer_text.strip() or not rmf_text.strip() or not gspr_text.strip() or not ifu_text.strip():
                st.warning("Ajoute les 5 documents pour lancer le cross-document audit.")
            else:
                tf_result = audit_technical_file(tf_text)
                cer_result = audit_cer(cer_text)
                rmf_result = audit_risk_management_file(rmf_text)
                gspr_result = audit_gspr_checklist(gspr_text)
                ifu_result = audit_ifu(ifu_text, language="English")

                cross_result = audit_cross_document_consistency(
                    technical_file_result=tf_result,
                    cer_result=cer_result,
                    rmf_result=rmf_result,
                    gspr_result=gspr_result,
                    ifu_result=ifu_result
                )

                st.markdown("## Résultats des audits individuels")
                with st.expander("Technical File"):
                    st.json(tf_result)
                with st.expander("CER"):
                    st.json(cer_result)
                with st.expander("RMF"):
                    st.json(rmf_result)
                with st.expander("GSPR"):
                    st.json(gspr_result)
                with st.expander("IFU"):
                    st.json(ifu_result)

                st.markdown("## Résultat du Cross-Document Audit")
                render_result(cross_result, document_type)

        elif document_type == "Document Triage Audit":
            triage_documents = []

            if triage_text_1.strip():
                triage_documents.append({"filename": triage_filename_1.strip() or "document_1.txt", "text": triage_text_1})
            if triage_text_2.strip():
                triage_documents.append({"filename": triage_filename_2.strip() or "document_2.txt", "text": triage_text_2})
            if triage_text_3.strip():
                triage_documents.append({"filename": triage_filename_3.strip() or "document_3.txt", "text": triage_text_3})
            if triage_text_4.strip():
                triage_documents.append({"filename": triage_filename_4.strip() or "document_4.txt", "text": triage_text_4})
            if triage_text_5.strip():
                triage_documents.append({"filename": triage_filename_5.strip() or "document_5.txt", "text": triage_text_5})
            if triage_text_6.strip():
                triage_documents.append({"filename": triage_filename_6.strip() or "document_6.txt", "text": triage_text_6})

            if not triage_documents:
                st.warning("Ajoute au moins un document pour lancer le document triage audit.")
            else:
                triage_result = audit_document_triage(triage_documents)

                st.markdown("## Résultat du Document Triage Audit")
                render_result(triage_result, document_type)

                if "triaged_documents" in triage_result:
                    st.markdown("## Documents triés")
                    for doc in triage_result["triaged_documents"]:
                        with st.expander(doc.get("filename", "document")):
                            st.json(doc)

        else:
            if not document_text or not document_text.strip():
                st.warning("Ajoute ou colle d’abord le contenu du document.")
            else:
                result = run_audit(document_type, document_text)
                render_result(result, document_type)

    except Exception as e:
        st.error(f"Erreur pendant l’audit : {e}")