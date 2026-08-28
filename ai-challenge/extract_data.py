"""암호 걸린 대회 데이터 zip을 풀고, 안에 또 zip이 있으면 그것까지 푼다.

`16-1-ai-data.zip` 처럼 바깥 zip 안에 암호 걸린 zip이 한 번 더 들어있는 구조를 처리한다.
파이썬 기본 zipfile은 구형 ZipCrypto만 풀 수 있고 요즘 흔한 AES는 못 푼다.
이 스크립트는 암호화 방식을 먼저 판별해서 AES면 pyzipper로 넘긴다.

사용법
    python extract_data.py 16-1-ai-data.zip --out ai-data
    python extract_data.py 16-1-ai-data.zip --out ai-data --password 비밀번호

    # 암호화 방식만 확인하고 풀지 않기
    python extract_data.py 16-1-ai-data.zip --inspect
"""

import argparse
import getpass
import os
import shutil
import sys
import zipfile

REQUIRED_CSV = ["train.csv", "dev.csv", "test.csv", "sample_submission.csv"]
IMAGE_DIRS = ["train", "dev", "test"]


def human(n):
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if n < 1024:
            return f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}PB"


def encryption_of(info):
    """ZipInfo 하나의 암호화 방식을 판별한다."""
    if not (info.flag_bits & 0x1):
        return "none"
    if info.compress_type == 99:          # WinZip AES
        return "aes"
    # extra 필드에 0x9901(AES) 헤더가 있는지 확인
    extra, i = info.extra, 0
    while i + 4 <= len(extra):
        hid = int.from_bytes(extra[i:i + 2], "little")
        size = int.from_bytes(extra[i + 2:i + 4], "little")
        if hid == 0x9901:
            return "aes"
        i += 4 + size
    return "zipcrypto"


def inspect(path):
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
    kinds = {}
    total = 0
    for i in infos:
        kinds.setdefault(encryption_of(i), []).append(i)
        total += i.file_size

    print(f"{path}")
    print(f"  항목 {len(infos)}개, 압축 해제 시 약 {human(total)}")
    for k, v in kinds.items():
        label = {"none": "암호 없음", "zipcrypto": "ZipCrypto (구형)",
                 "aes": "AES (파이썬 기본 zipfile로는 불가)"}[k]
        print(f"  {label}: {len(v)}개")
    nested = [i for i in infos if i.filename.lower().endswith(".zip")]
    if nested:
        print("  내부 zip:")
        for i in nested:
            print(f"    {i.filename}  ({human(i.file_size)}, {encryption_of(i)})")
    return kinds, nested


def open_zip(path, password, kinds):
    """암호화 방식에 맞는 ZipFile 객체를 연다."""
    if "aes" in kinds:
        try:
            import pyzipper
        except ImportError:
            sys.exit("AES 암호화입니다. 먼저 설치하세요:  pip install pyzipper\n"
                     "또는 7-Zip으로 직접 푸세요 (아래 안내 참고).")
        z = pyzipper.AESZipFile(path)
    else:
        z = zipfile.ZipFile(path)
    if password:
        z.setpassword(password.encode("utf-8"))
    return z


def extract(path, out, password):
    kinds, nested = inspect(path)
    needs_pw = ("aes" in kinds) or ("zipcrypto" in kinds)
    if needs_pw and not password:
        password = getpass.getpass("압축 비밀번호: ")

    free = shutil.disk_usage(os.path.dirname(os.path.abspath(out)) or ".").free
    print(f"\n여유 디스크: {human(free)}")

    os.makedirs(out, exist_ok=True)
    print(f"\n{path} -> {out}/ 푸는 중...")
    with open_zip(path, password, kinds) as z:
        try:
            z.extractall(out)
        except RuntimeError as e:
            if "password" in str(e).lower() or "Bad password" in str(e):
                sys.exit(f"\n비밀번호가 틀렸습니다: {e}")
            raise
    print("완료")

    # 안에 zip이 또 있으면 이어서 푼다
    for info in nested:
        inner = os.path.join(out, info.filename)
        if not os.path.exists(inner):
            continue
        print(f"\n내부 zip 발견: {info.filename}")
        ikinds, _ = inspect(inner)
        ipw = password if (("aes" in ikinds) or ("zipcrypto" in ikinds)) else None
        if ipw is None and (("aes" in ikinds) or ("zipcrypto" in ikinds)):
            ipw = getpass.getpass("내부 zip 비밀번호: ")
        print(f"{inner} -> {out}/ 푸는 중... (수 분 걸릴 수 있습니다)")
        with open_zip(inner, ipw, ikinds) as z:
            z.extractall(out)
        print("완료")

    verify(out)


def verify(out):
    """csv 4개와 이미지 폴더가 실제로 나왔는지 확인한다."""
    print("\n=== 결과 확인 ===")
    # csv가 out 바로 아래 없으면 한 단계 하위 폴더도 본다
    root = out
    if not all(os.path.exists(os.path.join(out, n)) for n in REQUIRED_CSV):
        for e in os.scandir(out):
            if e.is_dir() and all(os.path.exists(os.path.join(e.path, n)) for n in REQUIRED_CSV):
                root = e.path
                break

    ok = True
    for n in REQUIRED_CSV:
        p = os.path.join(root, n)
        if os.path.exists(p):
            print(f"  OK  {n}  ({human(os.path.getsize(p))})")
        else:
            print(f"  없음 {n}")
            ok = False
    for d in IMAGE_DIRS:
        p = os.path.join(root, d)
        if os.path.isdir(p):
            print(f"  OK  {d}/  (이미지 {len(os.listdir(p))}개)")
        else:
            print(f"  없음 {d}/")
            ok = False

    if ok:
        print(f"\n전부 정상입니다. 노트북 설정 셀에 이렇게 넣으세요:\n")
        print(f'    DATA_DIR = r"{os.path.abspath(root)}"')
    else:
        print("\n일부가 없습니다. 위 목록을 확인해 주세요.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("zip_path")
    ap.add_argument("--out", default="ai-data")
    ap.add_argument("--password", default=None)
    ap.add_argument("--inspect", action="store_true", help="풀지 않고 구조만 확인")
    a = ap.parse_args()

    if not os.path.exists(a.zip_path):
        sys.exit(f"파일이 없습니다: {a.zip_path}")
    if a.inspect:
        inspect(a.zip_path)
    else:
        extract(a.zip_path, a.out, a.password)


if __name__ == "__main__":
    main()
