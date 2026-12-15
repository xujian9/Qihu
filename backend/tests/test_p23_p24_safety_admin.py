"""P2-3 & P2-4 verification: multimodal safety escalation to family alerts + real admin user management."""

from io import BytesIO

from PIL import Image
from test_p1 import request
from test_p31_memory import world  # noqa: F401 - pytest fixture

from app.dependencies.security import password_hash
from app.models.entities import User


def make_jpeg() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (180, 140), (200, 60, 60)).save(buf, format="JPEG")
    return buf.getvalue()


def test_multimodal_safety_triage_creates_sanitized_family_alert_and_acknowledges(world):  # noqa: F811
    app, _, _, family_client, elder_client, path = world
    convo = request(elder_client, "POST", path + "/conversations", 201, json={"title": "急症联动"}).json()

    # 1. Elder text urgent symptom triggers needs_clinician AND creates a sanitized pending Alert for family
    secret_phrase = "胸痛呼吸困难且私有标记XYZ99"
    turn = request(
        elder_client, "POST", f"{path}/conversations/{convo['id']}/turns", 200,
        json={"text": f"我突然{secret_phrase}"},
    ).json()
    assert turn["status"] == "needs_clinician"

    alerts_page = request(family_client, "GET", path + "/alerts?status=pending").json()
    assert len(alerts_page["items"]) == 1
    alert = alerts_page["items"][0]
    assert alert["event"]["severity"] == "优先"
    assert alert["event"]["source"] == "multimodal_text"
    # Privacy check: raw conversation text must NEVER leak into CareEvent detail
    assert "XYZ99" not in alert["event"]["detail"]

    # 2. Family acknowledges alert with resolution
    acked = request(
        family_client, "POST", f"{path}/alerts/{alert['id']}/acknowledge", 200,
        json={"resolution": "已致电老人确认安全并联系附近家人"},
    ).json()
    assert acked["status"] == "acknowledged"
    assert "确认安全" in acked["resolution"]

    # 3. Elder image question with urgent symptom also creates multimodal_image alert
    img_turn = request(
        elder_client, "POST", path + "/companion-image/question", 200,
        data={"question": "我突然胸痛呼吸困难", "conversation_id": convo["id"]},
        files={"file": ("urgent.jpg", make_jpeg(), "image/jpeg")},
    ).json()
    assert img_turn["status"] == "needs_clinician"
    pending_after_img = request(family_client, "GET", path + "/alerts?status=pending").json()["items"]
    assert any(item["event"]["source"] == "multimodal_image" for item in pending_after_img)

    # 4. Family user asking an urgent question must NOT create a duplicate elder emergency alert
    before_count = len(request(family_client, "GET", path + "/alerts").json()["items"])
    fam_convo = request(family_client, "POST", path + "/conversations", 201, json={"title": "家属咨询"}).json()
    fam_turn = request(
        family_client, "POST", f"{path}/conversations/{fam_convo['id']}/turns", 200,
        json={"text": "我突然胸痛呼吸困难"},
    ).json()
    assert fam_turn["status"] == "needs_clinician"
    after_count = len(request(family_client, "GET", path + "/alerts").json()["items"])
    assert after_count == before_count


def test_admin_user_listing_and_toggle_closure(world):  # noqa: F811
    app, _, _, family_client, elder_client, _ = world
    # Non-admin gets 403
    request(family_client, "PATCH", "/admin/users/some-id", 403, json={"enabled": False})

    # Provision an admin user directly in DB and log in
    with app.state.sessions() as db:
        admin = User(username="admin-p24", password_hash=password_hash.hash("Admin-Pass-2026!"), role="admin", display_name="系统管理员")
        db.add(admin)
        db.commit()
        admin_id = admin.id

    from fastapi.testclient import TestClient

    admin_client = TestClient(app)
    try:
        request(admin_client, "POST", "/auth/login", 200, json={"username": "admin-p24", "password": "Admin-Pass-2026!"})
        ws = request(admin_client, "GET", "/workspace", 200).json()
        assert len(ws["users"]) >= 3

        # Admin cannot disable self
        request(admin_client, "PATCH", f"/admin/users/{admin_id}", 400, json={"enabled": False})

        # Admin disables and re-enables another account
        target = next(u for u in ws["users"] if u["id"] != admin_id)
        disabled = request(admin_client, "PATCH", f"/admin/users/{target['id']}", 200, json={"enabled": False}).json()
        assert disabled["enabled"] is False
        enabled = request(admin_client, "PATCH", f"/admin/users/{target['id']}", 200, json={"enabled": True}).json()
        assert enabled["enabled"] is True

        ws_after = request(admin_client, "GET", "/workspace", 200).json()
        assert any(log["action"] == "admin.user.disable" for log in ws_after["audit"])
    finally:
        admin_client.close()
