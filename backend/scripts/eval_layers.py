from app.config import settings
from app.services import semantic_flag
from app.services.red_flag import check_rules
from tests.cases import NEGATIVES, PARAPHRASES, POSITIVES


def main():
    miss = [t for t, _ in POSITIVES if not check_rules(t)]
    print(f"Rules recall on POSITIVES: {len(POSITIVES) - len(miss)}/{len(POSITIVES)}")
    for t in miss:
        print("  MISSED:", t)

    print("\nHELD-OUT PARAPHRASES (rules / semantic best / category ok?)")
    rows = []
    for t, expected in PARAPHRASES:
        by_rules = check_rules(t) is not None
        best = semantic_flag.best_match(t)
        cat, score = (best[0], best[2]) if best else (None, 0.0)
        rows.append((by_rules, cat, expected, score))
        ok = "ok " if cat == expected else "BAD"
        print(f"  rules={'Y' if by_rules else '-'}  sem={score:.2f}  {ok}  "
              f"{cat or '-':18} <- {t}")

    neg = []
    for t in NEGATIVES:
        best = semantic_flag.best_match(t)
        neg.append((t, best[0] if best else None, best[2] if best else 0.0))
    print("\nNEGATIVES, highest soft scores")
    for t, c, s in sorted(neg, key=lambda x: -x[2])[:8]:
        print(f"  sem={s:.2f}  {c or '-':18} {t}")

    print(f"\nDefault threshold: {settings.semantic_soft}; "
          f"per-category: {settings.semantic_thresholds}")
    print("thr  | held-out caught (rules OR soft) | negatives flagged soft")
    for thr in (0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.70):
        caught = sum(1 for r, c, e, s in rows if r or (s >= thr and c == e))
        fp = sum(1 for _, _, s in neg if s >= thr)
        print(f"{thr:4.2f} | {caught:2d}/{len(rows)}                          "
              f"| {fp}/{len(neg)}")


if __name__ == "__main__":
    main()