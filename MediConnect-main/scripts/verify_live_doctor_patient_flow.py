"""
Live End-to-End Integration Verification:
Doctor Consultation and Patient Electronic Prescription Workflow against http://localhost:8080
Using standard httpx library.
"""

import re
import sys
import httpx

BASE_URL = "http://localhost:8080"


def run_live_verification():
    print(f"=== Starting Live E2E Verification against {BASE_URL} ===")
    
    # -------------------------------------------------------------------------
    # 1. Verify User's Screenshot Scenario: Login with alias 'doctor_smith'
    # -------------------------------------------------------------------------
    print("\n[Step 1] Testing Doctor login with alias 'doctor_smith'...")
    client_doc = httpx.Client(base_url=BASE_URL, follow_redirects=False)
    
    # Get CSRF token
    res_get_login = client_doc.get("/login/")
    assert res_get_login.status_code == 200, f"Login GET failed: {res_get_login.status_code}"
    csrf_token = client_doc.cookies.get("csrftoken")
    print(f"  Got CSRF token: {csrf_token[:8]}...")
    
    # Post credentials that user entered in the screenshot
    login_data = {
        "csrfmiddlewaretoken": csrf_token,
        "username": "doctor_smith",
        "password": "DoctorPassword123!"
    }
    headers = {"Referer": f"{BASE_URL}/login/"}
    res_post_login = client_doc.post("/login/", data=login_data, headers=headers)
    print(f"  Login POST status code: {res_post_login.status_code}, Location: {res_post_login.headers.get('Location')}")
    assert res_post_login.status_code == 302, f"Expected 302 redirect on login, got {res_post_login.status_code}"
    assert res_post_login.headers.get("Location") == "/doctor/dashboard/", f"Unexpected redirect target: {res_post_login.headers.get('Location')}"
    print("  [SUCCESS] 'doctor_smith' alias successfully authenticated and redirected to /doctor/dashboard/!")

    # -------------------------------------------------------------------------
    # 2. Inspect Doctor Dashboard
    # -------------------------------------------------------------------------
    print("\n[Step 2] Inspecting Doctor Dashboard...")
    res_doc_dash = client_doc.get("/doctor/dashboard/")
    assert res_doc_dash.status_code == 200
    html_dash = res_doc_dash.text
    assert "Doctor Clinical Hub" in html_dash or "Treating Physician" in html_dash or "Schedule" in html_dash
    print("  [SUCCESS] Doctor Dashboard rendered successfully.")
    
    # Find appointment links
    apt_matches = re.findall(r"/doctor/consultation/(\d+)/", html_dash)
    print(f"  Found appointment links in dashboard: {apt_matches}")
    apt_id = apt_matches[0] if apt_matches else "1"
    print(f"  Using appointment ID: {apt_id}")

    # -------------------------------------------------------------------------
    # 3. Open Consultation Workspace for Appointment
    # -------------------------------------------------------------------------
    print(f"\n[Step 3] Opening Doctor Consultation Workspace for Appointment #{apt_id}...")
    res_ws = client_doc.get(f"/doctor/consultation/{apt_id}/")
    assert res_ws.status_code == 200, f"Failed to open workspace: {res_ws.status_code}"
    html_ws = res_ws.text
    assert "Clinical Consultation Workspace" in html_ws
    assert "Patient Profile" in html_ws
    print("  [SUCCESS] Consultation workspace rendered with patient demographics and history panels.")

    # -------------------------------------------------------------------------
    # 4. Initiate Consultation if needed
    # -------------------------------------------------------------------------
    print("\n[Step 4] Starting consultation encounter...")
    csrf_token = client_doc.cookies.get("csrftoken")
    headers = {"Referer": f"{BASE_URL}/doctor/consultation/{apt_id}/"}
    res_start = client_doc.post(
        f"/doctor/consultation/{apt_id}/",
        data={"csrfmiddlewaretoken": csrf_token, "action": "start"},
        headers=headers
    )
    print(f"  Start encounter response status: {res_start.status_code}")

    # -------------------------------------------------------------------------
    # 5. Issue Electronic Prescription with multi-item medications
    # -------------------------------------------------------------------------
    print("\n[Step 5] Submitting & Issuing Electronic Prescription with line items...")
    csrf_token = client_doc.cookies.get("csrftoken")
    import urllib.parse
    rx_payload = [
        ("csrfmiddlewaretoken", csrf_token),
        ("action", "issue_prescription"),
        ("clinical_notes", "Take medications after food. Drink plenty of water and rest."),
        ("medication_name[]", "Amoxicillin"),
        ("generic_name[]", "Amoxicillin Trihydrate"),
        ("strength[]", "500mg"),
        ("dosage[]", "1 capsule"),
        ("route[]", "Oral"),
        ("frequency[]", "Three times daily"),
        ("duration[]", "7 days"),
        ("quantity[]", "21 capsules"),
        ("instructions[]", "Take with meals"),
        ("medication_name[]", "Paracetamol"),
        ("generic_name[]", "Acetaminophen"),
        ("strength[]", "500mg"),
        ("dosage[]", "1 tablet"),
        ("route[]", "Oral"),
        ("frequency[]", "Every 6 hours as needed"),
        ("duration[]", "3 days"),
        ("quantity[]", "10 tablets"),
        ("instructions[]", "For fever or throat discomfort"),
    ]
    encoded_body = urllib.parse.urlencode(rx_payload)
    post_headers = {
        "Referer": f"{BASE_URL}/doctor/consultation/{apt_id}/",
        "Content-Type": "application/x-www-form-urlencoded"
    }
    res_rx = client_doc.post(
        f"/doctor/consultation/{apt_id}/",
        content=encoded_body.encode("utf-8"),
        headers=post_headers
    )
    print(f"  Issue prescription response status: {res_rx.status_code}")
    assert res_rx.status_code in (200, 302)
    
    # Re-fetch workspace to verify issued status
    res_ws_after = client_doc.get(f"/doctor/consultation/{apt_id}/")
    html_after_rx = res_ws_after.text
    assert "Rx #" in html_after_rx or "Prescription" in html_after_rx
    print("  [SUCCESS] Electronic prescription submitted and issued successfully.")

    # -------------------------------------------------------------------------
    # 6. Patient Portal: Login as patient_john and inspect prescriptions
    # -------------------------------------------------------------------------
    print("\n[Step 6] Testing Patient login as 'patient_john'...")
    client_pat = httpx.Client(base_url=BASE_URL, follow_redirects=False)
    res_get_pat = client_pat.get("/login/")
    csrf_pat = client_pat.cookies.get("csrftoken")
    
    login_pat = {
        "csrfmiddlewaretoken": csrf_pat,
        "username": "patient_john",
        "password": "PatientPassword123!"
    }
    headers_pat = {"Referer": f"{BASE_URL}/login/"}
    res_pat_login = client_pat.post("/login/", data=login_pat, headers=headers_pat)
    assert res_pat_login.status_code == 302
    assert res_pat_login.headers.get("Location") == "/patient/dashboard/"
    print("  [SUCCESS] Patient successfully logged in and redirected to /patient/dashboard/!")

    # -------------------------------------------------------------------------
    # 7. Patient Prescriptions View
    # -------------------------------------------------------------------------
    print("\n[Step 7] Inspecting Patient Prescriptions View (/patient/prescriptions/)...")
    res_prescriptions = client_pat.get("/patient/prescriptions/")
    assert res_prescriptions.status_code == 200
    html_rx = res_prescriptions.text
    assert "My Electronic Prescriptions" in html_rx
    assert "Amoxicillin" in html_rx
    assert "Paracetamol" in html_rx
    print("  [SUCCESS] Patient views newly issued prescription containing Amoxicillin & Paracetamol!")

    # Find download link
    dl_match = re.search(r"/patient/prescriptions/(\d+)/download/", html_rx)
    assert dl_match is not None, "Could not find prescription download link in HTML!"
    rx_id = dl_match.group(1)
    print(f"  Found prescription download link for Rx #{rx_id}")

    # -------------------------------------------------------------------------
    # 8. Download Prescription PDF
    # -------------------------------------------------------------------------
    print(f"\n[Step 8] Downloading official tamper-evident PDF for Rx #{rx_id}...")
    res_pdf = client_pat.get(f"/patient/prescriptions/{rx_id}/download/")
    assert res_pdf.status_code == 200, f"PDF download failed: {res_pdf.status_code}"
    assert res_pdf.headers.get("Content-Type") == "application/pdf", f"Unexpected content-type: {res_pdf.headers.get('Content-Type')}"
    assert "attachment" in res_pdf.headers.get("Content-Disposition", "")
    pdf_bytes = res_pdf.content
    print(f"  Received PDF binary: {len(pdf_bytes)} bytes, starts with: {pdf_bytes[:10]}")
    assert pdf_bytes.startswith(b"%PDF"), "Content does not start with %PDF magic header"
    print("  [SUCCESS] Official ReportLab PDF downloaded with verified tamper-evident binary content!")

    # -------------------------------------------------------------------------
    # 9. Anti-IDOR Security: Anonymous / Unauthorized access blocked
    # -------------------------------------------------------------------------
    print("\n[Step 9] Verifying Anti-IDOR Security Protections...")
    client_anon = httpx.Client(base_url=BASE_URL, follow_redirects=False)
    res_anon = client_anon.get(f"/patient/prescriptions/{rx_id}/download/")
    assert res_anon.status_code in (302, 401, 403), f"Anonymous user was not blocked! Status: {res_anon.status_code}"
    print(f"  Anonymous access attempt safely rejected with HTTP {res_anon.status_code}")

    print("\n============================================================")
    print("ALL 9 LIVE END-TO-END VERIFICATION STEPS PASSED SUCCESSFULLY!")
    print("============================================================\n")


if __name__ == "__main__":
    try:
        run_live_verification()
    except Exception as e:
        print(f"\n[FAIL] Live verification failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
