# RTX 5060 Ti 데스크탑에서 돌리는 순서

윈도우 + RTX 5060 Ti(16GB) 기준입니다. 이미 `baseline4` 가상환경에서 v3를 돌려보셨다면
환경은 그대로 쓰시면 됩니다.

---

## -1. 데이터 압축 풀기

대회 데이터가 **암호 걸린 zip 안에 또 zip**으로 들어있는 경우가 있습니다
(`16-1-ai-data.zip` 안에 `ssafy-16-1-ai-8-28.zip` 1.87GB).

먼저 구조와 암호화 방식을 확인하세요.

```powershell
python extract_data.py 16-1-ai-data.zip --inspect
```

그 다음 비밀번호를 넣어 풉니다. 내부 zip까지 이어서 풀고, 끝나면 csv 4개와
이미지 폴더가 제대로 나왔는지 확인한 뒤 `DATA_DIR`에 넣을 경로를 출력해 줍니다.

```powershell
python extract_data.py 16-1-ai-data.zip --out ai-data
```

**비밀번호는 캐글 대회 페이지나 교육 공지에 있습니다.** 저는 알 수 없습니다.

### AES 암호화라면

`--inspect`가 `AES (파이썬 기본 zipfile로는 불가)`라고 하면 파이썬 기본 모듈로는 못 풉니다.
둘 중 하나를 하세요.

```powershell
pip install pyzipper        # 설치하면 위 스크립트가 그대로 처리
```

또는 **7-Zip**으로 직접 (가장 확실합니다):
zip 우클릭 → 7-Zip → "여기에 압축 풀기" → 비밀번호 입력 → 나온 내부 zip도 같은 방식으로 한 번 더.

### 주의

- 압축 해제에 **4GB 이상 여유 공간**이 필요합니다. 스크립트가 여유 디스크를 먼저 찍어줍니다.
- 실패한 채로 남은 `ai-data` 폴더가 있으면 지우고 다시 시작하세요.
- Downloads 폴더는 파일이 많아 느립니다. `C:\ai-challenge` 같은 짧은 경로를 권합니다.

---

## 0. 시작 전 체크

VSCode에서 `solution.ipynb`를 열고 우측 상단 커널이 **`baseline4`** 인지 확인하세요.

파일 배치는 이렇게 되어 있어야 합니다.

```text
캐글폴더/
├── solution.ipynb          <- 여기에 복사
├── check_submission.py     <- 여기에 복사
├── train.csv
├── dev.csv
├── test.csv
├── sample_submission.csv
├── train/   (이미지)
├── dev/     (이미지)
└── test/    (이미지)
```

노트북과 csv가 **같은 폴더**에 있으면 `DATA_DIR = "."` 그대로 두시면 됩니다.

---

## 1. 먼저 5분짜리 스모크 테스트 (필수)

설정 셀의 이 값이 `True`인지 확인하고 **위에서부터 전부 실행**하세요.

```python
QUICK_TEST = True
```

학습 40건 / 1 epoch / 평가 60건 / 테스트 60건으로 줄여서 **전 과정을 5분 안에** 한 바퀴 돕니다.
목적은 점수가 아니라 **끝까지 에러 없이 가는지** 확인하는 것입니다.

마지막 셀에서 이 메시지가 나오면 성공입니다.

```
*** 여기까지 왔으면 전 과정이 정상입니다. ***
```

> 처음 실행 시 모델 다운로드(7.5GB)에 10~20분 걸립니다. 한 번 받으면 캐시되므로 다음부터는 없습니다.

### 스모크 테스트에서 꼭 눈으로 확인할 것

**마스킹 검증 셀**의 출력입니다. 이게 v3의 가장 큰 버그를 잡는 자리입니다.

```
전체 유효 토큰 1234 중 학습 대상 9개 (0.729%)
OK 샘플 0: 학습 대상 = 'b<|im_end|>\n'  (기대값 'b<|im_end|>\n')
```

학습 대상 비율이 **1% 안팎**이면 정상입니다. v3처럼 100%에 가까우면 뭔가 잘못된 겁니다.
`OK`가 아니라 `!!`가 뜨거나 `assert`에서 멈추면 아래 6번 항목을 보세요.

---

## 2. 본 실행

스모크 테스트가 통과하면 설정 셀에서 바꾸고,

```python
QUICK_TEST = False
```

**커널을 재시작**한 뒤(중요 — 이전 실행의 모델이 VRAM에 남아 있습니다) 전체 실행하세요.

### 예상 시간

v3 측정치(384px, batch=1에서 1.57 batch/s)를 기준으로 환산한 값입니다.

| 단계 | 예상 시간 |
|---|---|
| 모델 로드 | 1~2분 (캐시된 경우) |
| 학습 전 zero-shot 평가 (500문항) | 2~4분 |
| 학습 5,073건 × 2 epoch | **1.5~2.5시간** |
| epoch마다 dev 평가 | 각 2~4분 |
| test 추론 5,074건 | 10~20분 |

총 **2~3시간** 정도로 잡으시면 됩니다. v3의 추론이 30분~1시간 걸렸던 것에 비해
v4는 `generate()` 대신 logit 비교라 훨씬 빠릅니다.

시간을 줄이고 싶으면 `TRAIN_SAMPLES = 2000`, `EPOCHS = 1`로 먼저 돌려보셔도 됩니다.

---

## 3. 결과를 어떻게 읽나

학습이 끝나면 이 표가 나옵니다.

```
             hard     soft      vqa
before     0.xxxx   0.xxxx   0.xxxx     <- 학습 전
epoch 1    0.xxxx   0.xxxx   0.xxxx
epoch 2    0.xxxx   0.xxxx   0.xxxx
기준선(d)   0.3191   0.2494   0.3825
```

판단 기준입니다.

| hard 값 | 해석 |
|---|---|
| 0.32 미만 | 뭔가 잘못됨. 무작정 한 글자 찍는 것보다 못함 |
| 0.32 ~ 0.42 | 이미지를 거의 안 보고 텍스트 단서만 쓰는 중 |
| **0.42 초과** | **이미지가 실제로 기여하기 시작함** |

0.42가 기준인 이유는 `train_text_model.py`가 **이미지를 전혀 안 보고** 0.4193을 냈기 때문입니다.
VLM이 그걸 못 넘으면 사진을 볼 이유가 없는 셈입니다.

`before`보다 `epoch 2`가 낮으면 학습이 해를 끼친 것이니 `LR`을 `1e-4`로 낮춰 다시 돌리세요.

---

## 4. 제출

```powershell
python check_submission.py sample_submission.csv submission.csv
```

"문제 없음. 그대로 제출 가능합니다."가 나오면 캐글에 올리시면 됩니다.

---

## 5. VRAM이 부족할 때 (CUDA out of memory)

설정 셀에서 위에서부터 순서대로 시도하세요. 위쪽이 점수 손해가 적습니다.

```python
BATCH_SIZE = 1      # 2 -> 1  (GRAD_ACCUM을 16으로 올려 유효 배치 유지)
GRAD_ACCUM = 16
IMAGE_SIZE = 384    # 448 -> 384  (개수 세는 문항이 좀 불리해짐)
EVAL_BATCH = 4      # 8 -> 4
```

그래도 안 되면 커널을 재시작하세요. 이전 셀 실행의 모델이 VRAM에 남아 있는 경우가 많습니다.

---

## 6. 자주 나오는 문제

**마스킹 검증 셀에서 `assert`가 터짐**

`ASSISTANT_SUFFIX`가 채팅 템플릿과 안 맞는 경우입니다. 그 셀 위에서
`print(repr(ASSISTANT_SUFFIX))`를 찍어 보세요. `'<|im_end|>\n'`이 나와야 정상입니다.
다른 값이면 transformers 버전에 따라 템플릿이 바뀐 것이니 알려주세요.

**`'a'가 단일 토큰이 아닙니다` assert**

토크나이저가 예상과 다른 경우입니다. 이 과제 모델에서는 나오지 않아야 합니다.

**symlink 경고 (`huggingface_hub cache-system uses symlinks...`)**

무시해도 됩니다. 거슬리면 노트북 맨 위에 넣으세요.
```python
import os; os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
```

**`Xet Storage is enabled ... hf_xet package is not installed`**

다운로드가 느려질 뿐입니다. 빠르게 받으려면 `pip install hf_xet`.

**`UnicodeDecodeError: 'utf-8' codec can't decode byte 0xc0`**

한글 윈도우에서 pip 출력이 깨져 나는 것으로, 설치 자체는 정상입니다. 무시하세요.

**`AutoModelForVision2Seq is deprecated` 경고**

v4는 `AutoModelForImageTextToText`를 먼저 시도하고 없으면 구버전으로 넘어갑니다. 정상입니다.

**추론이 너무 느림**

`EVAL_BATCH`를 16으로 올려 보세요. VRAM이 남으면 거의 비례해서 빨라집니다.

---

## 7. 막히면

에러 메시지 **전문**과 어느 셀에서 멈췄는지 알려주세요.
특히 마스킹 검증 셀의 출력과 `before` 점수는 그대로 붙여주시면 진단이 빠릅니다.
