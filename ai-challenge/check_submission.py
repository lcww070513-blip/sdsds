"""제출 파일 점검 및 복구 (표준 라이브러리만 사용).

캐글의 "Submission contains null values" 는 answer 칸이 비어 있다는 뜻이다.
이 스크립트는 어디가 왜 비었는지 정확히 찍어주고, 필요하면 고쳐서 다시 쓴다.

사용법
    # 1) 점검만
    python check_submission.py sample_submission.csv submission.csv

    # 2) sample_submission 순서에 맞춰 복구 (빈 칸은 --fill 값으로 채움)
    python check_submission.py sample_submission.csv submission.csv --fix fixed.csv
    python check_submission.py sample_submission.csv submission.csv --fix fixed.csv --fill b
"""

import argparse
import csv
import os
import re
import sys
from collections import Counter

CHOICES = ("a", "b", "c", "d")


def read_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise SystemExit(f"[오류] {path} 가 비어 있습니다.")
        return reader.fieldnames, list(reader)


def norm_id(x):
    """id 표기 차이를 흡수: 공백/대소문자/확장자/앞자리 0 무시."""
    x = str(x).strip().lower()
    x = os.path.basename(x)
    x = re.sub(r"\.(jpg|jpeg|png|bmp|webp)$", "", x)
    m = re.search(r"(\d+)$", x)
    return f"{re.sub(r'[0-9]+$', '', x)}{int(m.group(1))}" if m else x


def get_answer(row):
    return (row.get("answer") or "").strip().lower()


def check(sample_path, sub_path):
    _, sample = read_rows(sample_path)
    fields, sub = read_rows(sub_path)

    print(f"sample_submission : {len(sample)}행")
    print(f"submission        : {len(sub)}행  (컬럼: {fields})")
    problems = []

    if "id" not in fields or "answer" not in fields:
        problems.append(f"컬럼 이름이 'id','answer' 가 아닙니다: {fields}")
        print("\n[치명] " + problems[-1])
        return problems, sample, sub

    # --- 1. 빈 값 / 잘못된 값 ---
    empty = [r["id"] for r in sub if not get_answer(r)]
    invalid = [(r["id"], get_answer(r)) for r in sub
               if get_answer(r) and get_answer(r) not in CHOICES]

    print(f"\n빈 answer        : {len(empty)}")
    if empty:
        print(f"  예: {empty[:5]}")
        if len(empty) == len(sub):
            print("  -> 전부 비어 있습니다. 추론 결과가 반영되지 않은 파일입니다")
            print("     (sample_submission.csv 를 그대로 제출한 경우가 가장 흔합니다).")
        problems.append(f"빈 answer {len(empty)}건")

    print(f"a/b/c/d 아닌 값  : {len(invalid)}")
    if invalid:
        print(f"  예: {invalid[:5]}")
        problems.append(f"잘못된 값 {len(invalid)}건")

    # --- 2. id 정합성 ---
    sample_ids = [r["id"] for r in sample]
    sub_ids = [r["id"] for r in sub]

    dup = [i for i, n in Counter(sub_ids).items() if n > 1]
    if dup:
        print(f"\n중복 id          : {len(dup)}  예: {dup[:5]}")
        problems.append(f"중복 id {len(dup)}건")

    missing = [i for i in sample_ids if i not in set(sub_ids)]
    extra = [i for i in sub_ids if i not in set(sample_ids)]
    print(f"\n누락 id          : {len(missing)}")
    if missing:
        print(f"  예: {missing[:5]}")
        problems.append(f"누락 id {len(missing)}건")
    print(f"불필요한 id      : {len(extra)}")
    if extra:
        print(f"  예: {extra[:5]}")
        problems.append(f"불필요한 id {len(extra)}건")

    # id 표기법 자체가 다른 경우를 따로 짚어준다 (map() 결과가 전부 NaN이 되는 흔한 원인)
    if missing and extra:
        n_sample = {norm_id(i) for i in sample_ids}
        n_sub = {norm_id(i) for i in sub_ids}
        if len(n_sample & n_sub) > len(set(sample_ids) & set(sub_ids)):
            print("\n  -> id 표기법만 다르고 내용은 같습니다"
                  f" (정규화 후 {len(n_sample & n_sub)}건 일치).")
            print("     예:", f"sample={sample_ids[0]!r}  submission={sub_ids[0]!r}")
            print("     --fix 로 sample_submission 표기에 맞춰 다시 쓸 수 있습니다.")

    dist = Counter(get_answer(r) for r in sub)
    print(f"\n답 분포          : { {k: v for k, v in sorted(dist.items())} }")

    print("\n" + ("문제 없음. 그대로 제출 가능합니다."
                  if not problems else "문제 요약: " + ", ".join(problems)))
    return problems, sample, sub


def fix(sample, sub, out_path, fill):
    """sample_submission의 id와 순서를 기준으로 다시 쓴다."""
    by_id, by_norm = {}, {}
    for r in sub:
        a = get_answer(r)
        if a in CHOICES:
            by_id[r["id"]] = a
            by_norm.setdefault(norm_id(r["id"]), a)

    filled = matched = 0
    out = []
    for r in sample:
        sid = r["id"]
        a = by_id.get(sid) or by_norm.get(norm_id(sid))
        if a:
            matched += 1
        else:
            a = fill
            filled += 1
        out.append({"id": sid, "answer": a})

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "answer"])
        w.writeheader()
        w.writerows(out)

    print(f"\n복구 저장: {out_path}")
    print(f"  예측에서 채운 행 : {matched}")
    print(f"  '{fill}' 로 채운 행: {filled}")
    if filled == len(sample):
        print("  !! 전부 기본값입니다. 예측 파일이 비었거나 id가 전혀 맞지 않습니다.")
    dist = Counter(r["answer"] for r in out)
    print(f"  답 분포          : { {k: v for k, v in sorted(dist.items())} }")


def main():
    ap = argparse.ArgumentParser(description="제출 파일 점검 및 복구")
    ap.add_argument("sample", help="sample_submission.csv")
    ap.add_argument("submission", help="점검할 제출 파일")
    ap.add_argument("--fix", metavar="OUT", help="복구본을 쓸 경로")
    ap.add_argument("--fill", default="d", choices=list(CHOICES),
                    help="빈 칸을 채울 값 (기본 d — dev 기준 단일 선택 중 최고)")
    args = ap.parse_args()

    problems, sample, sub = check(args.sample, args.submission)
    if args.fix:
        fix(sample, sub, args.fix, args.fill)
    return 1 if problems and not args.fix else 0


if __name__ == "__main__":
    sys.exit(main())
