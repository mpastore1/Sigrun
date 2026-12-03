# Sigrun

Helps a family spread the word after a death and invite people to the visitation, with every message reviewed before it goes out.

- **frontend/**: React + TypeScript (Vite)
- **backend/**: Python (FastAPI + SQLite), drafts messages with Claude and sends texts with Twilio

## Run it locally

You need Python 3.9 or newer (3.12 recommended) and Node 20+.

**1. Backend** (terminal 1)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # optional: add ANTHROPIC_API_KEY
uvicorn app.main:app --reload --port 8000
```

**2. Frontend** (terminal 2)

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173**.

## Settings (`backend/.env`)

| Setting | What it does |
|---|---|
| `ANTHROPIC_API_KEY` | Claude writes the drafts. Without it, built-in templates are used. |
| `SMS_MODE` | `dry_run` (default): nothing is actually texted, messages are only marked as sent. `twilio`: real texts. |
| `TWILIO_*` | Your Twilio credentials and sending number, needed only for `twilio` mode. |
| `PUBLIC_BASE_URL` | Used to build RSVP links in texts. Change it to your domain later. |

Leave it in `dry_run` until you've tested the whole flow and registered a sending number with Twilio.

## How it works

1. **Start**: who died, and who's organizing.
2. **People**: add contacts one at a time or paste a list, grouped as immediate family, close, or wider circle.
3. **Overview**: a call list for immediate family. They should hear by phone, not text.
4. **Messages → Letting people know**: Sigrun drafts one message per group, personalized with each person's name. You approve, edit, or skip each one, then send.
5. **Visitation**: time, place, and details. This creates a public page.
6. **Messages → Invitations**: each person gets their own RSVP link.
7. **Responses**: headcount, plus the messages people left for the family.

## Tests

```bash
cd backend && pytest
```

## Not built yet

- **Logins**: anyone who can reach the app can see every case. Add accounts before putting it online.
- **Twilio replies**: replies to the texts don't come back into the app yet.
- **Email**: messages go by text only.
