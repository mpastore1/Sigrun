import os, tempfile
os.environ.setdefault("DATABASE_URL", "sqlite:///" + tempfile.mktemp(suffix=".db"))
os.environ["AI_PROVIDER"] = "none"

from fastapi.testclient import TestClient
from app.main import app  # noqa: F401
from tests.ops import ops_client


def test_paperwork_estate_accounts():
    with ops_client() as c:
        cid = c.post("/api/cases", json={"deceased_name": "Rose Tremblay", "organizer_name": "Sam Tremblay",
                                          "organizer_phone": "416-555-0100", "date_of_death": "2026-11-24"}).json()["id"]

        steps = c.get(f"/api/cases/{cid}/paperwork").json()
        assert [s["key"] for s in steps][:3] == ["register_death", "proof_of_death", "death_certificate"]
        assert all(s["status"] == "todo" for s in steps)
        assert c.patch(f"/api/cases/{cid}/paperwork/register_death", json={"status": "done"}).status_code == 200
        assert c.patch(f"/api/cases/{cid}/paperwork/nope", json={"status": "done"}).status_code == 404
        c.patch(f"/api/cases/{cid}/paperwork/register_death", json={"notes": "Highland FH handled it"})
        s0 = c.get(f"/api/cases/{cid}/paperwork").json()[0]
        assert s0["status"] == "done" and s0["notes"] == "Highland FH handled it"

        # lawyer email works with no estate info, then with some
        e0 = c.post(f"/api/cases/{cid}/estate/lawyer-email").json()
        assert "Rose Tremblay" in e0["body"] and e0["to"] is None
        assert "November 24, 2026" in e0["body"]
        c.put(f"/api/cases/{cid}/estate", json={"has_will": "yes", "will_location": "Safe at home",
              "executor_name": "Anne Tremblay", "owned_home": "yes", "lawyer_name": "Ms. Patel",
              "lawyer_email": "patel@example.com", "questions": "Do we need probate?"})
        e1 = c.post(f"/api/cases/{cid}/estate/lawyer-email").json()
        assert e1["to"] == "patel@example.com" and "Dear Ms. Patel" in e1["body"]
        assert "Anne Tremblay" in e1["body"] and "probate" in e1["body"] and "Not sure" not in e1["body"]

        # accounts
        fb = c.post(f"/api/cases/{cid}/accounts", json={"platform": "facebook"})
        assert fb.status_code == 201 and fb.json()["name"] == "Facebook"
        assert c.post(f"/api/cases/{cid}/accounts", json={"platform": "facebook"}).status_code == 409
        assert c.post(f"/api/cases/{cid}/accounts", json={"platform": "myspace"}).status_code == 404
        assert c.post(f"/api/cases/{cid}/accounts", json={"name": "  "}).status_code == 422
        nf = c.post(f"/api/cases/{cid}/accounts", json={"name": "Netflix"}).json()
        c.patch(f"/api/accounts/{fb.json()['id']}", json={"action": "memorialize", "status": "done"})
        c.delete(f"/api/accounts/{nf['id']}")
        accts = c.get(f"/api/cases/{cid}/accounts").json()
        assert len(accts) == 1 and accts[0]["action"] == "memorialize"

        summ = c.get(f"/api/cases/{cid}/summary").json()
        assert summ["paperwork_done"] == 1 and summ["paperwork_total"] == 5
        assert summ["accounts"] == {"total": 1, "done": 1}

        plats = c.get("/api/catalog/platforms").json()
        assert all(p["links"][0]["url"].startswith("https://") for p in plats)
        assert len(c.get("/api/catalog/tips").json()["good_practice"]) >= 3
