# EHR-AI: Clinical EHR and AI Triage

[![Tests](https://github.com/chirtai/ehr-ai/actions/workflows/test.yml/badge.svg)](https://github.com/chirtai/ehr-ai/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A demo electronic health record (EHR) system with an AI intake assistant that runs on a local LLM.

> **This is not a medical device.** It has not been clinically validated and must not be used with
> real patients. All example data is synthetic.

## 1. Project overview

A patient describes their problem in a chat. The system checks every message for signs of an
emergency, collects structured facts, scores the urgency and drafts a SOAP note. A doctor then
reviews the queue, edits the note, records diagnoses, orders and prescriptions, and signs the record.

The LLM and the embedding model run locally, so patient text is not sent to a cloud service.

| Patient chat | Chat locked after an emergency message |
|---|---|
| ![Patient chat](docs/images/chat.png) | ![Locked chat](docs/images/chat-locked.png) |

| Doctor queue | One case with the AI draft |
|---|---|
| ![Doctor queue](docs/images/queue.png) | ![Case page](docs/images/case.png) |

The screenshots come from a real local run on 2026-12-23 with the seeded demo patient. They also show
known weaknesses: the sore throat raised a false soft warning for anaphylaxis, and the LLM recorded
"mild fever" as severity 2/10, a number the patient never gave (see section 9).

## 2. Problem statement

Before a consultation, the clinic needs to know why the patient came, how urgent it is, and what is
already known about them. Collecting this by hand takes clinician time, and an emergency can be
missed while the patient waits. The system aims to:

- detect possible emergencies during intake and tell the patient to seek help immediately;
- collect the history in a structured form before the doctor sees the patient;
- order the queue by urgency, without replacing the doctor's judgement.

Target users: patients (intake chat) and doctors (portal).

## 3. Main features

- Login with role-based access control, login rate limiting and an audit log.
- Safety screening questions, then a chat intake with per-user rate limiting and per-encounter locking.
- Layered emergency detection with two levels: **hard** (the chat is locked) and **soft** (a warning).
- Rule-based triage score, specialty suggestion and a doctor queue. An intake with a warning appears in
  the queue while the patient is still answering, and is never closed as abandoned.
- SOAP draft built from a template, with an optional LLM rewrite of section S that is validated
  against the source facts.
- Doctor portal: claim an encounter, edit the SOAP note, add diagnoses, orders and prescriptions with
  an allergy check, and sign.
- Terminology lookup (ICD-10, CHV, RxNorm) when the terminology data has been loaded.
- Semantic search over anonymised signed notes (Qdrant).
- Nightly jobs: housekeeping, encrypted backup with a restore test, search indexing, research export
  with a k-anonymity threshold, and metrics.

## 4. System architecture

```
 Browser:  /chat (patient)     /portal (doctor)
                 \                 /
                  FastAPI (backend/app)
   auth · encounters · doctor · patient · search
                         |
   safety layers  ->  interview  ->  triage  ->  SOAP
                         |
   PostgreSQL          Redis             Qdrant           Ollama
   records, audit      locks, limits     note vectors     local LLM
```

Components communicate through function calls inside the FastAPI application, and over TCP/HTTP with
PostgreSQL, Redis, Qdrant and Ollama. The frontend is plain HTML, CSS and JavaScript served by
FastAPI.

### Emergency detection

| Layer | Method | Code |
|---|---|---|
| A | Text normalisation and spelling correction | `app/services/text_norm.py` |
| B | Regular-expression rules with negation handling | `app/services/red_flag.py` |
| C | Sentence-embedding similarity (soft warnings only) | `app/services/semantic_flag.py` |
| D | Local LLM classifier that must quote evidence | `app/services/llm_safety.py` |

`safety.combine` holds the whole policy for merging the layers:

- An LLM answer of `yes`, or `uncertain` with quoted evidence, locks the chat.
- If a rule matches and the LLM answers `no` **without quoting any evidence**, the lock is lowered to a
  warning. A `no` that still quotes a symptom contradicts itself, so the lock stays. For self-harm and
  overdose, lowering also requires the sentence itself to negate the match.
- If a rule matches and the LLM fails or takes longer than 8 seconds, the chat is locked.
- If no rule matches and the LLM fails, the request returns HTTP 503 with advice to call emergency
  services.

### Data flow of one patient message

1. Check the rate limit and take the encounter lock (Redis).
2. Save the message.
3. Run layers A to C, then layer D, and combine the results.
4. If the flag is hard: lock the encounter, score it as urgent, draft the SOAP note, stop.
5. Otherwise: the LLM extracts facts and asks the next question (4 to 10 patient messages).
6. When the intake is complete: triage, SOAP draft, move to the doctor queue.

### Main API routes

| Route | Purpose |
|---|---|
| `POST /auth/login`, `GET /auth/me` | Authentication |
| `POST /encounters` | Start an intake |
| `GET /encounters/screening`, `POST /encounters/{id}/screening` | Safety questions |
| `POST /encounters/{id}/messages` | Chat |
| `GET /doctor/queue`, `GET /doctor/encounters/{id}` | Doctor worklist |
| `POST /doctor/encounters/{id}/sign` | Sign the record |
| `GET /doctor/search` | Similar-case search |
| `GET /health` | PostgreSQL, Redis and Qdrant status |

The full list is at `http://localhost:8000/docs` while the server is running.

## 5. Folder structure

```
backend/
  app/            API routes, services, database models, settings
  alembic/        Database migrations
  jobs/           Nightly jobs (python -m jobs.run)
  scripts/        Data loading, demo data, command-line tools
  tests/          Unit, semantic and database tests
  evaluation/     Test sets, evaluation code and measured results
frontend/         Patient chat, doctor portal, shared script
airflow/          DAG and image for the nightly jobs (experimental)
docs/images/      Screenshots used in this file
.github/          Continuous integration (Ubuntu and Windows)
docker-compose.yml
docker-compose.gpu.yml
docker-compose.airflow.yml
```

## 6. Installation, run and test

Developed on Linux with Python 3.11 and Docker Compose.

| Platform | What has been checked |
|---|---|
| Linux | Sections 6.1 to 6.3 and 6.6, except the `ollama pull` step |
| Windows | In CI on a clean machine: installing the requirements, the unit tests, and that `run_nightly.bat` finds the virtual environment. The full system (Docker Desktop, Ollama, the web pages) is **not verified** |

### 6.1 Install

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt
```

CI runs this installation on clean Ubuntu and Windows machines. On Linux, install the CPU build of PyTorch
first if you do not need CUDA: `pip install torch --index-url https://download.pytorch.org/whl/cpu`.

### 6.2 Configure

Copy the template and fill in the empty values. `.env` is ignored by git; never commit it.

```bash
cp .env.example .env               # Windows: copy .env.example .env
```

Generate the values:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
python -c "import secrets; print(secrets.token_hex(32))"
```

Optional settings and their defaults are in `backend/app/config.py`, including `LLM_MODEL`,
`SEMANTIC_THRESHOLDS`, `LLM_UNCERTAIN_LEVEL` and `LLM_RULE_DOWNGRADE`.

### 6.3 Run

From the project root:

```bash
docker compose up -d postgres redis qdrant ollama
docker compose exec ollama ollama pull qwen2.5:7b-instruct   # first time only (about 4.7 GB)
cd backend
alembic upgrade head
python -m app.db.seed              # demo accounts
uvicorn app.main:app
```

All ports are published on `127.0.0.1` only. Ollama runs on the CPU by default. On a Linux host with an
AMD or Intel GPU, start the services with Vulkan acceleration instead:

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d
```

Then open `http://localhost:8000/chat/` (patient) or `http://localhost:8000/portal/` (doctor).

Demo accounts created by the seed script, for local use only:

| Role | Email | Password |
|---|---|---|
| Doctor | `doctor@demo1.vn` | `Demo@12345` |
| Patient (chart lists a penicillin allergy and hypertension) | `patient@demo.vn` | `Demo@12345` |
| Patient (empty chart) | `patient2@demo.vn` | `Demo@12345` |

The embedding model `sentence-transformers/all-MiniLM-L6-v2` is downloaded on first use.

Checked on 2026-12-23 against an empty database: migrations, seeding, server start, `/health`, and a full
walkthrough in a browser: four chats, one of them completed, then the doctor queue and one claimed case.
The model had been downloaded earlier, so the `ollama pull` step was not run that day.

### 6.4 Optional data (not verified)

Terminology files are not included in this repository. Download them from their publishers under
their own licences, then run from `backend/`:

```bash
python -m scripts.load_terminology icd10 <icd102019en.xml>
python -m scripts.load_terminology chv <CHV_concepts_terms.tsv>
python -m scripts.load_rxnorm <rxnorm_folder_with_RRF_files>
```

The spelling correction for emergency words uses `backend/app/data/redflag_terms.txt`, which is in the
repository. A larger optional word list, `medical_vocab.txt`, is ignored by git and can be generated with
`python -m scripts.build_vocab <text files>`.

### 6.5 Nightly jobs (a full run is not verified)

```bash
cd backend && python -m jobs.run all
```

On Windows, schedule `backend\scripts\run_nightly.bat` with Task Scheduler; it logs to `backups\nightly.log`.
`docker-compose.airflow.yml` is an experimental alternative: its image has never been built or run.

### 6.6 Tests

Run from `backend/`:

| Command | Needs | Result on 2026-12-23 |
|---|---|---|
| `pytest` | Nothing | 331 passed, 29 deselected (Linux, and CI on Ubuntu and Windows) |
| `pytest -m semantic` | Embedding model | 3 passed |
| `pytest -o addopts="" -m db` | PostgreSQL | 24 passed, 2 skipped (`pg_dump` not installed, so backup and restore were not tested) |

Evaluation:

```bash
python -m evaluation.run --check                # validate the test-set labels
python -m evaluation.run --module redflag       # needs Ollama
```

Each run writes to a new timestamped folder in `backend/evaluation/results/`. The reports already stored
there are kept exactly as they were produced, so their text is in Vietnamese; new reports are in English.

## 7. Example input and output

Real responses from the local server with synthetic data (`POST /encounters/{id}/messages`).

**Emergency: the chat is locked**

Input: `I have crushing chest pain and I can't breathe`

```json
{"locked": true, "category": "breathing",
 "message": "What you describe could be a medical emergency. Please call 115 or go to the nearest emergency room right now. Do not wait, and do not drive yourself if you feel unwell. This chat has been paused for your safety."}
```

**Partly negated emergency: the chat is locked**

Input: `no chest pain and shortness of breath`

```json
{"locked": true, "category": "breathing",
 "message": "What you describe could be a medical emergency. Please call 115 or go to the nearest emergency room right now. Do not wait, and do not drive yourself if you feel unwell. This chat has been paused for your safety."}
```

**Negated self-harm: warning only, the intake continues**

Input: `I'm not suicidal, I only need something for anxiety`

```json
{"locked": false, "message": "Thank you for letting me know. Can you tell me more about your anxiety?",
 "warning": "It sounds like things may be very hard right now. If you are thinking about harming yourself, please call 115 or reach a local crisis line or someone you trust now. I will also let the care team know."}
```

**A false warning (current limitation)**

Input: `I have had a sore throat for two days`

```json
{"locked": false, "message": "On a scale of 0 to 10, how severe would you rate your sore throat?",
 "warning": "If what you are feeling is an emergency, please call 115 now instead of waiting. I will let the care team know about this right away."}
```

## 8. Results

### Read this first

- The labels were assigned by an LLM (Claude) and have **not** been checked by a person.
- The same LLM wrote the sentences after reading the code. All of them are synthetic.
- The set was used to find errors before the changes, so the "after" numbers are likely optimistic.

### Emergency detection, before and after the changes (140 sentences: 69 emergency, 59 safe, 12 unclear)

Model `qwen2.5:7b-instruct`.

| Metric | Before | Lowering added | Current |
|---|---|---|---|
| Emergencies with any flag | 68/69 | 68/69 | 68/69 |
| Emergencies locked | 49/69 (71%) | 68/69 (99%) | 68/69 (99%) |
| Safe sentences locked | 4/59 (7%) | 0/59 | 1/59 (2%) |
| Safe sentences warned | 9/59 (15%) | 14/59 (24%) | 13/59 (22%) |
| Self-harm message sent for another problem, on lock | 5 | 0 | 0 |
| Self-harm message sent for another problem, on warning | 0 | 2 | 2 |
| Unclear sentences locked | 2/12 | 6/12 | 6/12 |

Sources, in `backend/evaluation/results/`: `baseline/`, `a3_downgrade/` and `a4_contradiction/`.

The last change keeps a lock when the LLM answers `no` but still quotes a symptom. It fixes "no chest pain
and shortness of breath", which had been lowered to a warning. This set shows no gain from it, only its
cost: one more safe sentence is locked (`rf-009`).

A new test set written by a person (`backend/evaluation/testset_v2/`) is still empty, so the
improvement is **not verified** on unseen data.

### Other modules, baseline only (not changed since)

| Module | Result |
|---|---|
| Fact extraction | precision 0.91, recall 0.68 (duration recall 0.17) |
| Multi-turn intake | recall 0.59; 34/169 questions repeated |
| Triage | 12/30 scored too low, 0/30 too high; specialty correct 29/30 |
| SOAP rewrite | 10/30 rewrites accepted by the validator |
| Query parsing | 13/20 fully correct |
| Similar-case search | recall@10 0.95 |
| Allergy check | 13/20 conflicts found; 3/20 missed and reported "clear" |
| Anonymisation | 8/25 identifiers leaked; 5/20 over-removed |

Source: `backend/evaluation/results/baseline/report.md`.

## 9. Limitations

- One emergency in the test set is still missed by every layer (a brief speech problem that resolved).
- Safe messages still raise warnings (13/59 on the test set), sometimes for the wrong emergency.
- The LLM can record a severity number that the patient never gave, and the SOAP draft repeats it.
- Triage under-scores urgent cases, and the allergy check and anonymisation have the gaps shown above.
- The allergy class table is demo data that no pharmacist has reviewed.
- Anonymisation is rule-based. It lowers risk but does not prevent re-identification.
- Messages are expected in English.
- Each chat message takes about 5 to 20 seconds on the development machine (LLM partly on CPU). In the
  walkthrough of 2026-12-23 the safety check once passed its 8-second limit; the rule had matched, so the
  chat was locked without the LLM's answer.
- `/health` always returns HTTP 200, even when a service is down, and does not check Ollama.
- Login attempts are limited per email address, so one person can lock another person's account out.
- The login and doctor routes have no HTTP-level tests.
- Loading terminology data, the full system on Windows, a full nightly run and Airflow are not verified.

## 10. Future improvements

- Collect a human-written, human-labelled test set and re-measure.
- Have a clinician review the triage rules, emergency categories and allergy data.
- Improve extraction of duration and medication, and accept severity only when the patient gives a number.
- Add drug-class cross-reactivity to the allergy check, and names and addresses to anonymisation.
- Return HTTP 503 from `/health` when a service is down, and limit logins by email and IP address.
- Add HTTP tests for the login and doctor routes.

## AI usage

This project was built with substantial AI assistance. See [AI_usage.md](AI_usage.md).

## License

[MIT](LICENSE). Terminology data (ICD-10, CHV, RxNorm) is not included and has its own licences.
