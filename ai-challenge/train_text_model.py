"""이미지 없이 텍스트만으로 학습해서 submission.csv를 만든다.

GPU가 없거나 이미지를 못 쓰는 상황에서 쓸 수 있는 실제 동작하는 대안이다.
train.csv로 학습하고 dev.csv로 정직하게 검증한 뒤, 최종 모델은 train+dev로
다시 학습해 test.csv를 예측한다.

한계는 분명하다. 이 과제는 사진을 봐야 풀리는 문제이므로 텍스트만으로는
한계가 있다. 다만 "전부 d로 찍기(0.319)"보다는 확실히 낫고, VLM이 넘어야 할
하한선이 얼마인지 알려준다.

사용법
    python train_text_model.py --data-dir . --out submission.csv
"""

import argparse
import csv
import os
import re
import sys
from collections import Counter

import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from eval_dev import CHOICES, load_dev, top_answers

ANNOTATOR_COLS = ["answer1", "answer2", "answer3", "answer4", "answer5"]


# ---------------------------------------------------------------- 데이터 로드
def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def dev_majority(path):
    """dev.csv의 5명 답을 다수결로 합쳐 단일 라벨을 만든다 (동점은 알파벳 순)."""
    rows = read_csv(path)
    items = load_dev(path)
    out = []
    for row, it in zip(rows, items):
        if not it["votes"]:
            continue
        top = top_answers(it["votes"])
        r = dict(row)
        r["answer"] = min(top)
        out.append(r)
    return out


# ---------------------------------------------------------------- 특징 추출
def char_ngrams(s, n=2):
    s = re.sub(r"\s+", "", s)
    return {s[i:i + n] for i in range(max(0, len(s) - n + 1))}


def dense_features(question, options, idx):
    """선지 하나에 대한 수작업 특징. text_only_probe.py와 같은 계열."""
    opt = options[idx]
    lens = [len(o) for o in options]
    mean_len = sum(lens) / len(lens)
    q2, o2 = char_ngrams(question), char_ngrams(opt)
    overlap = len(q2 & o2) / (len(o2) + 1e-9)
    sims = []
    for j, other in enumerate(options):
        if j != idx:
            oj = char_ngrams(other)
            sims.append(len(o2 & oj) / (len(o2 | oj) + 1e-9))
    return [
        len(opt), len(opt) - mean_len, len(opt) / (max(lens) + 1e-9),
        1.0 if lens[idx] == max(lens) else 0.0,
        1.0 if lens[idx] == min(lens) else 0.0,
        float(bool(re.search(r"\d", opt))),
        float(bool(re.search(r"(없|아니|모르|알 수 없)", opt))),
        float(bool(re.search(r"(모두|전부|둘 다)", opt))),
        overlap, float(np.mean(sims)), float(np.max(sims)),
    ] + [1.0 if idx == k else 0.0 for k in range(4)]


def expand(rows):
    """문항 1개 -> 선지 4행. 텍스트와 수작업 특징, 라벨을 함께 낸다."""
    texts, dense, labels, item_ids = [], [], [], []
    for r in rows:
        q = str(r["question"])
        options = [str(r[c]) for c in CHOICES]
        gold = str(r.get("answer", "") or "").strip().lower()
        for k, ch in enumerate(CHOICES):
            texts.append(f"{q} [SEP] {options[k]}")
            dense.append(dense_features(q, options, k))
            labels.append(1 if ch == gold else 0)
            item_ids.append(r["id"])
    return texts, np.array(dense, float), np.array(labels), item_ids


def argmax_per_item(prob, n_items):
    """4행씩 묶어 확률이 가장 높은 선지를 고른다."""
    return [CHOICES[int(np.argmax(prob[i * 4:(i + 1) * 4]))] for i in range(n_items)]


# ---------------------------------------------------------------- 채점
def score(items, preds):
    hard = soft = vqa = 0.0
    for it, p in zip(items, preds):
        hard += 1.0 if p in top_answers(it["votes"]) else 0.0
        soft += it["votes"][p] / it["n_votes"]
        vqa += min(it["votes"][p] / 3.0, 1.0)
    n = len(items)
    return hard / n, soft / n, vqa / n


# ---------------------------------------------------------------- 모델
# dev로 훑어본 결과 word 1-2와 char_wb 2-4를 함께 쓰고 C=8일 때가 가장 좋았다.
VECTORIZERS = [
    dict(analyzer="word", ngram_range=(1, 2), min_df=2),
    dict(analyzer="char_wb", ngram_range=(2, 4), min_df=3),
]
C_REG = 8.0


def fit_predict(train_rows, target_rows, seed=42):
    tr_texts, tr_dense, tr_y, _ = expand(train_rows)
    te_texts, te_dense, _, _ = expand(target_rows)

    tr_blocks, te_blocks = [], []
    for kw in VECTORIZERS:
        vec = TfidfVectorizer(sublinear_tf=True, max_features=300000, **kw)
        tr_blocks.append(vec.fit_transform(tr_texts))
        te_blocks.append(vec.transform(te_texts))

    sc = StandardScaler()
    tr_blocks.append(sparse.csr_matrix(sc.fit_transform(tr_dense)))
    te_blocks.append(sparse.csr_matrix(sc.transform(te_dense)))

    Xtr = sparse.hstack(tr_blocks).tocsr()
    Xte = sparse.hstack(te_blocks).tocsr()

    clf = LogisticRegression(max_iter=4000, C=C_REG, random_state=seed)
    clf.fit(Xtr, tr_y)
    prob = clf.predict_proba(Xte)[:, 1]
    return prob, Xtr.shape


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=".")
    ap.add_argument("--train", default="train.csv")
    ap.add_argument("--dev", default="dev.csv")
    ap.add_argument("--test", default="test.csv")
    ap.add_argument("--sample", default="sample_submission.csv")
    ap.add_argument("--out", default="submission.csv")
    a = ap.parse_args()
    P = lambda n: os.path.join(a.data_dir, n)

    train_rows = read_csv(P(a.train))
    dev_rows = dev_majority(P(a.dev))
    dev_items = [it for it in load_dev(P(a.dev)) if it["votes"]]
    test_rows = read_csv(P(a.test))
    sample = read_csv(P(a.sample))
    print(f"train {len(train_rows)}  dev {len(dev_rows)}  test {len(test_rows)}")

    # --- 1단계: train으로만 학습해서 dev로 정직하게 검증 ---
    print("\n[1] train으로 학습 -> dev로 검증 (dev는 학습에 쓰지 않음)")
    prob, shape = fit_predict(train_rows, dev_rows)
    print(f"    학습 행렬: {shape}")
    dev_preds = argmax_per_item(prob, len(dev_rows))
    h, s, v = score(dev_items, dev_preds)
    print(f"    dev  hard {h:.4f}   soft {s:.4f}   vqa {v:.4f}")
    print(f"    예측 분포 {dict(sorted(Counter(dev_preds).items()))}")

    for c in CHOICES:
        bh, bs, bv = score(dev_items, [c] * len(dev_items))
        print(f"    (기준선 전부 '{c}': hard {bh:.4f}  soft {bs:.4f}  vqa {bv:.4f})")

    # --- 2단계: train+dev로 다시 학습해서 test 예측 ---
    print("\n[2] train+dev로 재학습 -> test 예측")
    full = train_rows + dev_rows
    prob, shape = fit_predict(full, test_rows)
    print(f"    학습 행렬: {shape}")
    test_preds = argmax_per_item(prob, len(test_rows))
    print(f"    예측 분포 {dict(sorted(Counter(test_preds).items()))}")

    # --- 제출 파일: sample_submission의 id 순서를 그대로 따른다 ---
    pred_map = dict(zip([r["id"] for r in test_rows], test_preds))
    missing = [r["id"] for r in sample if r["id"] not in pred_map]
    assert not missing, f"test.csv에 없는 id {len(missing)}건: {missing[:5]}"

    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "answer"])
        w.writeheader()
        for r in sample:
            w.writerow({"id": r["id"], "answer": pred_map[r["id"]]})
    print(f"\n저장 완료: {a.out}  ({len(sample)}행)")


if __name__ == "__main__":
    main()
