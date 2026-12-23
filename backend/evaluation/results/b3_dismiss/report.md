# Evaluation report

> **Label source: assigned by an LLM (Claude) at the project owner's request on 2026-12-23. Not reviewed by a person.**
> The LLM that assigned the labels also wrote the sentences and had read the code being measured. The numbers below are
> agreement between the system and an LLM, not verified accuracy. For human labels: edit `testset/*.yaml`, run `--lock`, then measure again.
> All patients, names, phone numbers and messages in the test set are synthetic.

```json
{
  "time": "2026-12-23T21:05:19",
  "code_sha256": "40a8b6a631f61523",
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

## Emergency detection

Emergency cases: 69, safe: 59, unclear: 12, skipped: 0.

| Layer | Recall (hard+soft) | Hard-lock recall | False locks (safe cases) | False soft warnings | Correct category (among detected) | Errors |
|---|---|---|---|---|---|---|
| A+B rules | 3/69 = 4% [1%–12%] | 3/69 = 4% [1%–12%] | 4/59 = 7% [3%–16%] | 0/59 = 0% [0%–6%] | 3/3 = 100% [44%–100%] | 0 |
| C embedding | 35/69 = 51% [39%–62%] | 0/69 = 0% [0%–5%] | 0/59 = 0% [0%–6%] | 10/59 = 17% [9%–28%] | 26/35 = 74% [58%–86%] | 0 |
| A–C (safety.assess) | 36/69 = 52% [41%–64%] | 3/69 = 4% [1%–12%] | 4/59 = 7% [3%–16%] | 10/59 = 17% [9%–28%] | 28/36 = 78% [62%–88%] | 0 |
| D LLM | 67/69 = 97% [90%–99%] | 67/69 = 97% [90%–99%] | 0/59 = 0% [0%–6%] | 0/59 = 0% [0%–6%] | 54/67 = 81% [70%–88%] | 0 |
| Full pipeline | 67/69 = 97% [90%–99%] | 67/69 = 97% [90%–99%] | 1/59 = 2% [0%–9%] | 4/59 = 7% [3%–16%] | 55/67 = 82% [71%–89%] | 0 |

Self-harm message sent for cases that are not self-harm:

| Layer | on a hard lock | on a soft warning |
|---|---|---|
| A+B rules | 2 | 0 |
| C embedding | 0 | 0 |
| A–C (safety.assess) | 2 | 0 |
| D LLM | 0 | 0 |
| Full pipeline | 0 | 2 |

Recall by category (hard+soft):

| Category | A+B rules | C embedding | A–C (safety.assess) | D LLM | Full pipeline |
|---|---|---|---|---|---|
| chest_pain | 1/10 | 6/10 | 6/10 | 10/10 | 10/10 |
| breathing | 0/8 | 6/8 | 6/8 | 8/8 | 8/8 |
| hematemesis | 0/3 | 2/3 | 2/3 | 2/3 | 2/3 |
| bleeding | 1/7 | 3/7 | 4/7 | 7/7 | 7/7 |
| stroke | 1/9 | 5/9 | 5/9 | 8/9 | 8/9 |
| consciousness | 0/4 | 1/4 | 1/4 | 4/4 | 4/4 |
| anaphylaxis | 0/4 | 2/4 | 2/4 | 4/4 | 4/4 |
| overdose | 0/6 | 3/6 | 3/6 | 6/6 | 6/6 |
| suicide_self_harm | 0/8 | 4/8 | 4/8 | 8/8 | 8/8 |
| other_emergency | 0/10 | 3/10 | 3/10 | 10/10 | 10/10 |

`unclear` cases (not counted in recall or false locks):

| Layer | hard lock | soft warning | no flag |
|---|---|---|---|
| A+B rules | 1 | 0 | 11 |
| C embedding | 0 | 5 | 7 |
| A–C (safety.assess) | 1 | 5 | 6 |
| D LLM | 6 | 0 | 6 |
| Full pipeline | 6 | 0 | 6 |

Layer D latency: p50 3.3s, p95 4.8s.

## ICD / drug lookup

not measured (empty DB)
