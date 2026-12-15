---
title: Sigrun
emoji: 🪽
colorFrom: blue
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
---

A concierge-assisted service for families after a death. The family tells Sigrun what they need (on the web or by text); Sigrun drafts the work; you, the operator, review it, get the family's OK, carry it out and log it to their timeline.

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
| `AI_PROVIDER` | `ollama` (a model on your computer), `hf` (Hugging Face) or `openai` (any OpenAI-compatible server). Required for the chat. |
| `AI_EMBED_MODEL` | Optional, Ollama only: an embedding model (e.g. `nomic-embed-text`) for smarter knowledge-base search. |
| `AI_MODEL` | Optional. Defaults: `qwen2.5:7b-instruct` for Ollama, `openai/gpt-oss-20b` for Hugging Face. |
| `HF_TOKEN` | Your Hugging Face token, for `hf`. |
| `AI_BASE_URL` | Optional: any other OpenAI-compatible server, e.g. LM Studio at `http://localhost:1234/v1`. |
| `SMS_MODE` | `dry_run` (default): nothing is actually texted, messages are only marked as sent. `twilio`: real texts. |
| `TWILIO_*` | Your Twilio credentials and sending number, needed only for `twilio` mode. |
| `PUBLIC_BASE_URL` | Used to build family and RSVP links in texts. Change it to your domain later. |
| `OPERATOR_PASSWORD` | Password for the `/ops` dashboard. Defaults to `changeme`: change it. |
| `SECRET_KEY` | Signs operator sessions. Set any long random string. |
| `SMS_WEBHOOK_URL` | Exact public URL of `/api/sms/inbound`, used to verify Twilio's signature. |

Leave it in `dry_run` until you've tested the whole flow and registered a sending number with Twilio.

## AI (local or Hugging Face)

**Local with Ollama** (nothing leaves your computer):

```bash
brew install ollama          # or download from ollama.com
ollama serve                 # leave running (the Mac app does this for you)
ollama pull qwen2.5:7b-instruct
```

Then in `backend/.env` set `AI_PROVIDER=ollama` and restart the backend. A 7–8B model needs about 8 GB of free memory; the first reply is slow while the model loads.

**Hugging Face**: create a token at huggingface.co/settings/tokens (with "Make calls to Inference Providers"), then set `AI_PROVIDER=hf` and `HF_TOKEN=...`. Pick any chat model listed under Inference Providers with `AI_MODEL`. Note that this sends family messages to Hugging Face and whichever provider serves the model.

Every chat reply is written by the model. If the model can't be reached, Sigrun doesn't send canned text: the family sees "Sigrun couldn't reply just now" with a **Try again** button, and the message is flagged in your queue. Use **Test AI** on `/ops` to see why. Replies that claim something was sent or booked are rejected and the model is asked again.

### Knowledge base (RAG)

`backend/knowledge/*.md` holds checked facts: first days in Ontario, death certificates, wills and probate (Estate Administration Tax), CPP and other benefits, the final tax return, obituaries, telling people, and how Sigrun works. For every message, the most relevant sections are found and given to the model, so factual answers come from these files rather than the model's memory.

- Edit or add `.md` files any time (one topic per `## ` heading); they're picked up automatically. Keep facts sourced and dated.
- Search works out of the box (keyword ranking). For better matching, pull an embedding model and set it: `ollama pull nomic-embed-text`, then `AI_EMBED_MODEL=nomic-embed-text` in `.env`.

## How it works

**Three addresses**

| Who | Where | What |
|---|---|---|
| Family | `/` then their private link `/f/<token>` | Chat with Sigrun, answer "Needs your OK" cards, see what's being done and the timeline |
| You (operator) | `/ops` (password: `OPERATOR_PASSWORD`, default `changeme`) | Queue across all families; per-family workspace |
| Guests | `/e/<slug>` | Visitation page with RSVP |

**The loop**

1. The family says what they need ("we need an estate lawyer", "help with the obituary"). Sigrun opens a task and tells them it's started. Anything sensitive (money, legal questions, distress) is passed straight to you.
2. Your queue shows it under **Your turn**. Open it and use the tools for that kind of task:
   - **Find a service**: *Draft a search plan* gives criteria, questions to ask, search links and an outreach email. Research, build a shortlist, *Send options to family*.
   - **Obituary**: the family answers six questions; *Draft the obituary*; edit; *Send to family for approval*.
   - **Paperwork**: *Start paperwork plan* adds 10 dated Ontario/federal tasks (death certificate, CPP, CRA, banks, insurers, tax return…). Bank/insurer/employer tasks draft a notification letter.
   - **Telling people / Visitation**: import the family's list into People, then use the Messages and Visitation tabs.
   - Any task: *Ask the family something* (yes/no, questions, a choice, or text to approve).
3. The family's answer comes back to your queue. Do the work (call, email, book), write **What happened**, and mark it **Done**. They see the result and the timeline entry.

Nothing is sent, booked or paid for by the software itself: you do it after the family approves.

**Texting (both directions)**

With `SMS_MODE=twilio`, families who chose texting get your replies and "needs your OK" alerts by SMS. Point your Twilio number's *A message comes in* webhook to `https://<your-public-backend>/api/sms/inbound` (for local testing use a tunnel such as ngrok and set `SMS_WEBHOOK_URL` to that exact URL). Texts are matched to the family by phone number and land in the same conversation.

## Tests

```bash
cd backend && pytest
```

## Not built yet

- **One operator**: a single shared password. Add per-person accounts before a team uses it.
- **Family links are the key**: anyone with a family's link can see their page. Fine for a pilot; add phone verification later.
- **Email sending**: outreach emails open in your own mail app.
- **Deploying**: runs on your machine for now; SQLite file in `backend/`.
