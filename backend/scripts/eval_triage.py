from app.services.triage import LEVEL_ORDER, assess
from tests.triage_cases import CASES


def main():
    under = over = 0
    print(f"{'case':44} {'expected':12} {'got':12} score")
    for label, data, age, chronic, fl, fc, expected in CASES:
        r = assess(data, age=age, chronic=chronic, flag_level=fl, flag_category=fc)
        d = LEVEL_ORDER[r.level] - LEVEL_ORDER[expected]
        mark = "UNDER" if d < 0 else "over" if d > 0 else "ok"
        under += d < 0
        over += d > 0
        print(f"{label:44} {expected:12} {r.level:12} {r.score:3d}  {mark}")
    print(f"\nunder-triage: {under}/{len(CASES)}   over-triage: {over}/{len(CASES)}")


if __name__ == "__main__":
    main()