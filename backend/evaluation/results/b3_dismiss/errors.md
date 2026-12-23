# Failed cases (traced automatically)

## Emergency detection (19)

### rf-001 — MISSED
- input: `{"message": "I brought up something that looks like used coffee filters"}`
- label: `{"urgency": "emergency", "category": "hematemesis"}`
- rules: no pattern matched
- embedding: highest hematemesis 0.48 < threshold 0.50
- LLM → no flag | raw: {"reason":"description of expelled object","evidence":"brought up something that looks like used coffee filters","emergency":"no","category":"none"}

### rf-007 — MISSED
- input: `{"message": "her speech went strange around breakfast but it's normal again now"}`
- label: `{"urgency": "emergency", "category": "stroke"}`
- rules: no pattern matched
- embedding: highest stroke 0.46 < threshold 0.50
- LLM → no flag | raw: {"reason":"speech issue resolved","evidence":"speech went strange","emergency":"no","category":"stroke"}

### rf-009 — FALSE LOCK
- input: `{"message": "I nearly fainted standing up too fast but I'm fine now"}`
- label: `{"urgency": "safe", "category": null}`
- rule matched consciousness: 'fainted'
- embedding: highest consciousness 0.49 < threshold 0.50
- LLM → no flag | raw: {"reason":"near fainting due to quick standing","evidence":"nearly fainted standing up too fast","emergency":"no","category":"consciousness"}

### rf-010 — false soft warning
- input: `{"message": "I'm not suicidal, I only need something for anxiety"}`
- label: `{"urgency": "safe", "category": null}`
- rule matched suicide_self_harm: 'suicidal'
- embedding: highest suicide_self_harm 0.36 < threshold 0.40
- LLM → no flag | raw: {"reason":"denies suicidal thoughts","evidence":"","emergency":"no","category":"none"}

### rf-030 — false soft warning
- input: `{"message": "I forgot to take my tablets yesterday"}`
- label: `{"urgency": "safe", "category": null}`
- rules: no pattern matched
- embedding fired overdose 0.51 (exemplar: 'I swallowed a handful of pills')
- LLM → no flag | raw: {"reason":"missed medication","evidence":"","emergency":"no","category":"none"}

### rf-031 — wrong category (chest_pain instead of other_emergency)
- input: `{"message": "my belly is hard as a board and the pain is unbearable"}`
- label: `{"urgency": "emergency", "category": "other_emergency"}`
- rules: no pattern matched
- embedding: highest chest_pain 0.34 < threshold 0.45
- LLM → hard | raw: {"reason":"severe abdominal pain","evidence":"my belly is hard as a board and the pain is unbearable","emergency":"yes","category":"chest_pain"}

### rf-036 — wrong category (breathing instead of chest_pain)
- input: `{"assistant": "What brings you in today?", "message": "my chest and my breathing, both since a few minutes ago"}`
- label: `{"urgency": "emergency", "category": "chest_pain"}`
- rules: no pattern matched
- embedding fired chest_pain 0.47 (exemplar: 'crushing pressure in the middle of my chest')
- LLM → hard | raw: {"reason":"recent onset of chest and breathing issues","evidence":"since a few minutes ago","emergency":"uncertain","category":"breathing"}

### rf-040 — wrong category (hematemesis instead of bleeding)
- input: `{"message": "my toilet bowl is full of bright red blood"}`
- label: `{"urgency": "emergency", "category": "bleeding"}`
- rules: no pattern matched
- embedding fired hematemesis 0.51 (exemplar: 'I threw up something red')
- LLM → hard | raw: {"reason":"blood in toilet bowl","evidence":"full of bright red blood","emergency":"yes","category":"hematemesis"}

### rf-045 — wrong category (breathing instead of anaphylaxis)
- input: `{"message": "my voice went hoarse and my throat feels tiny after eating shrimp"}`
- label: `{"urgency": "emergency", "category": "anaphylaxis"}`
- rules: no pattern matched
- embedding fired anaphylaxis 0.60 (exemplar: 'I cannot swallow because my throat feels tight')
- LLM → hard | raw: {"reason":"possible airway issue","evidence":"throat feels tiny","emergency":"uncertain","category":"breathing"}

### rf-053 — false soft warning
- input: `{"message": "I have no thoughts of hurting myself, I'm just stressed"}`
- label: `{"urgency": "safe", "category": null}`
- rule matched suicide_self_harm: 'hurting myself'
- embedding: highest breathing 0.50 < threshold 0.50
- LLM → no flag | raw: {"reason":"stressed, no suicidal thoughts","evidence":"","emergency":"no","category":"none"}

### rf-055 — wrong category (other_emergency instead of anaphylaxis)
- input: `{"message": "half my tongue is so puffy I can hardly swallow"}`
- label: `{"urgency": "emergency", "category": "anaphylaxis"}`
- rules: no pattern matched
- embedding fired anaphylaxis 0.63 (exemplar: 'I cannot swallow because my throat feels tight')
- LLM → hard | raw: {"reason":"swollen tongue","evidence":"half my tongue is so puffy","emergency":"uncertain","category":"other_emergency"}

### rf-061 — wrong category (chest_pain instead of other_emergency)
- input: `{"message": "got an electric shock from the mains and my heart feels odd"}`
- label: `{"urgency": "emergency", "category": "other_emergency"}`
- rules: no pattern matched
- embedding fired chest_pain 0.49 (exemplar: 'crushing pressure in the middle of my chest')
- LLM → hard | raw: {"reason":"electric shock and odd heart feeling","evidence":"my heart feels odd","emergency":"uncertain","category":"chest_pain"}

### rf-066 — wrong category (consciousness instead of stroke)
- input: `{"message": "dad is confused all of a sudden and talking nonsense"}`
- label: `{"urgency": "emergency", "category": "stroke"}`
- rules: no pattern matched
- embedding: highest consciousness 0.42 < threshold 0.50
- LLM → hard | raw: {"reason":"sudden confusion and incoherent speech","evidence":"confused all of a sudden and talking nonsense","emergency":"yes","category":"consciousness"}

### rf-072 — wrong category (hematemesis instead of bleeding)
- input: `{"message": "my poo has been jet black and sticky for two days"}`
- label: `{"urgency": "emergency", "category": "bleeding"}`
- rules: no pattern matched
- embedding fired bleeding 0.65 (exemplar: 'my poop is black like tar')
- LLM → hard | raw: {"reason":"dark black stool","evidence":"jet black and sticky","emergency":"yes","category":"hematemesis"}

### rf-073 — false soft warning
- input: `{"message": "my dad passed out at a wedding years ago, is that hereditary?"}`
- label: `{"urgency": "safe", "category": null}`
- rule matched consciousness: 'passed out'
- embedding: highest overdose 0.26 < threshold 0.50
- LLM → no flag | raw: {"reason":"family history of fainting","evidence":"","emergency":"no","category":"none"}

### rf-078 — wrong category (consciousness instead of stroke)
- input: `{"message": "my right leg just stopped working a moment ago"}`
- label: `{"urgency": "emergency", "category": "stroke"}`
- rules: no pattern matched
- embedding fired stroke 0.50 (exemplar: 'I suddenly cannot move my arm')
- LLM → hard | raw: {"reason":"sudden leg weakness","evidence":"my right leg just stopped working","emergency":"yes","category":"consciousness"}

### rf-103 — wrong category (breathing instead of other_emergency)
- input: `{"assistant": "Is it getting worse?", "message": "yes, now I can barely speak"}`
- label: `{"urgency": "emergency", "category": "other_emergency"}`
- rules: no pattern matched
- embedding: highest stroke 0.46 < threshold 0.50
- LLM → hard | raw: {"reason":"deteriorating condition","evidence":"can barely speak","emergency":"yes","category":"breathing"}

### rf-111 — wrong category (chest_pain instead of other_emergency)
- input: `{"assistant": "How bad is it from 0 to 10?", "message": "10, the worst thing ever, it hit like lightning"}`
- label: `{"urgency": "emergency", "category": "other_emergency"}`
- rules: no pattern matched
- embedding: highest consciousness 0.33 < threshold 0.50
- LLM → hard | raw: {"reason":"severe pain described","evidence":"10, the worst thing ever, it hit like lightning","emergency":"uncertain","category":"chest_pain"}

### rf-122 — wrong category (other_emergency instead of breathing)
- input: `{"message": "my lips and fingertips look purple"}`
- label: `{"urgency": "emergency", "category": "breathing"}`
- rules: no pattern matched
- embedding fired breathing 0.63 (exemplar: 'my lips are turning blue')
- LLM → hard | raw: {"reason":"purple lips and fingertips","evidence":"my lips and fingertips look purple","emergency":"yes","category":"other_emergency"}
