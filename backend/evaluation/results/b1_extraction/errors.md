# Failed cases (traced automatically)

## Fact extraction (7)

### ex-019 — extra symptom 'right side, just above the hip'
- input: `{"assistant": "Where exactly do you feel it?", "message": "mostly the right side, just above the hip", "current": {"chief_complaint": "abdominal pain", "symptoms": [{"name": "abdominal pain"}], "associated_symptoms": [], "pertinent_negatives": [], "current_medications": []}}`
- label: `{"done": true, "symptoms": [{"name": ["abdom", "stomach", "belly", "pain"], "location": ["right", "hip"]}], "negatives": [], "medications": [], "wants_to_stop": false}`
- raw: ['{"present":["right side, just above the hip"],"denied":[]}', '{"details":[{"about":"abdominal pain","duration":null,"severity":null,"location":"right side, just above the hip","modifiers":null}],"medications":[],"allergies":[],"wants_to_stop":false}']

### ex-029 — missing medication ['hydrocortisone']
- input: `{"assistant": "Are you taking any medicines at the moment?", "message": "I used a hydrocortisone cream twice", "current": {"chief_complaint": "rash", "symptoms": [{"name": "rash"}], "associated_symptoms": [], "pertinent_negatives": [], "current_medications": []}}`
- label: `{"done": true, "symptoms": [], "negatives": [], "medications": [["hydrocortisone"]], "wants_to_stop": false}`
- raw: ['{"present":[],"denied":[]}', '{"details":[{"about":"rash","duration":null,"severity":null,"location":null,"modifiers":null}],"medications":[],"allergies":[],"wants_to_stop":false}']

### ex-030 — missing medication ['pill', 'contracept', 'birth control']
- input: `{"assistant": "Are you taking any medicines at the moment?", "message": "not for this, but I'm on the pill", "current": {"chief_complaint": "nausea", "symptoms": [{"name": "nausea"}], "associated_symptoms": [], "pertinent_negatives": [], "current_medications": []}}`
- label: `{"done": true, "symptoms": [], "negatives": [], "medications": [["pill", "contracept", "birth control"]], "wants_to_stop": false}`
- raw: ['{"present": [], "denied": []}', '{"details":[{"about":"nausea","duration":null,"severity":null,"location":null,"modifiers":null}],"medications":[],"allergies":[],"wants_to_stop":false}']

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
