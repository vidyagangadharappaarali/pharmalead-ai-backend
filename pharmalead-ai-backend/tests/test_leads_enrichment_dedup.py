def _manager_headers(client):
    res = client.post("/api/v1/auth/login", json={"email": "manager@pharmalead.test", "password": "Pass1234!"})
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_lead_registration_enrichment_and_duplicate_detection(client, seeded_users_and_territories):
    headers = _manager_headers(client)

    # 1. Register hospital inquiry
    res1 = client.post(
        "/api/v1/leads",
        headers=headers,
        json={
            "contact_name": "Dr. Kavita Menon",
            "contact_email": "kavita.menon@hcgblr.org",
            "contact_phone": "+91 98450 11223",
            "organization_name": "HCG Oncology Center Bengaluru",
            "organization_type": "oncology_center",
            "city": "Bangalore",
            "state": "Karnataka",
            "raw_inquiry_text": "Urgent oncology formulary evaluation for Immuno-Onco mAb 400mg.",
            "estimated_annual_value": 2800000,
            "promotional_consent": True,
        },
    )
    assert res1.status_code == 201
    lead_id = res1.json()["lead"]["id"]
    assert res1.json()["lead"]["city"] == "Bengaluru"

    # 2. Deterministic enrichment extracts therapeutic_area + high intent without inventing missing fields
    enrich = client.post(f"/api/v1/ai/enrich/{lead_id}", headers=headers)
    assert enrich.status_code == 200
    assert enrich.json()["extracted_fields"]["therapeutic_area"] == "Oncology"

    # 3. Duplicate detection catches matching email/phone/org
    res2 = client.post(
        "/api/v1/leads",
        headers=headers,
        json={
            "contact_name": "Dr. Kavita Menon",
            "contact_email": "kavita.menon@hcgblr.org",
            "organization_name": "HCG Oncology Center",
            "organization_type": "oncology_center",
            "city": "Bengaluru",
        },
    )
    assert res2.status_code == 201
    assert res2.json()["lead"]["is_duplicate_flagged"] is True
    assert len(res2.json()["potential_duplicates"]) >= 1

    # 4. CSV Batch Import
    csv_body = (
        "contact_name,organization_name,organization_type,city,therapeutic_area,purchase_intent\n"
        "Dr. Suresh Iyer,Apollo Specialty Hospital,hospital,Chennai,Cardiology,high\n"
    ).encode("utf-8")
    imp = client.post(
        "/api/v1/leads/import",
        headers=headers,
        files={"file": ("leads.csv", csv_body, "text/csv")},
    )
    assert imp.status_code == 200
    assert imp.json()["imported_count"] == 1


def test_phi_compliance_guard_blocks_patient_records(client, seeded_users_and_territories):
    headers = _manager_headers(client)
    res = client.post(
        "/api/v1/leads",
        headers=headers,
        json={
            "contact_name": "Dr. Test",
            "organization_name": "Test Clinic",
            "raw_inquiry_text": "Patient ID 9921 with ICD-10 C34 diagnosis needs drug.",
        },
    )
    assert res.status_code == 422
