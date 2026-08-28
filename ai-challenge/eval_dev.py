"""dev.csv 채점 스크립트 (표준 라이브러리만 사용).

dev.csv는 문항마다 어노테이터 5명의 답(answer1~answer5)을 가지고 있고,
이들이 서로 일치하지 않는 경우가 대부분이다. 따라서 "정답 1개"를 가정한
단일 정확도만 보면 로컬 점수와 리더보드 점수가 어긋나기 쉽다.
이 스크립트는 가능한 채점 방식 세 가지를 한 번에 보여준다.

사용법
    python eval_dev.py dev.csv                 # dev 어노테이션 구조만 요약
    python eval_dev.py dev.csv preds.csv       # 예측(id,answer) 채점
"""

import csv
import sys
from collections import Counter

CHOICES = ("a", "b", "c", "d")
ANNOTATOR_COLS = ("answer1", "answer2", "answer3", "answer4", "answer5")


def load_dev(path):
    """dev.csv -> [{id, votes: Counter, n_votes: int}] 형태로 로드."""
    items = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            votes = Counter(
                v for c in ANNOTATOR_COLS
                for v in [(row.get(c) or "").strip().lower()]
                if v in CHOICES
            )
            items.append({"id": row["id"], "votes": votes, "n_votes": sum(votes.values())})
    return items


def load_preds(path):
    """예측 csv(id,answer) -> {id: answer}."""
    preds = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            preds[row["id"]] = (row.get("answer") or "").strip().lower()
    return preds


def top_answers(votes):
    """최다 득표 답 집합(동점이면 여러 개)."""
    if not votes:
        return set()
    best = max(votes.values())
    return {a for a, n in votes.items() if n == best}


def summarize(items):
    """예측 없이 dev 어노테이션 구조만 요약."""
    agree = Counter()
    tied = 0
    majority_dist = Counter()
    for it in items:
        if not it["votes"]:
            agree["no_label"] += 1
            continue
        top = top_answers(it["votes"])
        agree[max(it["votes"].values())] += 1
        if len(top) > 1:
            tied += 1
        else:
            majority_dist[next(iter(top))] += 1

    n = len(items)
    print(f"dev 문항 수: {n}")
    print("\n최다 득표 수 분포 (5명 중 몇 명이 같은 답을 골랐는가)")
    for k in sorted(k for k in agree if isinstance(k, int)):
        print(f"  {k}표: {agree[k]:5d}  ({agree[k]/n:6.1%})")
    if agree.get("no_label"):
        print(f"  라벨 없음: {agree['no_label']}")
    print(f"\n최다 득표가 동점인 문항: {tied} ({tied/n:.1%})")
    print("\n다수결 정답 분포 (동점 제외)")
    for c in CHOICES:
        print(f"  {c}: {majority_dist[c]:5d}")

    # 채점 방식별 상한/기준선
    best_soft = sum(max(it["votes"].values()) / it["n_votes"]
                    for it in items if it["votes"]) / n
    print("\n기준선")
    print(f"  무작위 추측 hard 정확도 기대값 : {1/len(CHOICES):.4f}")
    for c in CHOICES:
        hard = sum(1 for it in items if c in top_answers(it["votes"])) / n
        soft = sum(it["votes"][c] / it["n_votes"] for it in items if it["votes"]) / n
        print(f"  전부 '{c}'로 찍었을 때        : hard {hard:.4f} / soft {soft:.4f}")
    print(f"  soft 점수의 이론적 최대값      : {best_soft:.4f}")


def score(items, preds):
    """예측을 세 가지 방식으로 채점."""
    hard = hard_strict = soft = vqa = 0.0
    n_strict = 0
    missing = []
    invalid = []
    pred_dist = Counter()

    for it in items:
        p = preds.get(it["id"])
        if p is None:
            missing.append(it["id"])
            continue
        if p not in CHOICES:
            invalid.append(it["id"])
        pred_dist[p] += 1

        if not it["votes"]:
            continue
        top = top_answers(it["votes"])
        if p in top:
            hard += 1
            if len(top) == 1:
                hard_strict += 1
        if len(top) == 1:
            n_strict += 1
        matches = it["votes"][p]
        soft += matches / it["n_votes"]
        vqa += min(matches / 3.0, 1.0)

    n = len(items)
    print(f"채점 문항 수: {n}")
    if missing:
        print(f"  !! 예측 누락: {len(missing)}건 (예: {missing[:5]})")
    if invalid:
        print(f"  !! a/b/c/d 아닌 값: {len(invalid)}건 (예: {invalid[:5]})")

    print("\n점수")
    print(f"  hard  (다수결 일치, 동점 허용) : {hard/n:.4f}")
    if n_strict:
        print(f"  hard  (동점 문항 제외)         : {hard_strict/n_strict:.4f}  (n={n_strict})")
    print(f"  soft  (동의한 어노테이터 비율)  : {soft/n:.4f}")
    print(f"  vqa   (min(일치수/3, 1))       : {vqa/n:.4f}")

    print("\n예측 분포 (한쪽으로 쏠리면 프롬프트/학습 편향 의심)")
    total = sum(pred_dist.values()) or 1
    for c in CHOICES:
        print(f"  {c}: {pred_dist[c]:5d}  ({pred_dist[c]/total:6.1%})")
    other = total - sum(pred_dist[c] for c in CHOICES)
    if other:
        print(f"  기타: {other}")


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    items = load_dev(argv[1])
    if len(argv) >= 3:
        score(items, load_preds(argv[2]))
    else:
        summarize(items)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
