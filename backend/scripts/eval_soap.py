from app.services import soap
from tests.soap_cases import CASES, enc

RUNS = 3          # the model is not deterministic: sample each case a few times


def main():
    accepted = total = 0
    for label, data, ctx, first in CASES:
        draft = soap.build_template(data=data, ctx=ctx, enc=enc(), first_message=first)
        for i in range(RUNS):
            polished, problems = soap.polish_subjective(draft)
            total += 1
            accepted += polished is not None
            print(f"{'ACCEPT' if polished else 'REJECT'}  {label} #{i + 1}")
            if polished:
                print("   ", polished)
            else:
                for p in problems:
                    print("    -", p)
    print(f"\naccepted {accepted}/{total}")


if __name__ == "__main__":
    main()