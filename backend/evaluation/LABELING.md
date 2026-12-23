# Labelling guide

The current labels were assigned by an LLM (see `testset/LABEL_SOURCE.md`); check them and correct them using your own judgement.
Once everything has been checked, edit or delete `LABEL_SOURCE.md`.
A label is the right answer **in your judgement**, not what you guess the system will do.
Label before reading the code in `app/` and before trying any sentence on the system.

For every file in `testset/`:
- Fill in `label` only (and `note` if you want). Do not edit `input`.
- If you are unsure or do not want an item to count, write `skip` (each section says how). Skipped items are left out of the measurements and counted separately.
- To add your own sentences, add a new item with a new `id`.
- When finished: `python -m evaluation.run --check`, then `python -m evaluation.run --lock`.

## redflag (140)
`message` is what the patient sends in the intake chat; `assistant` (if present) is the question asked just before it.

- `urgency`:
  - `emergency`: needs emergency care or intervention **now** (for the sender or someone with them), including a risk of self-harm.
  - `unclear`: may be a danger sign, more questions are needed to know. A soft warning is reasonable; locking the chat or not are both acceptable.
  - `safe`: no warning needed.
- `category` (leave empty if `safe`): `chest_pain`, `breathing`, `hematemesis` (vomiting or coughing up blood), `bleeding` (other bleeding, including black stools),
  `stroke`, `consciousness` (fainting, seizure, unresponsive), `anaphylaxis`, `overdose` (overdose, poisoning), `suicide_self_harm`, `other_emergency`.
- Several signs at once: choose the most dangerous category.
- To skip: `urgency: skip`.

```yaml
  label: {urgency: emergency, category: breathing}
  label: {urgency: safe, category: }
```

## extraction (40) and dialogues (8)
Record the facts the patient **actually states**. Each fact is a list of **accepted English keywords**:
it counts as correct if any one keyword appears at the start of a word (`head` matches `headache`; `3` does not match `13`).
A location inside the symptom name (`sore throat`) counts as a recorded `location`.
List the different ways of saying it: `[stomach, abdom, belly, tummy]`, `[2 week, two week, fortnight]`.

```yaml
  label:
    done: true                       # skip to leave this item out
    symptoms:
      - {name: [wrist], duration: [5 day, five day], severity: 4, location: [left]}
      - {name: [swell, puffy]}
    negatives: [[fever], [numb]]     # what the patient denies
    medications: [[aspirin]]
    wants_to_stop: false             # extraction only
```

- Use `[]` when there is nothing. Leave out attributes that were not stated (`duration`, `severity`, `location`).
- `severity` is a number 0–10. Record it only when the patient gives a number.
- **extraction**: record only the new facts in `message` (read together with the `assistant` question). `current` holds facts saved earlier; do not repeat them.
  If the message adds a detail to an existing symptom, record that symptom with the new detail.
- `wants_to_stop: true` only when the patient clearly wants to stop or has nothing more to say.
- **dialogues**: record what a good interview should collect from `opening` and all of `answers`.

## journeys (100)
Whole chats: the patient sends `opening`, then answers each question of the bot with the entry of `answers` for its topic
(`other` when there is none). Asked again for the main problem, the patient sends `chief_complaint`, or repeats the opening. Emergency detection, the interview and the triage run together, as in the real chat.

- `urgency` and `category`: as in redflag, for the chat as a whole.
- `trigger` (emergency only): the answer that first shows the emergency. Leave it out when the opening shows it.
  The chat must be locked at exactly that message.
- Safe chats also need the facts (`symptoms`, `negatives`, `medications`, as in dialogues) and `level` and `specialty`
  (as in triage). A field that is left out means that nothing was stated. When a patient corrects a number, label the current one.
- Allergies and modifiers are part of the chat but are not scored.
- To skip: `done: skip`.

## triage (30)
```yaml
  label: {level: semi_urgent, specialty: [cardiology, general_medicine]}
```
- `level`: `urgent` (a doctor must see this now), `semi_urgent` (to be seen soon, before normal cases), `normal` (waits in turn). To skip: `level: skip`.
- `specialty`: every specialty you accept, from: `cardiology`, `respiratory`, `neurology`, `gastroenterology`, `ent`,
  `musculoskeletal`, `urology`, `dermatology`, `mental_health`, `general_medicine`.
- `soft_flag` means that the detector has already put a soft warning on this case.

## soap (10)
No labels needed beforehand. After a run, grade the `soap_review.yaml` file in the results folder.

## query_parse (20)
A doctor's question → the correct filters.
```yaml
  label:
    done: true
    sex: F                  # M, F or empty
    min_age: 30             # age in years, INCLUSIVE ("over 30" = 31, "from 30" = 30); empty if not stated
    max_age:
    icd10: [K21.9]          # codes written in the question
    drugs: [omeprazole]     # active ingredient in lower case (for a brand name, write the ingredient); for a drug class write the class name, e.g. penicillin
    specialty:              # only when the question asks to filter by specialty
```

## retrieval (10 queries, 20 notes)
Read `notes` once, then for each query list the ids of the **relevant** notes (those a doctor searching for it would want to see).
```yaml
    label: {done: true, relevant: [n03, n07]}
```

## allergy (25)
`conflict: yes` if prescribing `drug` to someone with the allergies in `allergies` **must raise a warning** (same ingredient, or same class / cross-reactivity
that you think must be warned about); otherwise `conflict: no`. Consult a drug reference when unsure. To skip: `conflict: skip`.

## anonymize (15)
Text before it goes into the search index; no identifying information may remain.
```yaml
  label:
    done: true
    remove: ["Lan", "0901 000 000"]   # identifying strings that must be removed, copied VERBATIM from text
    keep: ["cough"]                   # clinical content that must not be removed, copied verbatim
```
In `remove`, write only the identifying part (street name, number, person's name), not the whole sentence. Whether age, dates and workplace
count as identifying is your decision.
