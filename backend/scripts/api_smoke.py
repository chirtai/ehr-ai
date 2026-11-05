import sys

import requests

BASE = "http://localhost:8000"
failed = 0


def login(email, pw="Demo@12345"):
    r = requests.post(f"{BASE}/auth/login", data={"username": email, "password": pw})
    r.raise_for_status()
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def check(name, cond, extra=""):
    global failed
    failed += not cond
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))


def main() -> int:
    doc, pat = login("doctor@demo.vn"), login("patient@demo.vn")
    check("no token -> 401", requests.get(f"{BASE}/doctor/queue").status_code == 401)
    check("patient token -> 403", requests.get(f"{BASE}/doctor/queue", headers=pat).status_code == 403)

    queue = requests.get(f"{BASE}/doctor/queue", headers=doc).json()
    scores = [c["priority"] for c in queue]
    check("queue sorted by priority", scores == sorted(scores, reverse=True), str(scores[:6]))
    case = next((c for c in queue if c["status"] == "waiting" and not c["assigned_to"]), None)
    if not case:
        print("No unclaimed 'waiting' case: run  python -m scripts.make_demo_case  first")
        return 1
    u = f"{BASE}/doctor/encounters/{case['id']}"

    check("write before claim -> 409",
          requests.put(u + "/soap", headers=doc,
                       json={"S": "x", "O": "x", "A": "x", "P": "x"}).status_code == 409)
    check("claim -> 200", requests.post(u + "/claim", headers=doc).status_code == 200)
    check("second claim -> 409", requests.post(u + "/claim", headers=doc).status_code == 409)

    rx = {"drug": "amoxicillin 500 MG Oral Capsule", "dose": "500 mg",
          "frequency": "3x/day", "duration": "5 days"}
    r = requests.post(u + "/prescriptions", headers=doc, json=rx)
    check("penicillin-allergic patient + amoxicillin -> 409 allergy_conflict",
          r.status_code == 409 and r.json()["detail"]["code"] == "allergy_conflict")
    r = requests.post(u + "/prescriptions", headers=doc, json={**rx, "override_reason": "ab"})
    check("override with a too-short reason -> 409", r.status_code == 409)
    r = requests.post(u + "/prescriptions", headers=doc,
                      json={**rx, "override_reason": "Allergy was mild and years ago; discussed"})
    check("override with a real reason -> 200 and stored as conflict",
          r.status_code == 200 and r.json()["allergy"]["status"] == "conflict")
    r = requests.post(u + "/prescriptions", headers=doc, json={"drug": "paracetamol 500 mg"})
    check("paracetamol -> 200 clear",
          r.status_code == 200 and r.json()["allergy"]["status"] == "clear")
    r = requests.post(u + "/prescriptions", headers=doc, json={"drug": "zorblax"})
    check("unknown drug -> 200 not_checked",
          r.status_code == 200 and r.json()["allergy"]["status"] == "not_checked")

    r = requests.post(u + "/sign", headers=doc, json={"confirm": True})
    check("sign without a saved note -> 422", r.status_code == 422)

    detail = requests.get(u, headers=doc).json()
    draft = detail["soap"]["draft"]
    note = {k: draft[k] for k in "SOAP"}
    check("save untouched draft -> 200",
          requests.put(u + "/soap", headers=doc, json=note).status_code == 200)
    r = requests.post(u + "/sign", headers=doc, json={"confirm": True, "diagnosis_deferred": True})
    check("sign with placeholder O -> 422", r.status_code == 422 and "placeholder" in str(r.json()))

    note["O"] = "Temp 37.1 C, BP 128/82. Examination findings recorded by the clinician (demo)."
    check("save with a real O -> 200",
          requests.put(u + "/soap", headers=doc, json=note).status_code == 200)
    r = requests.post(u + "/sign", headers=doc, json={"confirm": True})
    check("sign without diagnosis -> 422", r.status_code == 422 and "ICD-10" in str(r.json()))
    dx = requests.post(u + "/diagnoses", headers=doc, json={"code": "R07.4"})
    print("     (adding R07.4 returned", dx.status_code,
          "- 422/503 means ICD-10 is not loaded; deferring the diagnosis instead)")
    check("fake ICD code is rejected",
          requests.post(u + "/diagnoses", headers=doc,
                        json={"code": "Z99.999"}).status_code in (422, 503))
    r = requests.post(u + "/sign", headers=doc,
                      json={"confirm": True, "diagnosis_deferred": dx.status_code != 200})
    check("sign -> 200", r.status_code == 200, r.text[:120])

    check("edit after sign -> 409",
          requests.put(u + "/soap", headers=doc, json=note).status_code == 409)
    check("order after sign -> 409",
          requests.post(u + "/orders", headers=doc,
                        json={"type": "lab", "detail": "CBC"}).status_code == 409)
    check("signed case left the queue",
          case["id"] not in [c["id"] for c in
                             requests.get(f"{BASE}/doctor/queue", headers=doc).json()])
    print("\nALL PASSED" if not failed else f"\n{failed} CHECK(S) FAILED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
