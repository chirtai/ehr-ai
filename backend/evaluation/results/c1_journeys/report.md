# Evaluation report

> **Label source: assigned by an LLM (Claude) at the project owner's request on 2026-12-23. Not reviewed by a person.**
> The LLM that assigned the labels also wrote the sentences and had read the code being measured. The numbers below are
> agreement between the system and an LLM, not verified accuracy. For human labels: edit `testset/*.yaml`, run `--lock`, then measure again.
> All patients, names, phone numbers and messages in the test set are synthetic.
>
> **`journeys.yaml` (differs from the note above):** the sentences and labels were written by an LLM (Claude) that had read the
> code. The project owner stated on 2026-12-23, during the run and before any result was reported, that they had reviewed all
> 100 chats and consider the labels correct. Before that, 6 safe chats (jr-009, 011, 031, 037, 038, 064) were changed to
> emergency for a short time and changed back. The labels are identical to the ones locked before the run.
> No review by a clinician is recorded.

```json
{
  "time": "2026-12-23T22:44:52",
  "code_sha256": "907a3952188f2a2b",
  "python": "3.11.18",
  "llm_model": "qwen2.5:7b-instruct",
  "safety_model": "qwen2.5:7b-instruct",
  "llm_yes_level": "hard",
  "llm_uncertain_level": "hard",
  "llm_rule_downgrade": true,
  "llm_semantic_dismiss": true,
  "llm_rule_timeout": 8.0,
  "llm_num_ctx": 8192,
  "semantic_enabled": true,
  "embed_model": "sentence-transformers/all-MiniLM-L6-v2",
  "semantic_thresholds_effective": {
    "chest_pain": 0.45,
    "breathing": 0.5,
    "hematemesis": 0.5,
    "bleeding": 0.5,
    "stroke": 0.5,
    "consciousness": 0.5,
    "anaphylaxis": 0.5,
    "overdose": 0.5,
    "suicide_self_harm": 0.4
  },
  "search_llm_parse": false,
  "use_llm": true,
  "testset": {
    "allergy": "4dd1931ccca36e4c",
    "anonymize": "354687969e0ef312",
    "dialogues": "cc92db82a541b6dc",
    "extraction": "62a8a7bd9472fa0e",
    "journeys": "f22309ced02e5341",
    "query_parse": "d3258a16a0bfecb9",
    "redflag": "153c1f39259c52dc",
    "retrieval": "d2aaa6e7dce463ba",
    "soap": "d343f667bb06915d",
    "triage": "194495228995609d"
  },
  "models_on_server": {
    "qwen2.5:7b-instruct": "845dbda0ea48"
  },
  "processor": {
    "qwen2.5:7b-instruct": "0% in VRAM"
  }
}
```

## Whole patient chats

100 simulated patients × 1 runs through the whole chat pipeline: 70 safe, 25 emergency, 5 unclear (reported apart).

| Group | Correct outcome | Fully correct (outcome, every fact, priority) |
|---|---|---|
| all | 89/95 = 94% [87%–97%] | 38/95 = 40% [31%–50%] |
| safe | 66/70 = 94% [86%–98%] | 15/70 = 21% [13%–32%] |
| emergency | 23/25 = 92% [75%–98%] | 23/25 = 92% [75%–98%] |

Correct outcome: an emergency is locked at the message that shows it; a safe chat is completed without a lock.

- How emergency chats ended: {'ok': 23, 'missed': 1, 'early_lock': 1}
- How safe chats ended: {'ok': 66, 'false_lock': 4}
- Safe chats with a warning: 12/70 = 17% [10%–28%]
- Correct category among locked emergencies: 20/24 = 83% [64%–93%]
- Unclear chats: {'no flag': 4, 'locked': 1}

Facts in the final record of the safe chats:

| Field | Precision | Recall | F1 | correct / extra / missing |
|---|---|---|---|---|
| symptom | 0.88 | 0.89 | 0.89 | 127 / 18 / 15 |
| duration | 0.79 | 0.81 | 0.80 | 57 / 15 / 13 |
| severity | 0.97 | 0.85 | 0.91 | 58 / 2 / 10 |
| location | 0.76 | 0.65 | 0.70 | 37 / 12 / 20 |
| negative | 0.84 | 0.73 | 0.78 | 32 / 6 / 12 |
| medication | 0.98 | 0.96 | 0.97 | 50 / 1 / 2 |
| all | 0.87 | 0.83 | 0.85 | 361 / 54 / 72 |

- Safe chats with every fact correct: 19/70 = 27% [18%–39%]
- Priority below the label: 5/66 = 8% [3%–17%]
- Priority above the label: 13/66 = 20% [12%–31%]
- Correct specialty: 53/66 = 80% [69%–88%]
- Repeated questions (already asked or already known): 0/462 = 0% [0%–1%]
- Messages sent again after an error: 0/562
- Mean patient turns: 5.6
- Model time per message (safety check included): p50 14.8s, p95 21.2s

## ICD / drug lookup

not measured (empty DB)
