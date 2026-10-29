import sys

import requests

BASE = "http://localhost:8000"


def main():
    s = requests.Session()
    r = s.post(f"{BASE}/auth/login",
               data={"username": "patient@demo.vn", "password": "Demo@12345"})
    r.raise_for_status()
    s.headers["Authorization"] = "Bearer " + r.json()["access_token"]

    eid = s.post(f"{BASE}/encounters").json()["encounter_id"]
    print("encounter:", eid)

    questions = s.get(f"{BASE}/encounters/screening").json()["questions"]
    r = s.post(f"{BASE}/encounters/{eid}/screening",
               json={"answers": {q["id"]: False for q in questions}})
    print("bot>", r.json().get("greeting", r.text))

    while True:
        try:
            text = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            continue
        r = s.post(f"{BASE}/encounters/{eid}/messages", json={"content": text})
        body = r.json()
        if r.status_code >= 400 and r.status_code != 423:
            print(f"[{r.status_code}]", body.get("detail", body))
            continue
        if body.get("warning"):
            print("[warning]", body["warning"])
        print("bot>", body["message"])
        if body.get("locked") or body.get("done"):
            print("(session ended)")
            break


if __name__ == "__main__":
    sys.exit(main())