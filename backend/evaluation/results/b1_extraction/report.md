# Evaluation report

> **Label source: assigned by an LLM (Claude) at the project owner's request on 2026-12-23. Not reviewed by a person.**
> The LLM that assigned the labels also wrote the sentences and had read the code being measured. The numbers below are
> agreement between the system and an LLM, not verified accuracy. For human labels: edit `testset/*.yaml`, run `--lock`, then measure again.
> All patients, names, phone numbers and messages in the test set are synthetic.

```json
{
  "time": "2026-12-23T20:39:09",
  "code_sha256": "ed4727dec7c9aa17",
  "python": "3.11.18",
  "llm_model": "qwen2.5:7b-instruct",
  "safety_model": "qwen2.5:7b-instruct",
  "llm_yes_level": "hard",
  "llm_uncertain_level": "hard",
  "llm_rule_downgrade": true,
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

## Fact extraction

| Field | Precision | Recall | F1 | correct / extra / missing |
|---|---|---|---|---|
| symptom | 0.95 | 0.95 | 0.95 | 18 / 1 / 1 |
| duration | 0.92 | 0.92 | 0.92 | 11 / 1 / 1 |
| severity | 1.00 | 1.00 | 1.00 | 5 / 0 / 0 |
| location | 1.00 | 1.00 | 1.00 | 12 / 0 / 0 |
| negative | 1.00 | 0.75 | 0.86 | 3 / 0 / 1 |
| medication | 1.00 | 0.60 | 0.75 | 3 / 0 / 2 |
| all | 0.96 | 0.91 | 0.94 | 52 / 2 / 5 |

- Fully correct turns: 33/40 = 82% [68%–91%]
- wants_to_stop correct: 40/40 = 100% [91%–100%] (false stops 0, missed stops 0)
- Output rejected by the schema: 0/40 = 0% [0%–9%]; LLM call errors: 0
- Latency: p50 6.8s, p95 10.5s

## ICD / drug lookup

not measured (empty DB)
