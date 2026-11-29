def _login(client, email: str, password: str = "Pass1234!") -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_register_login_and_rbac(client, seeded_users_and_territories):
    # First non-admin self registration works as sales_rep
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "newrep@pharmalead.test",
            "full_name": "New Rep",
            "password": "StrongPassword123",
            "role": "sales_rep",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "newrep@pharmalead.test"

    # Sales rep cannot view admin audit logs (RBAC 403)
    forbidden = client.get("/api/v1/admin/audit-logs", headers={"Authorization": f"Bearer {token}"})
    assert forbidden.status_code == 403

    # Admin can read audit logs
    admin_token = _login(client, "admin@pharmalead.test")
    ok = client.get("/api/v1/admin/audit-logs", headers={"Authorization": f"Bearer {admin_token}"})
    assert ok.status_code == 200
