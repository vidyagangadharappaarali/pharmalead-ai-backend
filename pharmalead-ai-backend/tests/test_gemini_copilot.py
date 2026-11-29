from unittest.mock import patch


def test_gemini_copilot_controlled_tools_and_summary(client, seeded_users_and_territories):
    mgr_token = client.post(
        "/api/v1/auth/login",
        json={"email": "manager@pharmalead.test", "password": "Pass1234!"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {mgr_token}"}

    lead_id = client.post(
        "/api/v1/leads",
        headers=headers,
        json={
            "contact_name": "Dr. Priya Nair",
            "organization_name": "Apollo Specialty Hospital",
            "organization_type": "hospital",
            "city": "Bengaluru",
            "therapeutic_area": "Oncology",
            "purchase_intent": "high",
        },
    ).json()["lead"]["id"]

    mocked_copilot_payload = {
        "answer": "Apollo Specialty Hospital is an active Oncology inquiry in Bengaluru.",
        "verified_facts": ["Organization: Apollo Specialty Hospital", "City: Bengaluru"],
        "recommendations": ["Schedule oncology MSL meeting."],
        "missing_information": ["Product SKU volume"],
        "tools_invoked": ["get_authorized_lead_record"],
        "requires_human_approval": True,
        "token_usage": {"prompt_tokens": 120, "candidates_tokens": 60, "total_tokens": 180},
    }

    with patch("app.api.v1.ai.SalesCopilotService.chat", return_value=mocked_copilot_payload):
        res = client.post(
            "/api/v1/ai/copilot/chat",
            headers=headers,
            json={"lead_id": lead_id, "message": "Summarize this lead and next steps."},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["requires_human_approval"] is True
        assert "get_authorized_lead_record" in body["tools_invoked"]
