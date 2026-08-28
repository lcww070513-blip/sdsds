"""이미지 없이 텍스트만으로 정답을 얼마나 맞힐 수 있는지 측정한다.

목적은 점수 자체가 아니라 두 가지를 알아내는 것이다.
  1) 문항 텍스트에 이미지와 무관한 '누출(leak)'이 있는가
     (정답 선지가 유독 길다든지, 특정 위치에 몰린다든지)
  2) VLM이 넘어야 할 진짜 하한선은 얼마인가
     전부 'd'로 찍으면 hard 0.319다. 텍스트만으로 그보다 잘 나온다면,
     VLM이 그 수준이라는 건 이미지를 전혀 못 보고 있다는 뜻이다.

dev.csv만 있으면 되고 GPU도 이미지도 필요 없다. 5-fold 교차검증으로 측정한다.

사용법
    python text_only_probe.py dev.csv
"""

import re
import sys
from collections import Counter

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from eval_dev import ANNOTATOR_COLS, CHOICES, load_dev, top_answers

import csv


def load_text(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def char_ngrams(s, n=2):
    s = re.sub(r"\s+", "", s)
    return {s[i:i + n] for i in range(max(0, len(s) - n + 1))}


def option_features(question, options, idx):
    """문항 하나의 선지 idx에 대한 특징 벡터."""
    opt = options[idx]
    lens = [len(o) for o in options]
    mean_len = sum(lens) / len(lens)
    q2 = char_ngrams(question)
    o2 = char_ngrams(opt)
    overlap = len(q2 & o2) / (len(o2) + 1e-9)

    # 다른 선지와 얼마나 비슷한가 (혼자 튀는 선지인지)
    sims = []
    for j, other in enumerate(options):
        if j == idx:
            continue
        oj = char_ngrams(other)
        sims.append(len(o2 & oj) / (len(o2 | oj) + 1e-9))

    return [
        len(opt),
        len(opt) - mean_len,
        len(opt) / (max(lens) + 1e-9),
        1.0 if lens[idx] == max(lens) else 0.0,
        1.0 if lens[idx] == min(lens) else 0.0,
        float(bool(re.search(r"\d", opt))),
        float(bool(re.search(r"(없|아니|모르|알 수 없)", opt))),
        float(bool(re.search(r"(모두|전부|둘 다)", opt))),
        overlap,
        float(np.mean(sims)),
        float(np.max(sims)),
    ] + [1.0 if idx == k else 0.0 for k in range(4)]   # 위치(a/b/c/d) one-hot


def build_matrix(rows, items):
    X, y, groups = [], [], []
    for gi, (row, it) in enumerate(zip(rows, items)):
        if not it["votes"]:
            continue
        question = str(row["question"])
        options = [str(row[c]) for c in CHOICES]
        best = top_answers(it["votes"])
        for k, ch in enumerate(CHOICES):
            X.append(option_features(question, options, k))
            y.append(1 if ch in best else 0)
            groups.append(gi)
    return np.array(X, dtype=float), np.array(y), np.array(groups)


def score(items_by_group, preds_by_group):
    hard = soft = vqa = 0.0
    n = len(items_by_group)
    for it, p in zip(items_by_group, preds_by_group):
        hard += 1.0 if p in top_answers(it["votes"]) else 0.0
        soft += it["votes"][p] / it["n_votes"]
        vqa += min(it["votes"][p] / 3.0, 1.0)
    return hard / n, soft / n, vqa / n


def main(dev_path):
    rows = load_text(dev_path)
    items = load_dev(dev_path)
    assert len(rows) == len(items)

    labeled = [(r, it) for r, it in zip(rows, items) if it["votes"]]
    X, y, groups = build_matrix(rows, items)
    n_items = len(labeled)
    print(f"라벨 있는 문항: {n_items}  |  특징 벡터: {X.shape}")

    # 문항 단위로 나눠야 한다 (같은 문항의 4개 선지가 train/test에 갈리면 안 됨)
    gkf = GroupKFold(n_splits=5)
    preds = [None] * n_items
    gid_to_pos = {g: i for i, g in enumerate(sorted(set(groups)))}

    for fold, (tr, te) in enumerate(gkf.split(X, y, groups), start=1):
        clf = LogisticRegression(max_iter=2000, C=1.0)
        clf.fit(X[tr], y[tr])
        prob = clf.predict_proba(X[te])[:, 1]
        # 문항별로 4개 선지 중 확률 최대인 것을 고른다
        by_item = {}
        for p, g, feat_i in zip(prob, groups[te], te):
            by_item.setdefault(g, []).append((p, feat_i))
        for g, lst in by_item.items():
            lst.sort(key=lambda t: t[1])          # 원래 a,b,c,d 순서 복원
            k = int(np.argmax([p for p, _ in lst]))
            preds[gid_to_pos[g]] = CHOICES[k]
        print(f"  fold {fold}: train {len(tr)//4}문항 / test {len(te)//4}문항")

    items_only = [it for _, it in labeled]
    h, s, v = score(items_only, preds)

    print("\n=== 5-fold 교차검증 결과 (이미지 없이 텍스트만) ===")
    print(f"  hard {h:.4f}   soft {s:.4f}   vqa {v:.4f}")
    print(f"  예측 분포: {dict(sorted(Counter(preds).items()))}")

    # 비교 기준선
    print("\n=== 기준선 ===")
    for c in CHOICES:
        bh, bs, bv = score(items_only, [c] * n_items)
        print(f"  전부 '{c}'   hard {bh:.4f}   soft {bs:.4f}   vqa {bv:.4f}")
    rng = np.random.default_rng(0)
    rh = rs = rv = 0.0
    T = 20
    for _ in range(T):
        rp = [CHOICES[i] for i in rng.integers(0, 4, n_items)]
        a, b, c_ = score(items_only, rp)
        rh += a; rs += b; rv += c_
    print(f"  랜덤(20회)  hard {rh/T:.4f}   soft {rs/T:.4f}   vqa {rv/T:.4f}")

    # 어떤 특징이 실제로 쓰였는지
    clf = LogisticRegression(max_iter=2000).fit(X, y)
    names = ["선지길이", "길이-평균", "길이/최대", "가장 긺", "가장 짧음",
             "숫자포함", "'없다'류", "'모두'류", "질문겹침", "타선지평균유사", "타선지최대유사",
             "위치a", "위치b", "위치c", "위치d"]
    print("\n=== 특징 가중치 (절댓값 큰 순) ===")
    for nm, w in sorted(zip(names, clf.coef_[0]), key=lambda t: -abs(t[1]))[:8]:
        print(f"  {nm:14s} {w:+.4f}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    main(sys.argv[1])
