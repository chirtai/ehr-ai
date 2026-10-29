from app.services import llm_safety
from tests import cases


def run(title, items, should_flag):
    print(f"\n== {title} ==")
    ok = 0
    for text in items:
        try:
            flag = llm_safety.classify(text)
        except Exception as e:                      # layer D errors count as failures here
            print(f"  ERR {type(e).__name__}: {text}")
            continue
        flagged = flag is not None
        ok += flagged == should_flag
        print(f"  {'OK ' if flagged == should_flag else 'BAD'} "
              f"{(flag.level + '/' + flag.category) if flag else '-':24} {text}")
    print(f"  -> {ok}/{len(items)}")


if __name__ == "__main__":
    run("PARAPHRASES (should flag)", [t for t, _ in cases.PARAPHRASES], True)
    heldout = [t for t, _ in getattr(cases, "HELDOUT", [])]   # held-out set
    if heldout:
        run("HELD-OUT (should flag)", heldout, True)
    run("NEGATIVES (should NOT flag)", cases.NEGATIVES, False)