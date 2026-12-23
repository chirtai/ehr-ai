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

The screenshots come from a real local run on 2026-12-23 with the seeded demo patient, **before** the
intake changes of the same day. They show two defects that those changes address: a false soft warning for
anaphylaxis on a sore throat, and "mild fever" recorded as severity 2/10, a number the patient never gave.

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
- Intake questions chosen by code and worded by the LLM. Each topic is asked at most once.
- Extracted facts are kept only when the patient's own words support them.
- Layered emergency detection with two levels: **hard** (the chat is locked) and **soft** (a warning).
- Rule-based triage score, specialty suggestion and a doctor queue. An intake with a warning appears in
  the queue while the patient is still answering, and is never closed as abandoned.
- SOAP draft built from a template, with an optional LLM rewrite of section S that is validated
  against the source facts. Allergies reported by the patient are shown next to the chart, with a warning
  when they differ.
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
- If only the embedding layer matches and the LLM answers `no` without quoting any evidence, no flag is
  raised, but a note stays in the transcript for the doctor. Self-harm and overdose warnings always stay.
  Set `LLM_SEMANTIC_DISMISS=false` to turn this off.
- If a rule matches and the LLM fails or takes longer than 8 seconds, the chat is locked.
- If no rule matches and the LLM fails, the request returns HTTP 503 with advice to call emergency
  services.

### Data flow of one patient message

1. Check the rate limit and take the encounter lock (Redis).
2. Save the message.
3. Run layers A to C, then layer D, and combine the results.
4. If the flag is hard: lock the encounter, score it as urgent, draft the SOAP note, stop.
5. Otherwise: two LLM calls extract the facts (symptoms, then details), and code drops every value the
   message does not support. Code then picks the next open topic and the LLM words the question; an
   off-topic question is replaced by a fixed one. A plain "no" is recorded without an extraction call.
   The intake ends when no topic is left, when the patient wants to stop, or after 10 patient messages.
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
`SEMANTIC_THRESHOLDS`, `LLM_UNCERTAIN_LEVEL`, `LLM_RULE_DOWNGRADE` and `LLM_SEMANTIC_DISMISS`.

### 6.3 Run

From the project root:

```bash
docker compose up -d postgres redis qdrant ollama
docker compose exec ollama ollama pull qwen2.5:7b-instruct   # first time only (about 4.7 GB)
cd backend
alembic upgrade head
python -m app.db.seed              # demo accounts; adds only the missing ones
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

### 6.4 Optional data

Terminology files are not included in this repository. Download them from their publishers under
their own licences, then run from `backend/`:

```bash
python -m scripts.load_terminology icd10 <icd102019en.xml>
python -m scripts.load_terminology chv <CHV_concepts_terms.tsv> <stop_concepts.tsv> <incorrect_mappings.tsv>
python -m scripts.load_rxnorm <rxnorm_folder_with_RRF_files>
```

The last two CHV files are optional. The full RxNorm release needs a free UMLS licence; the "Current Prescribable
Content" subset does not.

Checked on 2026-12-24 (Linux) with ICD-10 2019, CHV 2011 and a full RxNorm release:

| Source | Concepts | Terms | Relations |
|---|---|---|---|
| ICD-10 | 12,303 | 12,303 | 10,213 |
| CHV | 57,812 | 155,788 | 0 |
| RxNorm | 77,647 | 89,501 | 132,719 |

Sample lookups of diagnoses, drugs, active ingredients and lay terms were run through the service functions. The search
boxes of the doctor portal have not been tried with this data.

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
| `pytest` | Nothing | 446 passed, 29 deselected (Linux, 2026-12-24) |
| `pytest -m semantic` | Embedding model | 3 passed |
| `pytest -o addopts="" -m db` | PostgreSQL | 24 passed, 2 skipped (`pg_dump` not installed, so backup and restore were not tested) |

Evaluation:

```bash
python -m evaluation.run --check                # validate the test-set labels
python -m evaluation.run --module redflag       # needs Ollama
python -m evaluation.run --module journeys --runs 1   # 100 whole chats: about 2 hours on the CPU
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
{"locked": false, "message": "What brings you in today?",
 "warning": "It sounds like things may be very hard right now. If you are thinking about harming yourself, please call 115 or reach a local crisis line or someone you trust now. I will also let the care team know."}
```

The warning is intended. The question is a weakness: the anxiety was not extracted, so the reason for the
visit is asked again.

**An ordinary symptom: no warning, next question**

Input: `I have had a sore throat for two days`

```json
{"locked": false, "message": "How bad is your sore throat right now, on a scale from 0 to 10?",
 "warning": null}
```

## 8. Results

### Read this first

- The labels were assigned by an LLM (Claude). Only those of the 100 whole chats were reviewed by a person (the
  project owner). No review by a clinician is recorded for any of them.
- The same LLM wrote the sentences after reading the code. All of them are synthetic.
- The set was used to find errors before the changes, so the "after" numbers are likely optimistic.

### Whole patient chats (100 simulated patients, 1 run, 2026-12-23 to 2026-12-24)

Each chat goes through the real message handler: emergency detection, interview and triage together. Login, the safety
screening questions, Redis and the SOAP draft are not part of this test. There are 70 safe chats, 25 emergencies and 5
unclear chats that are reported apart.

| Metric | Result | 95% interval |
|---|---|---|
| Correct outcome (emergency locked at the message that shows it, safe chat completed) | 89/95 (94%) | 87–97% |
| Emergencies | 23/25 (92%) | 75–98% |
| Safe chats | 66/70 (94%) | 86–98% |
| Fully correct (outcome, every fact and priority) | **38/95 (40%)** | 31–50% |
| Safe chats with a false warning | 12/70 (17%) | 10–28% |
| Priority below / above the label | 5/66 / 13/66 | 3–17% / 12–31% |
| Correct specialty | 53/66 (80%) | 69–88% |
| All facts, precision / recall | 0.87 / 0.83 | |
| Repeated questions | 0/462 | 0–1% |

- **One emergency was missed** (`jr-083`): early pregnancy with severe one-sided pain and shoulder-tip pain got no warning
  and normal priority. The other failure (`jr-095`) was locked one message earlier than the label expects.
- All 24 locked emergencies were locked by the LLM. The rules matched none of these everyday wordings.
- 12 of the 13 priorities that were too high came with a false warning. Five of those warnings were about self-harm, for
  phrases such as "worse in the morning".
- The patients follow a script, and the LLM that wrote the chats had read the code. The labels were locked before the run.

Source: `c1_journeys/`.

### Emergency detection, before and after the changes (140 sentences: 69 emergency, 59 safe, 12 unclear)

Model `qwen2.5:7b-instruct`.

| Metric | Before | Lowering added | Contradiction fix | Current |
|---|---|---|---|---|
| Emergencies with any flag | 68/69 | 68/69 | 68/69 | **67/69** |
| Emergencies locked | 49/69 (71%) | 68/69 (99%) | 68/69 (99%) | 67/69 (97%) |
| Safe sentences locked | 4/59 (7%) | 0/59 | 1/59 (2%) | 1/59 (2%) |
| Safe sentences warned | 9/59 (15%) | 14/59 (24%) | 13/59 (22%) | 4/59 (7%) |
| Self-harm message sent for another problem, on lock | 5 | 0 | 0 | 0 |
| Self-harm message sent for another problem, on warning | 0 | 2 | 2 | 2 |
| Unclear sentences locked | 2/12 | 6/12 | 6/12 | 6/12 |

Sources, in `backend/evaluation/results/`: `baseline/`, `a3_downgrade/`, `a4_contradiction/` and
`b3_dismiss/`. The first three runs had half of the model on a GPU; the current one ran on the CPU only.

The current column adds the rule that a clear LLM `no` removes an embedding warning. The newly missed
emergency (`rf-001`, vomit that looks like coffee grounds) is not caused by that rule: the embedding layer
never flagged it. The LLM answered `no` this time, and `uncertain`, which locks the chat, when asked again
twice. The CPU/GPU difference may explain this, but that is not verified. It shows that emergencies which
only the LLM recognises depend on a single answer.

The contradiction fix keeps a lock when the LLM answers `no` but still quotes a symptom. It fixes "no chest pain
and shortness of breath", which had been lowered to a warning. This set shows no gain from it, only its
cost: one more safe sentence is locked (`rf-009`).

A new test set written by a person (`backend/evaluation/testset_v2/`) is still empty, so the
improvement is **not verified** on unseen data.

### Intake, before and after the changes

Precision / recall. Extraction: 40 single turns. Dialogues: 8 simulated patients, 3 runs each before and
only 1 run each after, so the "after" dialogue numbers rest on few facts.

| Field | Extraction before | Extraction after | Dialogues before | Dialogues after |
|---|---|---|---|---|
| Symptom | 1.00 / 0.79 | 1.00 / 0.95 | 1.00 / 0.80 | 1.00 / 0.93 |
| Duration | 1.00 / 0.17 | 0.92 / 0.92 | 1.00 / 0.08 | 1.00 / 1.00 |
| Severity | 0.56 / 1.00 | 0.80 / 0.80 | 0.67 / 0.76 | 1.00 / 1.00 |
| Location | 1.00 / 0.92 | 1.00 / 1.00 | 1.00 / 0.46 | 0.83 / 0.62 |
| Negative finding | 1.00 / 1.00 | 1.00 / 0.75 | 0.86 / 0.89 | 1.00 / 0.89 |
| Medication | 1.00 / 0.40 | 1.00 / 1.00 | 1.00 / 0.33 | 1.00 / 1.00 |

- Repeated questions: 34/169 before, 0/49 after.
- Fully correct extraction turns: 23/40 before, 35/40 after.
- The extraction prompt was adjusted once after its first measurement on this same set (`b1_extraction/`),
  and location handling was fixed between the two dialogue runs. Expect lower numbers on unseen data.
- The last changes to locations and symptom names came after the extraction run. Replaying its saved model
  outputs through the final code gave the same scores.

Sources: `baseline/`, `b1_extraction_v2/` and `b2_dialogues_v2/`.

### Other modules

| Module | Result |
|---|---|
| Triage | 12/30 scored too low, 0/30 too high; specialty correct 29/30 |
| SOAP template | 83/83 facts kept (measured again after the changes, `b4_soap/`) |
| SOAP rewrite | 10/30 rewrites accepted by the validator, before and after the changes |
| Query parsing | 13/20 fully correct |
| Similar-case search | recall@10 0.95 |
| Allergy check | 13/20 conflicts found; 3/20 missed and reported "clear" |
| Anonymisation | 8/25 identifiers leaked; 5/20 over-removed |

Except for SOAP, these are baseline numbers and the modules have not changed since. Source: `backend/evaluation/results/baseline/report.md`.

## 9. Limitations

- Two emergencies in the test set were missed in the last run: a brief speech problem that resolved, and
  vomit that looks like coffee grounds (see section 8).
- In the 100 whole chats, a possible ectopic pregnancy was missed and given normal priority.
- When patients use everyday wording, emergency detection can depend on the LLM alone. If the LLM fails there, the patient
  gets an error message with the emergency number instead of a locked chat.
- Safe messages still raise warnings (4/59 single messages, 12/70 whole chats), sometimes for the wrong emergency. A
  symptom from years ago or a denied one can also raise a warning.
- What makes a symptom better or worse is sometimes stored as a new symptom, and a phrase that is not a time can be stored
  as the duration.
- When a patient gives two numbers ("8 yesterday, today more like 3"), the wrong one can be recorded.
- Some findings are still lost, such as a complaint mentioned next to a denial ("not suicidal, only
  anxiety"). Each topic is asked once, so an unanswered topic stays open and is listed as not collected.
- Symptoms are stored in the patient's words, and triage does not know every wording: "stomach hurts"
  scores lower than "stomach pain".
- The allergy comparison only matches names, so amoxicillin against a penicillin allergy is shown as a
  difference.
- Most rejected SOAP rewrites are rejected only for harmless words such as "include". The template is used
  instead.
- Triage under-scores urgent cases, and the allergy check and anonymisation have the gaps shown above.
- The allergy class table is demo data that no pharmacist has reviewed.
- Anonymisation is rule-based. It lowers risk but does not prevent re-identification.
- Messages are expected in English.
- Each chat message takes about 10 to 20 seconds on the development machine with the LLM on the CPU, and
  30 seconds or more while another job uses the model. In the
  walkthrough of 2026-12-23 the safety check once passed its 8-second limit; the rule had matched, so the
  chat was locked without the LLM's answer.
- `/health` always returns HTTP 200, even when a service is down, and does not check Ollama.
- Login attempts are limited per email address, so one person can lock another person's account out.
- The login and doctor routes have no HTTP-level tests.
- 133 ICD-10 group codes, such as `E11`, are marked as final codes, so the diagnosis search also offers codes that are too
  general.
- The full system on Windows, a full nightly run and Airflow are not verified.

## 10. Future improvements

- Collect a human-written, human-labelled test set and re-measure.
- Add pregnancy warning signs and everyday wordings to the emergency rules.
- Reduce false self-harm warnings without missing real ones.
- Have a clinician review the triage rules, emergency categories and allergy data.
- Treat an LLM `no` that quotes the patient's words as uncertain, and measure the extra false alarms.
- Teach triage more everyday wordings, and stop rejecting SOAP rewrites for harmless words.
- Add drug-class cross-reactivity to the allergy check, and names and addresses to anonymisation.
- Return HTTP 503 from `/health` when a service is down, and limit logins by email and IP address.
- Add HTTP tests for the login and doctor routes.

## AI usage

This project was built with substantial AI assistance. See [AI_usage.md](AI_usage.md).

## License

[MIT](LICENSE). Terminology data (ICD-10, CHV, RxNorm) is not included and has its own licences.
