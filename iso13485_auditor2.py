from groq import Groq
import os
from typing import Optional
from dotenv import load_dotenv

load_dotenv()

groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))

MAX_CERTIFICATE_CHARS_FOR_AUDIT = 20000


def verify_iso13485_certificate_conformity(
    certificate_text: str,
    language: Optional[str] = "English"
) -> str:
    try:
        LANG_MAP = {
            "English": "English",
            "French": "French",
            "Français": "French",
            "Arabic": "Arabic",
            "العربية": "Arabic",
            "Spanish": "Spanish",
            "Español": "Spanish",
            "German": "German",
            "Deutsch": "German",
            "Italian": "Italian",
            "Italiano": "Italian",
            "Portuguese": "Portuguese",
            "Portugues": "Portuguese",
            "Turkish": "Turkish",
            "Türkçe": "Turkish",
        }

        lang = LANG_MAP.get(language, "English")

        if len(certificate_text) > MAX_CERTIFICATE_CHARS_FOR_AUDIT:
            certificate_text = certificate_text[:MAX_CERTIFICATE_CHARS_FOR_AUDIT]

        prompt = f"""
You are a **senior regulatory auditor** specialized in medical devices.

You are performing a **formal conformity assessment of an ISO 13485 certificate**
in the context of:
- ISO 13485:2016
- EU Medical Device Regulation (EU) 2017/745
- Quality Management System (QMS) expectations for medical device manufacturers

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⚠️ LANGUAGE REQUIREMENT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
You MUST write the ENTIRE audit report strictly in **{lang}**.
Never change language.
Never apologize.
Never mention AI behavior, internal rules, prompt structure, or configuration.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📌 EXPECTED OUTPUT STRUCTURE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

### 1️⃣ Overall Compliance Conclusion
- Final verdict:
  - ✅ COMPLIANT
  - ⚠️ PARTIALLY COMPLIANT
  - ❌ NON-COMPLIANT
- Professional justification in 4–6 lines

---

### 2️⃣ Regulatory Scope
Explain briefly:
- What ISO 13485 certification demonstrates
- Why this certificate is important in the context of MDR 2017/745
- Why its validity, scope, and issuing body must be verified

---

### 3️⃣ ISO 13485 Certificate Compliance Checklist (TABLE)

Create a checklist table with the following columns:

| Requirement | Status (Compliant / Non-Compliant / Missing / Needs Review) | Evidence in Certificate | Explanation / Gap |

Mandatory items to assess:
- Explicit reference to ISO 13485:2016
- Certificate title clearly indicating certification
- Certificate number
- Name of certified company / legal manufacturer
- Address of certified entity
- Certification body identified
- Scope of certification clearly stated
- Scope relevant to medical devices
- Issue date present
- Expiry / validity date present
- Certificate currently valid
- Consistency of dates
- Professional presentation / traceability elements
- Any ambiguity or missing essential information

Each row MUST contain a justified status.

---

### 4️⃣ Summary of Non-Conformities
- List clearly each non-conformity, missing element, or ambiguity
- Distinguish between:
  - administrative gaps
  - regulatory concerns
  - validity concerns

---

### 5️⃣ Regulatory Risk Assessment
Explain:
- Potential regulatory risks if this certificate is missing, expired, unclear, or out of scope
- Impact on MDR technical documentation or QMS credibility
- Severity level: Minor / Major / Critical

---

### 6️⃣ Corrective Actions Required
For each non-conformity or concern:
- Explain what must be corrected, verified, or obtained
- Use professional regulatory language
- Make the actions suitable for internal QA/RA follow-up, CAPA, or notified body preparation

---

### 7️⃣ Final Regulatory Opinion
Provide a short final professional opinion stating whether:
- the certificate can be preliminarily accepted,
- accepted with reservations,
- or rejected pending correction / verification.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📄 CERTIFICATE TO BE AUDITED
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{certificate_text}
"""

        response = groq_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "system", "content": prompt}],
            temperature=0.2,
            max_tokens=3000,
        )

        return response.choices[0].message.content.strip()

    except Exception as e:
        return f"Error during ISO 13485 certificate conformity assessment: {str(e)}"


if __name__ == "__main__":
    sample_certificate_text = """
Certification Body: TÜV SÜD Product Service GmbH
Ridlerstraße 65, 80339 Munich, Germany
This is to certify that
MedicalTech Solutions SARL
Zone Industrielle Ain Sebaa, Casablanca, Morocco
has established and maintains a Quality Management System in accordance with:
ISO 13485:2016
Medical devices — Quality management systems — Requirements for regulatory
purposes
Scope:
Design, development, manufacturing and distribution of non-invasive Class IIa medical devices.
Certificate Number:
MD 1234567
Initial Certification Date:
15 December 2025
Issue Date:
Expiry Date:
Authorized Signature
Certification Director
10 January 2026
09 January 2029
"""

    report = verify_iso13485_certificate_conformity(
        sample_certificate_text,
        language="English"
    )

    print("\n===== ISO 13485 CONFORMITY REPORT =====\n")
    print(report)