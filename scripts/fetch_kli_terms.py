"""국립국어원 온용어(K-term) Open API로 용어 뜻풀이를 받아 저장한다. 읽기 전용 호출이며 인증키는 출력하지 않는다.

이 API는 '전체 내려받기'가 없고 낱말을 하나씩 검색하는 방식이다. 그래서 찾을 낱말 목록을 주면 낱말마다 응답을 저장한다.
  요청: https://kli.korean.go.kr/term/api/search.do?key=<키>&apiSearchWord=<낱말>
  키:   .env 의 KLI_TERM_KEY (채팅·git 에 올리지 않는다)
  저장: data/raw/kli_terms/<낱말>.json (응답 그대로). 이미 받은 낱말은 건너뛴다(이어받기).

  PYTHONPATH=. .venv/bin/python scripts/fetch_kli_terms.py                 # 계획만(호출 없음)
  PYTHONPATH=. .venv/bin/python scripts/fetch_kli_terms.py --run --limit 5 # 5개만 시험
  PYTHONPATH=. .venv/bin/python scripts/fetch_kli_terms.py --run           # 전체(하루 한도에 걸리면 멈춤, 다음 날 이어받기)
낱말 목록: 기본은 data/raw/mfds_easy_terms_55/식의약_용어_개선_55선.csv 의 '개선 전 용어'. --words 파일(한 줄에 하나)로 바꿀 수 있다.
"""
import argparse, csv, json, re, sys, time
from pathlib import Path

import httpx
from dotenv import dotenv_values

URL = "https://kli.korean.go.kr/term/api/search.do"
VIEW_URL = "https://terms.korean.go.kr/api/view"  # --view: 사전 내용 검색(같은 키, 다른 주소)
OUT = Path("data/raw/kli_terms")
DEFAULT_WORDS = Path("data/raw/mfds_easy_terms_55/식의약_용어_개선_55선.csv")
STOP = {"020", "021", "022"}  # 등록 안 된 키, 쓸 수 없는 키, 하루 한도 초과


def load_words(p: Path) -> list[str]:
    if p.suffix == ".csv":
        rows = list(csv.DictReader(p.open(encoding="utf-8")))
        words = [r["개선 전 용어"].strip() for r in rows]
    else:
        words = [w.strip() for w in p.read_text(encoding="utf-8").splitlines()]
    seen = {}
    for w in words:
        if w:
            seen.setdefault(w, None)
    return list(seen)


def safe(name: str) -> str:
    return re.sub(r"[\\/:*?\"<>|\s]+", "_", name)[:80]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--words", default=str(DEFAULT_WORDS))
    ap.add_argument("--view", action="store_true", help="search.do 대신 사전 내용 검색(terms.korean.go.kr/api/view, json)")
    a = ap.parse_args()
    words = load_words(Path(a.words))
    OUT.mkdir(parents=True, exist_ok=True)
    def done(w):  # JSON으로 제대로 받은 낱말만 끝난 것으로 본다(오류 화면 HTML은 다시 받는다)
        f = OUT / f"{safe(w)}.json"
        if not f.exists():
            return False
        try:
            json.loads(f.read_text(encoding="utf-8"))
            return True
        except ValueError:
            return False
    todo = [w for w in words if not done(w)]
    print(f"낱말 {len(words)}개, 이미 받음 {len(words) - len(todo)}개, 남음 {len(todo)}개")
    if not a.run:
        print("계획만 보았습니다. 받으려면 --run (시험은 --limit 5)")
        return
    key = (dotenv_values(".env").get("KLI_TERM_KEY") or "").strip()
    if not key:
        sys.exit(".env 에 KLI_TERM_KEY 가 없습니다(값은 출력하지 않음).")
    n = 0
    with httpx.Client(timeout=20) as c:
        for w in todo:
            if a.limit and n >= a.limit:
                break
            try:
                r = (c.get(VIEW_URL, params={"key": key, "method": "word_info", "req_type": "json", "q": w}) if a.view
                     else c.get(URL, params={"key": key, "apiSearchWord": w}))
                text = r.text
            except Exception as e:  # noqa: BLE001
                print(f"  {w}: 호출 실패 {type(e).__name__}")
                break
            if not text.lstrip().startswith(("{", "[")):
                print(f"  멈춤: JSON이 아니라 오류 화면이 왔습니다(HTTP {r.status_code}). 키 승인 상태나 요청 주소를 확인하세요.")
                break
            code = None
            try:
                code = str(json.loads(text).get("channel", {}).get("code", "") or "") or None
            except ValueError:
                pass
            m = re.search(r'"code"\s*:\s*"?(\d{3})', text)
            code = code or (m.group(1) if m else None)
            if code in STOP:
                print(f"  멈춤: 결과코드 {code}(키 확인 또는 하루 한도). 같은 명령으로 이어받기 됩니다.")
                break
            (OUT / f"{safe(w)}.json").write_text(text.replace(key, "****"), encoding="utf-8")
            n += 1
            time.sleep(0.3)
    print(f"새로 받음 {n}개 → {OUT}/")


if __name__ == "__main__":
    main()
