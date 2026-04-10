import json
from certificat_ce1 import audit_ce_certificate


TEST_CASES = [
    {
        "name": "CE valid certificate",
        "expected_status": "Compliant",
        "text": """
EU QUALITY MANAGEMENT SYSTEM CERTIFICATE

Certificate Number: CE-2797-2026-001

Issued to:
MEDTECH INNOVATION SARL
12 Avenue de la Santé
75013 Paris
France

Notified Body:
BSI Group The Netherlands B.V.
Notified Body Number: 2797

This certificate confirms that the Quality Management System of the above organization has been assessed and found to comply with:

Regulation (EU) 2017/745 on Medical Devices (MDR)

Scope:
Design, manufacture and distribution of Class IIa and IIb medical devices including surgical instruments and diagnostic equipment.

Certificate Type:
EU Quality Management System Certificate

Date of Issue: 15 January 2026
Valid Until: 15 January 2031

Signed on behalf of BSI Group The Netherlands B.V.
Authorized Signatory
Dr. John Smith
"""
    },
    {
        "name": "CE expired certificate",
        "expected_status": "Non-Compliant",
        "text": """
EU QUALITY MANAGEMENT SYSTEM CERTIFICATE

Certificate Number: CE-2797-2020-002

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

Date of Issue: 15 January 2020
Valid Until: 15 January 2024

Signed on behalf of BSI Group The Netherlands B.V.
"""
    },
    {
        "name": "Missing notified body number",
        "expected_status": "Non-Compliant",
        "text": """
EU QUALITY MANAGEMENT SYSTEM CERTIFICATE

Certificate Number: CE-2797-2026-003

Issued to:
MEDTECH INNOVATION SARL
12 Avenue de la Santé
75013 Paris
France

Notified Body:
BSI Group The Netherlands B.V.

Regulation (EU) 2017/745 on Medical Devices (MDR)

Scope:
Design, manufacture and distribution of Class IIa and IIb medical devices.

Certificate Type:
EU Quality Management System Certificate

Date of Issue: 15 January 2026
Valid Until: 15 January 2031
"""
    },
    {
        "name": "Missing MDR reference",
        "expected_status": "Non-Compliant",
        "text": """
EU QUALITY MANAGEMENT SYSTEM CERTIFICATE

Certificate Number: CE-2797-2026-004

Issued to:
MEDTECH INNOVATION SARL
12 Avenue de la Santé
75013 Paris
France

Notified Body:
BSI Group The Netherlands B.V.
Notified Body Number: 2797

Scope:
Design, manufacture and distribution of Class IIa and IIb medical devices.

Certificate Type:
EU Quality Management System Certificate

Date of Issue: 15 January 2026
Valid Until: 15 January 2031
"""
    },
    {
        "name": "Unknown notified body",
        "expected_status": "Non-Compliant",
        "text": """
EU QUALITY MANAGEMENT SYSTEM CERTIFICATE

Certificate Number: CE-9999-2026-005

Issued to:
GLOBAL MEDICAL DEVICES LTD
Berlin
Germany

Notified Body:
Global Medical Certification Agency
Notified Body Number: 9999

Regulation (EU) 2017/745 on Medical Devices (MDR)

Scope:
Manufacture of Class IIb medical devices.

Certificate Type:
EU Quality Management System Certificate

Date of Issue: 01 February 2026
Valid Until: 01 February 2031
"""
    },
    {
        "name": "Missing certificate number",
        "expected_status": "Non-Compliant",
        "text": """
EU QUALITY MANAGEMENT SYSTEM CERTIFICATE

Issued to:
MEDTECH INNOVATION SARL
Paris
France

Notified Body:
BSI Group The Netherlands B.V.
Notified Body Number: 2797

Regulation (EU) 2017/745 on Medical Devices (MDR)

Scope:
Design and manufacture of Class IIa medical devices.

Certificate Type:
EU Quality Management System Certificate

Date of Issue: 15 January 2026
Valid Until: 15 January 2031
"""
    },
]


def run_test_case(case: dict) -> dict:
    result = audit_ce_certificate(case["text"])
    actual_status = result.get("status", "UNKNOWN")
    passed = actual_status == case["expected_status"]

    return {
        "name": case["name"],
        "expected_status": case["expected_status"],
        "actual_status": actual_status,
        "passed": passed,
        "score": result.get("score"),
        "findings": result.get("findings", []),
        "full_result": result,
    }


def main():
    print("\n========== CE CERTIFICATE TESTS ==========\n")

    total = len(TEST_CASES)
    passed_count = 0
    all_results = []

    for i, case in enumerate(TEST_CASES, start=1):
        test_result = run_test_case(case)
        all_results.append(test_result)

        if test_result["passed"]:
            passed_count += 1
            verdict = "PASS"
        else:
            verdict = "FAIL"

        print(f"[{i}/{total}] {verdict} - {test_result['name']}")
        print(f"  Expected: {test_result['expected_status']}")
        print(f"  Actual  : {test_result['actual_status']}")
        print(f"  Score   : {test_result['score']}")

        if not test_result["passed"]:
            print("  Findings:")
            for finding in test_result["findings"]:
                req = finding.get("requirement", "Unknown requirement")
                status = finding.get("status", "Unknown status")
                comment = finding.get("comment", "")
                print(f"    - {req}: {status} | {comment}")

        print()

    print("========== SUMMARY ==========")
    print(f"Passed: {passed_count}/{total}")
    print(f"Failed: {total - passed_count}/{total}")

    print("\n========== FULL JSON RESULTS ==========\n")
    print(json.dumps(all_results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()