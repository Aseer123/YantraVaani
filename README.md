# YantraVaani: Build with Google Gemini 2026 (Challenge 1, Team UniSolve)

YantraVaani is a hands-free voice copilot for Indian plant-floor maintenance technicians. A technician speaks
Hinglish or Tenglish; the agent finds the answer across SOPs, past tickets, advisories, shift logs and live ERP stock,
cites its sources, reads a work order back, and only after a spoken "yes" creates the work order and reserves the part.
Spoken field fixes become supervisor-gated knowledge drafts and next-shift handover cards.

This archive holds the hackathon submission material **and** a working prototype.

## Contents

```
BuildWithGemini2026/                    (unzip here; this README is at this level)
  README.md
  BuildWithGemini2026/
    Plan/                               portal answers, 12-slide deck copy, visuals, submission checklist
    Resources/                          official template, problem statements, UniSolve submission PDF
    StudyObservations/                  research notes, blueprint, diagram generator (generate_diagrams.py)
    prototype/                          the working voice agent (everything below applies to this folder)
      server.py  live.py  client.py     FastAPI gateway to the Gemini Live API
      tools.py  retrieval.py            the four agent tools, hybrid search with role-based access control
      store.py  seed.py                 SQLite plant database, seed data, append-only audit log
      telemetry.py  summary.py          latency metrics written to metrics.jsonl and summarised
      index.html  static/               browser UI (vanilla JS modules, vendored RNNoise WASM)
      test_*.py  test_telemetry.mjs     automated tests
      Dockerfile  .dockerignore         container image for Cloud Run
      prompt.md                         the implementation spec the prototype follows
      .env.example                      copy to .env and add your key
```

Not shipped, because they are recreated on the new machine: `.venv/`, `__pycache__/`, `plant.db` (rebuilt and
re-seeded on first start) and `metrics.jsonl` (written during your own trials). **`.env` is deliberately not
included: it holds an API key. Never share or commit it.**

## Prerequisites

| Tool | Needed for | Notes |
|---|---|---|
| Python 3.11 or newer | everything | built and tested on 3.12 |
| Google Chrome | the UI | microphone access needs `http://localhost` or HTTPS |
| A Gemini API key | live voice | free key at https://aistudio.google.com/apikey |
| Node.js 18 or newer | optional | only for `node test_telemetry.mjs` |
| Docker | optional | container run and Cloud Run builds |
| Google Cloud SDK (`gcloud`) | optional | Cloud Run and Vertex AI |

Use headphones during voice tests, or the agent hears itself and interrupts itself.

## 1. Set up the virtual environment

Run these from the unzipped top folder.

**Windows (PowerShell)**
```powershell
cd BuildWithGemini2026\prototype
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```
If you want to activate it (`.\.venv\Scripts\Activate.ps1`) and PowerShell blocks scripts, run
`Set-ExecutionPolicy -Scope Process Bypass` first. Activation is optional: calling `.\.venv\Scripts\python`
directly always works.

**macOS / Linux**
```bash
cd BuildWithGemini2026/prototype
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

The dependencies are `fastapi`, `uvicorn[standard]` and `google-genai`. Everything else is the standard library.

## 2. Add your API key

```powershell
Copy-Item .env.example .env        # macOS/Linux: cp .env.example .env
```
Open `.env` and set `GEMINI_API_KEY=your-key` on one line: no quotes, no spaces around `=`.

## 3. Run locally

```powershell
.\.venv\Scripts\python -m uvicorn server:app --port 8000 --env-file .env
```
macOS/Linux: `.venv/bin/python -m uvicorn server:app --port 8000 --env-file .env`

Open http://localhost:8000, click **Start talking** and allow the microphone. Run the command from the
`prototype` folder, because `--env-file .env` is resolved relative to where you run it.

### Corporate proxy or "CERTIFICATE_VERIFY_FAILED"

A proxy that re-signs HTTPS makes Python reject Google's certificate. For local development the prototype
**skips certificate verification by default** (`DEV_INSECURE_SSL=1`) and prints a warning at startup. If you are
not behind such a proxy, turn it off: add `DEV_INSECURE_SSL=0` to `.env`. For a safe fix behind a proxy, also set
`SSL_CERT_FILE` to your company's root CA `.pem` file (ask IT for it).

### What to try (the two-act demo)

1. Tick **Simulate factory noise** (and keep **RNNoise** on).
2. Say: "Hydraulic Press 4B pe ERR-402 aa raha hai aur pressure drop ho raha hai, kya check karoon?"
   The proof cards fill with SOP-M14, Ticket #418, Advisory-2026-09 and the Shift-A log, plus an `[ERP]` stock card.
3. Interrupt mid-answer: "Ruko, Bay A band hai, koi alternate seal hai kya?" The barge-in readout shows how long the
   agent took to stop.
4. The agent reads back "P1 work order for Press-4B, reserve 1 x SKU-209 from Bay C". The read-back gate card shows
   it waiting. Say "Haan, confirm karo". `WO-2026-109` appears and SKU-209 goes from 3 to 2.
5. Act 2: "Press 4B lo silicone grease apply chesthe pressure stabilize ayyindi, KB lo save cheyyi."
   A `KB-DRAFT-042` handover card appears as *Pending Supervisor Verification*.
6. Switch the **Role** to *Supervisor* (before clicking Start) to approve drafts. A technician gets a notice instead.
   Approved drafts become searchable.

Click **Reset demo data** to restore stock and clear work orders and drafts before the next run.

### UI options

| Control | Effect |
|---|---|
| Role | *Technician* cannot see supervisor-only documents (the Q3 cost report) and cannot approve drafts. Fixed for the session. |
| RNNoise | Neural noise suppression in the browser (WASM). Off falls back to the browser's built-in suppression. |
| Push-to-talk | Disables automatic voice detection. Hold the button or the Space bar to speak. For very loud areas. |
| Simulate factory noise | Plays brown noise through the speakers. A rough stand-in for machinery, not a real 85 dB test. |

### Measuring latency

The page shows response latency (end of your speech to first agent audio), barge-in halt time, retrieval time,
ambient level, SNR and an estimated session cost. Every measurement is appended to `metrics.jsonl`. Summarise it:
```powershell
.\.venv\Scripts\python summary.py
```
Latency is measured in the browser and includes the network. The cost ticker is an estimate at the spec's
₹5 per 2.5 minutes target, not a measurement. The ambient level is in dBFS after the browser's own processing,
not decibels of sound: measure real plant noise with a sound meter and note it beside each run.

## 4. Run the tests

```powershell
.\.venv\Scripts\python test_store.py
.\.venv\Scripts\python test_tools.py
.\.venv\Scripts\python test_gateway.py
node test_telemetry.mjs
```
Each prints an `... OK` line on success. They need no API key: the gateway tests use a fake Gemini session.

## 5. Run in a container (local Docker)

```bash
docker build -t yantravaani prototype
docker run --rm -p 8080:8080 -e GEMINI_API_KEY=your-key yantravaani
```
Open http://localhost:8080. The image sets `DEV_INSECURE_SSL=0`, so certificates are verified. Behind a re-signing
proxy, add `-e DEV_INSECURE_SSL=1` for development. The database lives inside the container and resets when it stops.

## 6. Deploy to Google Cloud Run (asia-south1, Mumbai)

The spec calls for Mumbai residency, WebSockets and a warm instance. These steps are written from the spec and
the Cloud Run documentation; **they have not been run**, so expect to adjust them. Replace `YOUR_PROJECT`.

```bash
gcloud auth login
gcloud config set project YOUR_PROJECT
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
```

**Option A: Gemini API key (Secret Manager).** Put the key in a file with no trailing newline
(PowerShell: `[IO.File]::WriteAllText("key.txt", "your-key")`), then:
```bash
gcloud services enable secretmanager.googleapis.com
gcloud secrets create gemini-api-key --data-file=key.txt
gcloud secrets add-iam-policy-binding gemini-api-key \
  --member="serviceAccount:$(gcloud projects describe YOUR_PROJECT --format='value(projectNumber)')-compute@developer.gserviceaccount.com" \
  --role=roles/secretmanager.secretAccessor
gcloud run deploy yantravaani --source prototype --region asia-south1 \
  --timeout 3600 --min-instances 1 --max-instances 1 --session-affinity \
  --set-secrets GEMINI_API_KEY=gemini-api-key:latest
```
Delete `key.txt` afterwards.

**Option B: Vertex AI in Mumbai (no API key).** Setting `GOOGLE_CLOUD_PROJECT` switches the prototype to
Vertex AI and takes priority over any API key.
```bash
gcloud services enable aiplatform.googleapis.com
gcloud run deploy yantravaani --source prototype --region asia-south1 \
  --timeout 3600 --min-instances 1 --max-instances 1 --session-affinity \
  --set-env-vars GOOGLE_CLOUD_PROJECT=YOUR_PROJECT,GOOGLE_CLOUD_LOCATION=asia-south1,GEMINI_LIVE_MODEL=<a Vertex Live model id>
gcloud projects add-iam-policy-binding YOUR_PROJECT \
  --member="serviceAccount:<the service's runtime service account>" --role=roles/aiplatform.user
```
Model ids on Vertex differ from the Gemini API ones, so set `GEMINI_LIVE_MODEL` to a Live model that your project
can use in `asia-south1`. To try Vertex locally instead, run `gcloud auth application-default login`, set
`GOOGLE_CLOUD_PROJECT` and `GOOGLE_CLOUD_LOCATION`, and start uvicorn as in section 3.

Notes for either option:
- `--timeout 3600` allows long WebSocket sessions. `--max-instances 1` and `--session-affinity` matter because the
  plant database is a local file: with several instances, each would show different stock.
- The database is lost whenever the instance restarts. Use **Reset demo data** to start clean.
- New services require authentication by default. For a short demo you can add `--allow-unauthenticated`, but then
  anyone with the URL can use your Gemini quota. Otherwise open it with
  `gcloud run services proxy yantravaani --region asia-south1 --port 8080` (not tested with WebSockets).
- The microphone works only on HTTPS or `localhost`. Cloud Run URLs are HTTPS.

## 7. Configuration reference

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) | none | Gemini Developer API key |
| `GEMINI_LIVE_MODEL` | `gemini-2.5-flash-native-audio-preview-12-2025` | Live model id |
| `NON_BLOCKING_TOOLS` | `0` | `1` makes the two read tools non-blocking (spec feature, not yet checked against the live API) |
| `DEV_INSECURE_SSL` | `1` locally, `0` in the Docker image | `0` turns certificate checking on |
| `SSL_CERT_FILE` | none | Path to a CA bundle, for proxies that re-sign HTTPS |
| `GOOGLE_CLOUD_PROJECT` | none | Setting it switches to Vertex AI |
| `GOOGLE_CLOUD_LOCATION` | `asia-south1` | Vertex AI region |
| `PORT` | `8080` in Docker | Port the container listens on |

## 8. What the spec asked for and what exists

`prototype/prompt.md` is the spec. Status as of this archive:

| Spec item | Status |
|---|---|
| Seed data for the 5 sources, persistent store, append-only audit log | Done (SQLite; tested) |
| Cross-language hybrid retrieval with role-based filtering before ranking | Done (tested with a fake embedder; the semantic threshold `SEMANTIC_MIN` in `retrieval.py` is untuned) |
| Four governed tools, two-step spoken-confirmation gate, supervisor-gated drafts | Done (tested) |
| Live gateway: sliding-window compression, `goAway` resumption, tool-call cancellation, push-to-talk, tuned voice detection | Done (tested against a fake session; not yet against the live API) |
| Non-blocking read tools | Built, off by default; needs a live check |
| UI: noise suppression, push-to-talk, noise simulator, proof cards, read-back card, handover cards, latency/SNR/cost readouts | Done (tested in headless Chrome with a fake microphone; audio quality not judged) |
| Two-act demo rehearsal | Needs a live key and a person |
| `gemini-3.8-live` model | Not verified to exist; use `GEMINI_LIVE_MODEL` |
| Google ADK (`Runner.run_live`) | Not used; the gateway calls the Gemini SDK directly |
| React PWA | Not built; the UI is plain JavaScript modules |
| BigQuery, Firestore, Cloud SQL, Cloud Tasks, Pub/Sub | Not built; SQLite stands in |
| Cloud Run / Vertex AI deployment | Files and steps written; never built or deployed |

## 9. Troubleshooting

| Symptom | Fix |
|---|---|
| `Set GEMINI_API_KEY and restart the server.` | `.env` missing or not loaded. Run from `prototype/` with `--env-file .env`. |
| `API key not valid` / `401 UNAUTHENTICATED` | The key is wrong or expired. Keys starting with `AQ.` may be short-lived. Create a new one in AI Studio. |
| `CERTIFICATE_VERIFY_FAILED` | See "Corporate proxy" in section 3. |
| `server rejected WebSocket connection: HTTP 404` | Already handled by forcing API version `v1beta`. If it returns, check the `google-genai` version. |
| `1008 ... is not found ... or is not supported for bidiGenerateContent` | The model id is wrong. Set `GEMINI_LIVE_MODEL`. |
| No microphone prompt | Use Chrome on `http://localhost` or HTTPS. |
| The agent interrupts itself | Use headphones. |
| `plant.db` looks wrong | Click **Reset demo data**, or delete `plant.db` while the server is stopped. |

## 10. Hackathon submission reminders

- The portal text answers (each at most 1,024 characters) are in `BuildWithGemini2026/Plan/01_PORTAL_SUBMISSION_ANSWERS.md`.
- The deck PDF must be 5 MB or less. `Resources/BuildWithGemini2026-Team-Unisolve.pdf` is about 1.5 MB.
- Do not edit the original template in `Resources/`. Work on a copy.
- Some deck claims, such as `<750 ms` response time, are targets. The prototype measured 2.7 to 6 seconds on typed
  input. Quote your own measurements from `metrics.jsonl`.
