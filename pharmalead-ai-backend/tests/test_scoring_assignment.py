from app.models.sales_rep import RepresentativeExpertise, SalesRepresentative
from app.models.user import User, UserRole
from app.security.password import hash_password


def test_bengaluru_oncology_scoring_and_assignment_workflow(client, db_session, seeded_users_and_territories):
    blr = seeded_users_and_territories["blr"]
    bom = seeded_users_and_territories["bom"]
    rep_blr_user = seeded_users_and_territories["rep_user"]

    rep_bom_user = User(
        email="rep.bom@pharmalead.test",
        full_name="Rohan Kulkarni",
        hashed_password=hash_password("Pass1234!"),
        role=UserRole.SALES_REP,
    )
    db_session.add(rep_bom_user)
    db_session.flush()

    rep_blr = SalesRepresentative(
        user_id=rep_blr_user.id,
        territory_id=blr.id,
        employee_code="REP-BLR-01",
        is_available=True,
        max_active_leads=15,
        current_active_leads=3,
        historical_conversion_rate=0.42,
    )
    rep_bom = SalesRepresentative(
        user_id=rep_bom_user.id,
        territory_id=bom.id,
        employee_code="REP-MUM-02",
        is_available=True,
        max_active_leads=15,
        current_active_leads=2,
        historical_conversion_rate=0.35,
    )
    db_session.add_all([rep_blr, rep_bom])
    db_session.flush()

    db_session.add(
        RepresentativeExpertise(
            representative_id=rep_blr.id,
            therapeutic_area="Oncology",
            product_line="Immuno-Onco mAb 400mg",
            customer_segment="oncology_center",
            proficiency_score=0.95,
            years_experience=6,
        )
    )
    db_session.add(
        RepresentativeExpertise(
            representative_id=rep_bom.id,
            therapeutic_area="Cardiology",
            product_line="PCSK9 Lipid Biologic",
            customer_segment="hospital",
            proficiency_score=0.88,
            years_experience=4,
        )
    )
    db_session.commit()

    mgr_token = client.post(
        "/api/v1/auth/login",
        json={"email": "manager@pharmalead.test", "password": "Pass1234!"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {mgr_token}"}

    # Create Bengaluru Oncology hospital lead
    lead_res = client.post(
        "/api/v1/leads",
        headers=headers,
        json={
            "contact_name": "Dr. Meera Krishnan",
            "contact_email": "meera@manipal-onco.in",
            "organization_name": "Manipal Comprehensive Cancer Care",
            "organization_type": "oncology_center",
            "city": "Bengaluru",
            "state": "Karnataka",
            "therapeutic_area": "Oncology",
            "product_interest": "Immuno-Onco mAb 400mg",
            "purchase_intent": "high",
            "estimated_annual_value": 3200000,
            "engagement_count": 4,
            "promotional_consent": True,
        },
    )
    lead_id = lead_res.json()["lead"]["id"]

    # Score lead -> transparent rule-based + explainable factors
    score_res = client.post(f"/api/v1/ai/score/{lead_id}", headers=headers)
    assert score_res.status_code == 200
    score_data = score_res.json()
    assert score_data["final_score"] >= 75.0
    assert score_data["priority_category"] == "high"
    assert score_data["scoring_method"] == "rule_based_only"
    assert len(score_data["factors"]) >= 7

    # Recommend assignment -> Bengaluru Oncology specialist ranked #1
    rec_res = client.post(f"/api/v1/assignments/recommend/{lead_id}", headers=headers)
    assert rec_res.status_code == 200
    top = rec_res.json()["recommended_candidate"]
    assert top["employee_code"] == "REP-BLR-01"

    # Manager approves assignment
    assign_res = client.post(
        f"/api/v1/assignments/assign/{lead_id}",
        headers=headers,
        json={"representative_id": top["representative_id"], "manager_approved": True},
    )
    assert assign_res.status_code == 200
    assert assign_res.json()["status"] == "active"

    # Prevent accidental duplicate active assignment
    dup_assign = client.post(
        f"/api/v1/assignments/assign/{lead_id}",
        headers=headers,
        json={"representative_id": rep_bom.id, "manager_approved": True},
    )
    assert dup_assign.status_code == 409
