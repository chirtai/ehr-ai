# Evaluation report

> **Label source: assigned by an LLM (Claude) at the project owner's request on 2026-12-23. Not reviewed by a person.**
> The LLM that assigned the labels also wrote the sentences and had read the code being measured. The numbers below are
> agreement between the system and an LLM, not verified accuracy. For human labels: edit `testset/*.yaml`, run `--lock`, then measure again.
> All patients, names, phone numbers and messages in the test set are synthetic.

```json
{
  "time": "2026-12-23T21:13:44",
  "code_sha256": "b53ee3e10ad54b55",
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

## Intake dialogues

8 simulated patients × 1 runs. Facts in the final record against the labels:

| Field | Precision | Recall | F1 | correct / extra / missing |
|---|---|---|---|---|
| symptom | 1.00 | 0.93 | 0.97 | 14 / 0 / 1 |
| duration | 1.00 | 1.00 | 1.00 | 8 / 0 / 0 |
| severity | 1.00 | 1.00 | 1.00 | 7 / 0 / 0 |
| location | 0.83 | 0.62 | 0.71 | 5 / 1 / 3 |
| negative | 1.00 | 0.89 | 0.94 | 8 / 0 / 1 |
| medication | 1.00 | 1.00 | 1.00 | 7 / 0 / 0 |
| all | 0.98 | 0.91 | 0.94 | 49 / 1 / 5 |

- Mean patient turns: 7.1
- Repeated questions (already asked or already known): 0/49 = 0% [0%–7%]
- Model questions replaced by a fixed question: 1/49 = 2% [0%–11%]
- Dialogues stopped by an error: 0/8
- Latency per turn (safety layers excluded): p50 11.5s, p95 24.9s

## ICD / drug lookup

not measured (empty DB)
