[README.md](https://github.com/user-attachments/files/31215203/README.md)
# AI 강의범위 심화 응용 200제

AI 강의 내용과 기존 학습 문제의 범위를 바탕으로 만든 심화형 객관식 퀴즈입니다.

## 주요 기능

- 총 10개 파트, 90개 개념, 200문항
- 문제 순서 및 보기 순서 무작위 배치
- 정답·오답 표시와 선택지별 해설
- 개념별 학습 및 모의고사 기능
- 틀린 문제 다시 풀기
- 브라우저에 학습 진행 상황 자동 저장
- 모바일 및 다크 모드 지원

## 실행 방법

별도의 설치나 서버가 필요하지 않습니다.

1. `index.html`을 내려받습니다.
2. 웹 브라우저에서 `index.html`을 엽니다.

## GitHub Pages 배포

1. GitHub 저장소의 최상위 경로에 `index.html`과 `README.md`를 업로드합니다.
2. 저장소의 **Settings → Pages**로 이동합니다.
3. **Build and deployment**에서 **Deploy from a branch**를 선택합니다.
4. 배포할 브랜치와 `/ (root)` 폴더를 선택한 후 저장합니다.
5. 잠시 기다린 뒤 GitHub Pages 주소로 접속합니다.

## 파일 구성

```text
.
├── index.html
└── README.md
```

모든 스타일, 문제 데이터, 동작 코드는 `index.html` 하나에 포함되어 있습니다.

## 참고

- 학습 기록은 브라우저의 `localStorage`에 저장됩니다.
- 브라우저 데이터나 사이트 저장 공간을 삭제하면 학습 기록도 초기화됩니다.
- 문제는 제공된 AI 강의 범위 안에서 구성되었습니다.
