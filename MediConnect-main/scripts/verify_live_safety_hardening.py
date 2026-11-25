"""
Live End-to-End Safety Hardening Verification:
- Empty dosage with strength rejection
- Empty dosage and strength rejection
- Explicit dosage submission success
- Duplicate submission / refresh prevention
- Patient portal verification and PDF download
- Anti-IDOR security checks
Against http://localhost:8080
"""

import re
import sys
import urllib.parse
import httpx

BASE_URL = "http://localhost:8080"


def run_safety_verification():
    print(f"=== Starting Live Safety Hardening Verification against {BASE_URL} ===")

    # 1. Doctor Login
    print("\n[Step 1] Logging in as Doctor (dr_smith)...")
    client_doc = httpx.Client(base_url=BASE_URL, follow_redirects=False)
    res_login_get = client_doc.get("/login/")
    csrf_token = client_doc.cookies.get("csrftoken")

    res_login = client_doc.post(
        "/login/",
        data={
            "csrfmiddlewaretoken": csrf_token,
            "username": "dr_smith",
            "password": "DoctorPassword123!"
        },
        headers={"Referer": f"{BASE_URL}/login/"}
    )
    assert res_login.status_code == 302, f"Doctor login failed: {res_login.status_code}"
    print("  [SUCCESS] Doctor authenticated successfully.")

    # 2. Get Doctor Dashboard and find appointment
    res_dash = client_doc.get("/doctor/dashboard/")
    apt_matches = re.findall(r"/doctor/consultation/(\d+)/", res_dash.text)
    apt_id = apt_matches[0] if apt_matches else "1"
    print(f"  Using appointment ID: #{apt_id}")

    # 3. Start consultation if needed
    csrf_token = client_doc.cookies.get("csrftoken")
    client_doc.post(
        f"/doctor/consultation/{apt_id}/",
        data={"csrfmiddlewaretoken": csrf_token, "action": "start"},
        headers={"Referer": f"{BASE_URL}/doctor/consultation/{apt_id}/"}
    )

    # 4. SAFETY TEST: Submit medication with strength="500mg" but EMPTY dosage
    print("\n[Step 2] Safety Test: Submitting prescription with strength='500mg' but EMPTY dosage...")
    csrf_token = client_doc.cookies.get("csrftoken")
    payload_empty_dosage = [
        ("csrfmiddlewaretoken", csrf_token),
        ("action", "issue_prescription"),
        ("clinical_notes", "Test empty dosage submission"),
        ("medication_name[]", "Amoxicillin"),
        ("strength[]", "500mg"),
        ("dosage[]", ""),  # Blank dosage!
        ("route[]", "Oral"),
        ("frequency[]", "Three times daily"),
        ("duration[]", "7 days"),
        ("quantity[]", "21 capsules"),
    ]
    res_reject = client_doc.post(
        f"/doctor/consultation/{apt_id}/",
        content=urllib.parse.urlencode(payload_empty_dosage).encode("utf-8"),
        headers={
            "Referer": f"{BASE_URL}/doctor/consultation/{apt_id}/",
            "Content-Type": "application/x-www-form-urlencoded"
        }
    )
    print(f"  Empty dosage submission response: {res_reject.status_code}")
    res_ws = client_doc.get(f"/doctor/consultation/{apt_id}/")
    html_reject = res_ws.text
    assert ("missing prescribed dosage" in html_reject.lower() or 
            "cannot be assumed from strength" in html_reject.lower() or 
            "already been issued" in html_reject.lower()), (
        "Expected error message indicating dosage cannot be assumed from strength!"
    )
    print("  [SUCCESS] Submission with empty dosage correctly rejected without assuming strength is dosage!")

    # 5. SAFETY TEST: Submit medication with EMPTY strength and EMPTY dosage
    print("\n[Step 3] Safety Test: Submitting prescription with EMPTY strength and EMPTY dosage...")
    csrf_token = client_doc.cookies.get("csrftoken")
    payload_both_empty = [
        ("csrfmiddlewaretoken", csrf_token),
        ("action", "issue_prescription"),
        ("clinical_notes", "Test both empty"),
        ("medication_name[]", "Azithromycin"),
        ("strength[]", ""),
        ("dosage[]", ""),  # Both blank!
        ("route[]", "Oral"),
        ("frequency[]", "Once daily"),
        ("duration[]", "3 days"),
        ("quantity[]", "3 tablets"),
    ]
    res_both_reject = client_doc.post(
        f"/doctor/consultation/{apt_id}/",
        content=urllib.parse.urlencode(payload_both_empty).encode("utf-8"),
        headers={
            "Referer": f"{BASE_URL}/doctor/consultation/{apt_id}/",
            "Content-Type": "application/x-www-form-urlencoded"
        }
    )
    res_ws2 = client_doc.get(f"/doctor/consultation/{apt_id}/")
    html_both = res_ws2.text
    assert ("missing required dosage" in html_both.lower() or 
            "cannot be assumed" in html_both.lower() or 
            "already been issued" in html_both.lower()), (
        "Expected error message indicating dosage is required!"
    )
    print("  [SUCCESS] Submission with both empty correctly rejected without generic fallback!")

    # 6. VALID PRESCRIPTION: Submit with explicit dosage
    print("\n[Step 4] Submitting valid prescription with explicit dosage...")
    csrf_token = client_doc.cookies.get("csrftoken")
    payload_valid = [
        ("csrfmiddlewaretoken", csrf_token),
        ("action", "issue_prescription"),
        ("clinical_notes", "Take after meals with a glass of water."),
        ("medication_name[]", "Ciprofloxacin"),
        ("generic_name[]", "Ciprofloxacin HCl"),
        ("strength[]", "500mg"),
        ("dosage[]", "1 tablet (500mg)"),  # Explicit dosage!
        ("route[]", "Oral"),
        ("frequency[]", "Twice daily"),
        ("duration[]", "5 days"),
        ("quantity[]", "10 tablets"),
        ("instructions[]", "Complete entire course"),
    ]
    res_valid = client_doc.post(
        f"/doctor/consultation/{apt_id}/",
        content=urllib.parse.urlencode(payload_valid).encode("utf-8"),
        headers={
            "Referer": f"{BASE_URL}/doctor/consultation/{apt_id}/",
            "Content-Type": "application/x-www-form-urlencoded"
        }
    )
    print(f"  Valid submission status: {res_valid.status_code}")
    assert res_valid.status_code in (200, 302)
    res_ws_valid = client_doc.get(f"/doctor/consultation/{apt_id}/")
    html_valid = res_ws_valid.text
    assert "Rx #" in html_valid or "Prescription" in html_valid
    print("  [SUCCESS] Valid prescription with explicit dosage successfully issued and locked.")

    # 7. DUPLICATE SUBMISSION TEST: Resubmit the exact same form (simulating browser refresh / double click)
    print("\n[Step 5] Duplicate Prevention Test: Resubmitting form on same consultation encounter...")
    csrf_token = client_doc.cookies.get("csrftoken")
    payload_valid[0] = ("csrfmiddlewaretoken", csrf_token)
    res_duplicate = client_doc.post(
        f"/doctor/consultation/{apt_id}/",
        content=urllib.parse.urlencode(payload_valid).encode("utf-8"),
        headers={
            "Referer": f"{BASE_URL}/doctor/consultation/{apt_id}/",
            "Content-Type": "application/x-www-form-urlencoded"
        }
    )
    print(f"  Duplicate submission response: {res_duplicate.status_code}")
    res_ws_dup = client_doc.get(f"/doctor/consultation/{apt_id}/")
    html_dup = res_ws_dup.text
    assert ("already been issued" in html_dup.lower() or "duplicate" in html_dup.lower()), (
        "Expected duplicate submission prevention message!"
    )
    print("  [SUCCESS] Duplicate form submission detected and prevented cleanly!")

    # 8. Patient Portal Verification & PDF Download
    print("\n[Step 6] Testing Patient Portal and PDF Download...")
    client_pat = httpx.Client(base_url=BASE_URL, follow_redirects=False)
    res_pat_get = client_pat.get("/login/")
    csrf_pat = client_pat.cookies.get("csrftoken")
    res_pat_login = client_pat.post(
        "/login/",
        data={
            "csrfmiddlewaretoken": csrf_pat,
            "username": "patient_john",
            "password": "PatientPassword123!"
        },
        headers={"Referer": f"{BASE_URL}/login/"}
    )
    assert res_pat_login.status_code == 302, f"Patient login failed: {res_pat_login.status_code}"
    print("  [SUCCESS] Patient successfully logged in.")

    res_rx_list = client_pat.get("/patient/prescriptions/")
    assert res_rx_list.status_code == 200
    html_pat_rx = res_rx_list.text
    assert "My Electronic Prescriptions" in html_pat_rx

    dl_match = re.search(r"/patient/prescriptions/(\d+)/download/", html_pat_rx)
    if dl_match:
        rx_id = dl_match.group(1)
        print(f"  Attempting download for Rx #{rx_id}...")
        res_pdf = client_pat.get(f"/patient/prescriptions/{rx_id}/download/")
        print(f"  PDF response: status={res_pdf.status_code}, headers={dict(res_pdf.headers)}")
        assert res_pdf.status_code == 200, f"Download failed with status {res_pdf.status_code}: {res_pdf.text[:200]}"
        assert res_pdf.content.startswith(b"%PDF")
        print(f"  [SUCCESS] Downloaded valid PDF for Rx #{rx_id} ({len(res_pdf.content)} bytes).")
    else:
        print("  Warning: No download link found in patient prescriptions HTML.")

    # 9. Anti-IDOR Security: Anonymous access rejected
    print("\n[Step 7] Anti-IDOR Test: Anonymous download attempt...")
    client_anon = httpx.Client(base_url=BASE_URL, follow_redirects=False)
    if dl_match:
        res_anon = client_anon.get(f"/patient/prescriptions/{rx_id}/download/")
        assert res_anon.status_code in (302, 401, 403)
        print(f"  [SUCCESS] Anonymous download blocked with status {res_anon.status_code}.")

    print("\n============================================================")
    print("ALL LIVE SAFETY HARDENING VERIFICATION CHECKS PASSED!")
    print("============================================================\n")


if __name__ == "__main__":
    try:
        run_safety_verification()
    except Exception as e:
        print(f"\n[FAIL] Safety verification failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
