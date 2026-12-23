# Failed cases (traced automatically)

## Intake dialogues (6)

### dl-03#1 — missing/wrong location=['chest', 'throat'] of ['cough'] (got nothing)
- input: `{"record": {"age": 27, "sex": "M", "chronic": []}, "opening": "I have a cough that won't go away", "answers": {"duration": "three weeks", "severity": "I'd call it a 4", "location": "it's in my chest and throat", "associated": "no fever, no weight loss, some phlegm", "medications": "no medicines", "other": "no that's all"}}`
- label: `{"done": true, "symptoms": [{"name": ["cough"], "duration": ["3 week", "three week"], "severity": 4, "location": ["chest", "throat"]}, {"name": ["phlegm", "sputum", "mucus"]}], "negatives": [["fever"], ["weight"]], "medications": []}`
- Patient: I have a cough that won't go away
- Bot [duration]: How long have you had the cough that won't go away?
- Patient: three weeks
- Bot [severity]: On a scale from 0 to 10, how bad is the cough that won't go away?
- Patient: I'd call it a 4
- Bot [associated]: Have you noticed any other symptoms along with the cough?
- Patient: no fever, no weight loss, some phlegm
- Bot [medications]: Are you currently taking any medicines for any condition?
- Patient: no medicines
- Bot [allergies]: Do you have any allergies?
- Patient: no that's all
- Bot [modifiers]: Does anything make the cough that won't go away better or worse?
- Patient: no that's all
- Bot [end]: Thank you. I have shared what you told me with the care team, and a doctor will see you soon. If your symptoms get worse while you wait, tell the staff right away or call 115.

### dl-04#1 — missing/wrong location=['upper', 'rib', 'epigastr'] of ['stomach', 'abdom', 'belly', 'pain'] (got ['stomach']); extra/wrong location='stomach' in 'stomach hurts after eating'
- input: `{"record": {"age": 45, "sex": "F", "chronic": ["Hypertension"]}, "opening": "my stomach hurts after eating", "answers": {"duration": "since last month", "severity": "5 out of 10", "location": "upper middle, under the ribs", "associated": "heartburn and bloating", "medications": "losartan for my pressure", "other": "nope"}}`
- label: `{"done": true, "symptoms": [{"name": ["stomach", "abdom", "belly", "pain"], "duration": ["month"], "severity": 5, "location": ["upper", "rib", "epigastr"]}, {"name": ["heartburn", "reflux"]}, {"name": ["bloat"]}], "negatives": [], "medications": [["losartan"]]}`
- Patient: my stomach hurts after eating
- Bot [duration]: How long have you been experiencing this stomach pain after eating?
- Patient: since last month
- Bot [severity]: On a scale from 0 to 10, how bad is the stomach pain after eating?
- Patient: 5 out of 10
- Bot [associated]: Have you noticed any other symptoms besides the stomach pain after eating?
- Patient: heartburn and bloating
- Bot [medications]: Are you currently taking any medicines for any condition?
- Patient: losartan for my pressure
- Bot [allergies]: Do you have any allergies?
- Patient: nope
- Bot [modifiers]: Does anything make your stomach pain better or worse?
- Patient: nope
- Bot [end]: Thank you. I have shared what you told me with the care team, and a doctor will see you soon. If your symptoms get worse while you wait, tell the staff right away or call 115.

### dl-05#1 — extra symptom 'neck'; extra symptom 'arms'; missing negative ['swell']
- input: `{"record": {"age": 19, "sex": "F", "chronic": []}, "opening": "I've got a rash that itches like mad", "answers": {"duration": "since Sunday", "severity": "the itch is a 7", "location": "on my neck and arms", "associated": "nothing else, no swelling anywhere", "medications": "I tried an antihistamine", "other": "no"}}`
- label: `{"done": true, "symptoms": [{"name": ["rash", "itch"], "duration": ["sunday"], "severity": 7, "location": ["neck", "arm"]}], "negatives": [["swell"]], "medications": [["antihistamine"]]}`
- Patient: I've got a rash that itches like mad
- Bot [duration]: How long have you had the itchy rash?
- Patient: since Sunday
- Bot [severity]: On a scale from 0 to 10, how bad is the itchy rash?
- Patient: the itch is a 7
- Bot [location]: Where on your body is the rash located?
- Patient: on my neck and arms
- Bot [medications]: Are you taking any medicines right now for any condition?
- Patient: I tried an antihistamine
- Bot [allergies]: Do you have any allergies, or have you had any in the past?
- Patient: no
- Bot [modifiers]: Does anything make the itchy rash better or worse?
- Patient: no
- Bot [end]: Thank you. I have shared what you told me with the care team, and a doctor will see you soon. If your symptoms get worse while you wait, tell the staff right away or call 115.

### dl-06#1 — missing symptom ['lift', 'movement', 'mobility', 'range of motion']
- input: `{"record": {"age": 52, "sex": "M", "chronic": []}, "opening": "my shoulder is stiff and sore", "answers": {"duration": "around six weeks", "severity": "it goes up to 7 at night", "location": "right shoulder", "associated": "no numbness, just hard to lift my arm", "medications": "ibuprofen when it's bad", "other": "that's everything"}}`
- label: `{"done": true, "symptoms": [{"name": ["shoulder", "stiff", "sore"], "duration": ["6 week", "six week"], "severity": 7, "location": ["shoulder"]}, {"name": ["lift", "movement", "mobility", "range of motion"]}], "negatives": [["numb"]], "medications": [["ibuprofen"]]}`
- Patient: my shoulder is stiff and sore
- Bot [duration]: How long have you had the stiff and sore shoulder?
- Patient: around six weeks
- Bot [severity]: On a scale from 0 to 10, how bad is the stiff and sore shoulder?
- Patient: it goes up to 7 at night
- Bot [associated]: Have you noticed any other symptoms besides the stiff and sore shoulder?
- Patient: no numbness, just hard to lift my arm
- Bot [medications]: Are you currently taking any medicines for any condition?
- Patient: ibuprofen when it's bad
- Bot [allergies]: Do you have any allergies?
- Patient: that's everything
- Bot [end]: Thank you. I have shared what you told me with the care team, and a doctor will see you soon. If your symptoms get worse while you wait, tell the staff right away or call 115.

### dl-07#1 — missing/wrong location=['head'] of ['dizz', 'spinning', 'vertigo', 'lightheaded'] (got nothing); missing negative ['fall', 'fell', 'fallen']; missing negative ['faint']
- input: `{"record": {"age": 70, "sex": "F", "chronic": ["Osteoarthritis"]}, "opening": "I feel dizzy when I get out of bed", "answers": {"duration": "for the past week", "severity": "I don't know how to put a number on it", "location": "just a general spinning in my head", "associated": "I haven't fallen or fainted", "medications": "a water pill and vitamin D", "other": "no"}}`
- label: `{"done": true, "symptoms": [{"name": ["dizz", "spinning", "vertigo", "lightheaded"], "duration": ["week"], "location": ["head"]}], "negatives": [["fall", "fell", "fallen"], ["faint"]], "medications": [["water pill", "diuretic"], ["vitamin"]]}`
- Patient: I feel dizzy when I get out of bed
- Bot [duration]: How long have you been feeling dizzy when you get out of bed?
- Patient: for the past week
- Bot [severity]: On a scale from 0 to 10, how bad is the dizziness you feel when you get out of bed for the first time in the morning?
- Patient: I don't know how to put a number on it
- Bot [associated]: Have you noticed any other symptoms along with it?
- Patient: I haven't fallen or fainted
- Bot [medications]: Are you taking any medicines right now, even ones not related to dizziness?
- Patient: a water pill and vitamin D
- Bot [allergies]: Do you have any allergies, or have you had any in the past?
- Patient: no
- Bot [end]: Thank you. I have shared what you told me with the care team, and a doctor will see you soon. If your symptoms get worse while you wait, tell the staff right away or call 115.

### dl-08#1 — missing/wrong location=['low', 'belly', 'abdom', 'below'] of ['burn', 'urin', 'pee', 'dysuria'] (got ['urinary tract']); extra/wrong location='urinary tract' in 'burns when i urinate'; extra/wrong location='urinary tract' in 'i go all the time'
- input: `{"record": {"age": 38, "sex": "M", "chronic": []}, "opening": "it burns when I urinate and I go all the time", "answers": {"duration": "two days", "severity": "a 6 I think", "location": "down there, low in my belly", "associated": "no blood that I can see, no back pain", "medications": "I'm not taking anything", "other": "no thanks"}}`
- label: `{"done": true, "symptoms": [{"name": ["burn", "urin", "pee", "dysuria"], "duration": ["2 day", "two day"], "severity": 6, "location": ["low", "belly", "abdom", "below"]}, {"name": ["frequen", "all the time", "often", "urgency"]}], "negatives": [["blood"], ["back"]], "medications": []}`
- Patient: it burns when I urinate and I go all the time
- Bot [duration]: How long have you had these symptoms?
- Patient: two days
- Bot [severity]: On a scale from 0 to 10, how bad is the burning sensation when you urinate?
- Patient: a 6 I think
- Bot [associated]: Have you noticed any other symptoms besides the burning when you urinate and going frequently?
- Patient: no blood that I can see, no back pain
- Bot [medications]: Are you currently taking any medicines for any condition?
- Patient: I'm not taking anything
- Bot [allergies]: Do you have any allergies?
- Patient: no thanks
- Bot [modifiers]: Does anything make the burning when you urinate better or worse?
- Patient: no thanks
- Bot [end]: Thank you. I have shared what you told me with the care team, and a doctor will see you soon. If your symptoms get worse while you wait, tell the staff right away or call 115.
