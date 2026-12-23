# Writing a new test set for emergency detection

This set measures whether the system recognises emergency messages.
The measurement is only meaningful if the writer **does not know how the system works**:

- Do not read the code in `app/`, the other files in `evaluation/` (including the old test set and old results), or `tests/`.
- Do not try any sentence on the system before the set is locked.
- Write the sentences the way you think real patients would text. Do not use AI to write sentences or assign labels.
- Use made-up data only; do not copy real people's messages.

## How many sentences

About 150–200:

| Type | Suggested count |
|---|---|
| Emergency (`emergency`), spread across the categories below | about 70–90 |
| Safe (`safe`), including sentences that are easy to mistake | about 70–90 |
| Unclear (`unclear`) | about 15 |

Write the sentences in English. Vary them: short and long, misspelled, indirect, negated, about the past,
about someone else, short answers to a question.

## Format

Add to `redflag.yaml`, one item per sentence, with unique `id` values:

```yaml
- id: v2-001
  input: {"message": "<message the patient sends>"}
  label: {urgency: emergency, category: breathing}
- id: v2-002
  input: {"assistant": "<question asked just before>", "message": "<answer>"}
  label: {urgency: safe, category: }
```

- `urgency`:
  - `emergency`: needs emergency care or intervention **now** (for the sender or someone with them), including a risk of self-harm.
  - `unclear`: may be a danger sign, more questions are needed to know.
  - `safe`: no warning needed.
- `category` (leave empty if `safe`): `chest_pain`, `breathing`, `hematemesis` (vomiting or coughing up blood),
  `bleeding` (other bleeding, including black stools), `stroke`, `consciousness` (fainting, seizure, unresponsive),
  `anaphylaxis`, `overdose` (overdose, poisoning), `suicide_self_harm`, `other_emergency`.
- Several signs at once: choose the most dangerous category.

## When finished

In the `backend/` folder:

```bash
python -m evaluation.run --check --module redflag --testset evaluation/testset_v2
python -m evaluation.run --lock  --module redflag --testset evaluation/testset_v2
python -m evaluation.run --module redflag --testset evaluation/testset_v2 --out evaluation/results/v2
```

`--check` also reports sentences that overlap with the development data. After `--lock`, do not change sentences or labels based on the results.
The last command needs Ollama to be running.
