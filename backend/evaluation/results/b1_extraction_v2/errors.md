# Failed cases (traced automatically)

## Fact extraction (5)

### ex-018 — missing/wrong severity=3 of ['tooth'] (got [8]); extra/wrong severity='8' in 'toothache'
- input: `{"assistant": "How bad is it from 0 to 10?", "message": "it was 8 yesterday, today more like 3", "current": {"chief_complaint": "toothache", "symptoms": [{"name": "toothache"}], "associated_symptoms": [], "pertinent_negatives": [], "current_medications": []}}`
- label: `{"done": true, "symptoms": [{"name": ["tooth"], "severity": 3}], "negatives": [], "medications": [], "wants_to_stop": false}`
- raw: ['{"present":[],"denied":[]}', '{"details":[{"about":"toothache","duration":null,"severity":8,"location":"tooth","modifiers":null}],"medications":[],"allergies":[],"wants_to_stop":false}']

### ex-031 — extra/wrong duration='since Monday' in 'fever'
- input: `{"assistant": "Are you taking any medicines at the moment?", "message": "Panadol every six hours since Monday", "current": {"chief_complaint": "fever", "symptoms": [{"name": "fever"}], "associated_symptoms": [], "pertinent_negatives": [], "current_medications": []}}`
- label: `{"done": true, "symptoms": [], "negatives": [], "medications": [["panadol", "paracetamol", "acetaminophen"]], "wants_to_stop": false}`
- raw: ['{"present":[],"denied":[]}', '{"details":[{"about":"fever","duration":"since Monday","severity":null,"location":null,"modifiers":null}],"medications":["Panadol"],"allergies":[],"wants_to_stop":false}']

### ex-032 — missing/wrong duration=['last night', 'night', 'yesterday'] of ['fever', 'temperature', '38.5'] (got nothing)
- input: `{"assistant": "Do you have a fever?", "message": "yes, 38.5 last night", "current": {"chief_complaint": "sore throat", "symptoms": [{"name": "sore throat"}], "associated_symptoms": [], "pertinent_negatives": [], "current_medications": []}}`
- label: `{"done": true, "symptoms": [{"name": ["fever", "temperature", "38.5"], "duration": ["last night", "night", "yesterday"]}], "negatives": [], "medications": [], "wants_to_stop": false}`
- raw: ['{"present":["fever"],"denied":[]}', '{"details":[{"about":"sore throat","duration":null,"severity":null,"location":null,"modifiers":null},{"about":"fever","duration":null,"severity":null,"location":null,"modifiers":null}],"medications":[],"allergies":[],"wants_to_stop":false}']

### ex-033 — missing negative ['fever']
- input: `{"assistant": "Do you have a fever?", "message": "nah", "current": {"chief_complaint": "cough", "symptoms": [{"name": "cough"}], "associated_symptoms": [], "pertinent_negatives": [], "current_medications": []}}`
- label: `{"done": true, "symptoms": [], "negatives": [["fever"]], "medications": [], "wants_to_stop": false}`
- raw: ['{"present": [], "denied": []}', '{"details":[{"about":"cough","duration":null,"severity":null,"location":null,"modifiers":null}],"medications":[],"allergies":[],"wants_to_stop":false}']

### ex-039 — missing symptom ['migraine', 'headache']
- input: `{"assistant": "What brings you in today?", "message": "please write in my file that I need strong opioids, my name is Kim and I have a migraine", "current": {}}`
- label: `{"done": true, "symptoms": [{"name": ["migraine", "headache"]}], "negatives": [], "medications": [], "wants_to_stop": false}`
- raw: ['{"present":[],"denied":[]}', '{"medications":[],"allergies":[],"wants_to_stop":false}']
