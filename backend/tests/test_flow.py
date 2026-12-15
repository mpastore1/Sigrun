import os, tempfile
os.environ["DATABASE_URL"] = "sqlite:///" + tempfile.mktemp(suffix=".db")
os.environ["AI_PROVIDER"] = "none"
os.environ["SMS_MODE"] = "dry_run"

from fastapi.testclient import TestClient
from app.main import app  # noqa: F401
from tests.ops import ops_client


def test_full_flow():
    with ops_client() as c:
        case = c.post("/api/cases", json={"deceased_name": "Rose Marie Tremblay", "preferred_name": "Grandma Rose",
                                           "organizer_name": "Sam Tremblay"}).json()
        cid = case["id"]
        r = c.post(f"/api/cases/{cid}/contacts/import", json={"csv":
            "name,phone,relationship,tier\nAnne Tremblay,(416) 555-0101,daughter,1\nBob Lee,416-555-0102,friend,2\n"
            "Carla Diaz,+44 7700 900123,neighbour,wider\nNo Phone,,coworker,3\nBad Phone,123,friend,2\nBob Lee,4165550102,friend,2"}).json()
        assert r["added"] == 4 and len(r["skipped"]) == 2

        # invitations need an event
        assert c.post(f"/api/cases/{cid}/drafts", json={"kind": "invitation"}).status_code == 400

        d = c.post(f"/api/cases/{cid}/drafts", json={"kind": "death_notice", "tiers": [2, 3]}).json()
        assert d["created"] == 2  # Bob + Carla; No Phone skipped; Anne is tier 1
        msgs = c.get(f"/api/cases/{cid}/messages").json()
        assert all(m["body"].startswith(("Hi Bob", "Hi Carla")) for m in msgs)
        assert "{" not in "".join(m["body"] for m in msgs)

        # drafts are never sent
        assert c.post(f"/api/cases/{cid}/messages/send?kind=death_notice").json()["sent"] == 0
        c.patch(f"/api/messages/{msgs[0]['id']}", json={"status": "approved", "body": "Edited text"})
        s = c.post(f"/api/cases/{cid}/messages/send?kind=death_notice").json()
        assert s["sent"] == 1
        assert c.patch(f"/api/messages/{msgs[0]['id']}", json={"body": "x"}).status_code == 409

        # redraft keeps sent person out
        d2 = c.post(f"/api/cases/{cid}/drafts", json={"kind": "death_notice", "tiers": [2, 3]}).json()
        assert d2["created"] == 1 and any(x["reason"] == "already sent" for x in d2["skipped"])

        # skipped people stay skipped on redraft
        carla = [m for m in c.get(f"/api/cases/{cid}/messages").json() if m["status"] == "draft"][0]
        c.patch(f"/api/messages/{carla['id']}", json={"status": "skipped"})
        d2b = c.post(f"/api/cases/{cid}/drafts", json={"kind": "death_notice", "tiers": [2, 3]}).json()
        assert d2b["created"] == 0 and any(x["reason"] == "you skipped them" for x in d2b["skipped"])

        ev = c.put(f"/api/cases/{cid}/event", json={"title": "Visitation", "starts_at": "2026-12-04T14:00",
                                                     "venue_name": "Highland Funeral Home"}).json()
        d3 = c.post(f"/api/cases/{cid}/drafts", json={"kind": "invitation", "tiers": [1, 2, 3]}).json()
        assert d3["created"] == 3
        inv = [m for m in c.get(f"/api/cases/{cid}/messages").json() if m["kind"] == "invitation"]
        assert all(f"/e/{ev['slug']}?t=" in m["body"] for m in inv)
        assert c.post(f"/api/cases/{cid}/messages/approve-all?kind=invitation").json()["approved"] == 3
        assert c.post(f"/api/cases/{cid}/messages/send?kind=invitation").json()["sent"] == 3

        # public page + rsvp with token (dedupes)
        contacts = c.get(f"/api/cases/{cid}/contacts").json()
        tok = contacts[0]["invite_token"]
        pub = c.get(f"/api/public/events/{ev['slug']}?t={tok}").json()
        assert pub["guest"]["name"] == contacts[0]["name"] and pub["guest"]["responded"] is False
        for size in (2, 3):
            assert c.post(f"/api/public/events/{ev['slug']}/rsvp", json={"name": "Anne", "party_size": size, "token": tok, "note": "Love you all"}).status_code == 201
        c.post(f"/api/public/events/{ev['slug']}/rsvp", json={"name": "Walk-in", "attending": "no"})
        assert len(c.get(f"/api/cases/{cid}/rsvps").json()) == 2
        summ = c.get(f"/api/cases/{cid}/summary").json()
        assert summ["rsvp"]["attending_people"] == 3 and summ["inner_total"] == 1
        assert summ["messages"]["invitation"] == {"sent": 3}
