def test_opportunity_prediction_analytics_and_notifications(client, seeded_users_and_territories):
    mgr_token = client.post(
        "/api/v1/auth/login",
        json={"email": "manager@pharmalead.test", "password": "Pass1234!"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {mgr_token}"}

    lead_id = client.post(
        "/api/v1/leads",
        headers=headers,
        json={
            "contact_name": "Dr. Arvind Kulkarni",
            "organization_name": "Narayana Health City",
            "organization_type": "hospital",
            "city": "Bengaluru",
            "therapeutic_area": "Cardiology",
            "product_interest": "PCSK9 Lipid Biologic",
            "purchase_intent": "high",
            "estimated_annual_value": 1500000,
        },
    ).json()["lead"]["id"]

    client.post(f"/api/v1/ai/score/{lead_id}", headers=headers)

    opp_res = client.post(
        "/api/v1/opportunities",
        headers=headers,
        json={
            "lead_id": lead_id,
            "title": "Narayana Cardiology Annual Contract",
            "stage": "proposal",
            "estimated_value": 1500000,
        },
    )
    assert opp_res.status_code == 201
    opp_id = opp_res.json()["id"]

    pred_res = client.get(f"/api/v1/opportunities/{opp_id}/prediction", headers=headers)
    assert pred_res.status_code == 200
    assert pred_res.json()["prediction_method"] == "heuristic_estimate"
    assert 0.0 < pred_res.json()["conversion_probability"] <= 1.0

    overview = client.get("/api/v1/analytics/overview", headers=headers)
    assert overview.status_code == 200
    assert overview.json()["total_leads"] == 1
    assert overview.json()["opportunities_created"] == 1

    notes = client.get("/api/v1/notifications", headers=headers)
    assert notes.status_code == 200
    assert len(notes.json()) >= 1
    note_id = notes.json()[0]["id"]
    mark_read = client.put(f"/api/v1/notifications/{note_id}/read", headers=headers)
    assert mark_read.status_code == 200
    assert mark_read.json()["is_read"] is True
