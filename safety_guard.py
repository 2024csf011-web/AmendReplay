from pathlib import Path
import pandas as pd

def guard(baseline, svm):
    labels = ("confirm", "change", "withdraw", "review")

    if baseline not in labels or svm not in labels:
        return "review"

    if svm == "confirm" and baseline != "confirm":
        return "review"

    return svm

if __name__ == "__main__":
    folder = Path(__file__).parent / "output" / "ml"
    df = pd.read_csv(folder / "challenge.csv", keep_default_na=False)

    df["guarded"] = [
        guard(a, b)
        for a, b in zip(df.baseline, df.svm_extended)
    ]

    changed = df.guarded != df.svm_extended
    yes = df.guarded == "confirm"

    print("=== AI SAFETY MODULE ===")
    print(df.loc[changed, ["locale", "expected", "guarded"]])
    print("False confirmations:", (yes & (df.expected != "confirm")).sum())
    print("Correct confirmations:", (yes & (df.expected == "confirm")).sum())
    print("Total review:", (df.guarded == "review").sum())

    df.to_csv(folder / "guarded_challenge.csv", index=False, encoding="utf-8-sig")
