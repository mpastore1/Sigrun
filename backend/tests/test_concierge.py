import os, tempfile
os.environ.setdefault("DATABASE_URL", "sqlite:///" + tempfile.mktemp(suffix=".db"))
os.environ["AI_PROVIDER"] = "none"
os.environ["SMS_MODE"] = "dry_run"

from fastapi.testclient import TestClient

from app.main import app
from tests.fake_ai import FakeOllama
from tests.ops import ops_client


def test_operator_routes_need_sign_in():
    with TestClient(app) as c:
        assert c.get("/api/cases").status_code == 401
        assert c.get("/api/ops/queue").status_code == 401
        assert c.post("/api/auth/login", json={"password": "nope"}).status_code == 401
        assert c.get("/api/ops/queue", headers={"X-Operator-Token": "1.bad"}).status_code == 401
        assert c.get("/api/family/not-a-token").status_code == 404


def test_family_and_concierge_flow(monkeypatch):
    FakeOllama().install(monkeypatch)
    with TestClient(app) as fam, ops_client() as ops:
        tok = fam.post("/api/family/start", json={"deceased_name": "Rose Tremblay", "preferred_name": "Grandma Rose",
                       "organizer_name": "Sam Tremblay", "organizer_phone": "416-555-0100", "date_of_death": "2026-11-24",
                       "channel": "both"}).json()["token"]
        page = fam.post(f"/api/family/{tok}/greet").json()
        assert page["chat"][0]["role"] == "sigrun"
        assert len(fam.post(f"/api/family/{tok}/greet").json()["chat"]) == 1  # only greets once

        # family asks for a lawyer -> a find_service task is opened and the team is alerted
        page = fam.post(f"/api/family/{tok}/chat", json={"body": "We need an estate lawyer near Etobicoke for the will"}).json()
        assert page["chat"][-1]["role"] == "sigrun"
        svc = [t for t in page["tasks"] if t["kind"] == "find_service"]
        assert len(svc) == 1
        q = ops.get("/api/ops/queue").json()
        assert any(x["id"] == svc[0]["id"] for x in q["to_do"])  # Sigrun handled the message; the task waits for the team
        cid = q["cases"][0]["id"]

        # team drafts the search plan, then offers the family options
        t = ops.post(f"/api/ops/tasks/{svc[0]['id']}/draft").json()
        assert t["data"]["plan"]["service_type"] == "lawyer"
        assert "Sigrun, on behalf of" in t["data"]["plan"]["outreach"]["body"]
        ops.post(f"/api/ops/tasks/{t['id']}/ask", json={"type": "choose_option", "prompt": "Which lawyer should I book?",
                 "options": [{"label": "Patel Law", "detail": "Free 30-min consult Thu"}, {"label": "Lee & Co", "detail": "$250 flat"}]})
        page = fam.get(f"/api/family/{tok}").json()
        first = page["tasks"][0]
        assert first["status"] == "awaiting_family" and first["status_label"] == "Needs your OK"
        assert fam.post(f"/api/family/{tok}/tasks/{first['id']}/respond", json={"choice": 5}).status_code == 422
        page = fam.post(f"/api/family/{tok}/tasks/{first['id']}/respond", json={"choice": 0, "comment": "Morning if possible"}).json()
        assert any("You chose Patel Law" in e["text"] for e in page["timeline"])
        assert fam.post(f"/api/family/{tok}/tasks/{first['id']}/respond", json={"choice": 0}).status_code == 409

        # team books it and closes the task; the family sees the result
        ops.patch(f"/api/ops/tasks/{t['id']}", json={"status": "done", "result": "Booked Thursday 10 am with Ms. Patel",
                  "tell_family": "You're booked with Ms. Patel on Thursday at 10 am."})
        page = fam.get(f"/api/family/{tok}").json()
        done = [x for x in page["tasks"] if x["id"] == t["id"]][0]
        assert done["status"] == "done" and "Ms. Patel" in done["result"]
        assert page["chat"][-1]["from_team"] is True

        # obituary: questions -> answers -> draft -> approval
        page = fam.post(f"/api/family/{tok}/chat", json={"body": "Can you help write her obituary?"}).json()
        ob = [x for x in page["tasks"] if x["kind"] == "obituary"][0]
        assert ob["status"] == "awaiting_family" and ob["request"]["type"] == "provide_info"
        n = len(ob["request"]["questions"])
        fam.post(f"/api/family/{tok}/tasks/{ob['id']}/respond", json={"answers": ["Born in Montreal, 1938", "Nurse for 40 years"] + [""] * (n - 2)})
        d = ops.post(f"/api/ops/tasks/{ob['id']}/draft").json()
        assert "Rose" in d["data"]["draft"]["text"] and "Montreal" in d["data"]["draft"]["text"]

        # paperwork plan creates dated notification tasks once
        assert ops.post(f"/api/ops/cases/{cid}/paperwork-plan").json()["created"] == 10
        assert ops.post(f"/api/ops/cases/{cid}/paperwork-plan").json()["created"] == 0
        detail = ops.get(f"/api/ops/cases/{cid}/concierge").json()
        cpp = [x for x in detail["tasks"] if "CPP" in x["title"]][0]
        assert cpp["due_date"] == "2027-01-23"
        assert detail["access"]["link"].endswith(f"/f/{tok}")
        assert detail["case"]["organizer_name"] == "Sam Tremblay"
        assert svc[0]["title"] == "Find an estate lawyer"

        # SMS in from the family's phone lands in the same conversation
        r = fam.post("/api/sms/inbound", content="From=%2B14165550100&Body=Any+update%3F",
                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        assert r.status_code == 200 and "<Message>" in r.text
        chat = fam.get(f"/api/family/{tok}").json()["chat"]
        assert chat[-2]["body"] == "Any update?" and chat[-1]["role"] == "sigrun"
        r = fam.post("/api/sms/inbound", content="From=%2B14165559999&Body=hi",
                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        assert "don't recognise" in r.text
