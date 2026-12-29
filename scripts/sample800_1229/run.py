"""평가용 별도 표본 800건을 로컬 서버(127.0.0.1:8000)에서 한 번 실행하고 채점한다. 배포 서버에는 접속하지 않는다.
점검 12건: 끝에 --pilot 을 붙인다.
실행(프로젝트 폴더): caffeinate -i uv run python scripts/sample800_1229/run.py
중간에 멈추면 같은 명령을 다시 실행한다. 이미 끝난 사람은 다시 돌리지 않는다(첫 결과를 지킨다)."""
import argparse
import hashlib
import io
import json
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PILOT = "--pilot" in sys.argv
WORK = ROOT / ("data/sample800_1229_pilot2" if PILOT else "data/sample800_1229")
sys.path[:0] = [str(HERE), str(ROOT / "scripts")]
import make_cases  # noqa: E402
import score  # noqa: E402
from make_demo_persona import bag, rx  # noqa: E402

BASE, PW, STOP = "http://127.0.0.1:8000/api/v1", "Ansim1229k!pw", threading.Event()
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()  # noqa: E731


def freeze():
    """코드, 정답, 채점 기준의 확인값을 실행 전에 남긴다."""
    f = WORK / "frozen_before_run.txt"
    code = hashlib.sha256()
    for p in sorted(q for q in (ROOT / "app").rglob("*") if q.is_file() and "__pycache__" not in q.parts):
        code.update(f"{p.relative_to(ROOT)} {sha(p)}\n".encode())
    now = code.hexdigest()[:16]
    if f.exists():
        if f"코드 {now}" not in f.read_text(encoding="utf-8"):
            sys.exit("고정한 뒤에 서비스 코드가 바뀌었어요. 이어서 돌리지 않습니다.")
        return
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    lines = [datetime.now().isoformat(timespec="seconds"), f"커밋 {head}", f"코드 {now}", *[f"{sha(p)}  {p.name}" for p in [*sorted(HERE.glob("*.py")), WORK / "cases.json"]]]
    f.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("고정:", " | ".join(lines[:3]))


def image(c):
    y, m, d = map(int, c["birth"].split("-"))
    g = ("1" if c["sex"] == "M" else "2") if y < 2000 else ("3" if c["sex"] == "M" else "4")
    doc = {"name": c["name"], "rrn": f"{y % 100:02d}{m:02d}{d:02d}-{g}******", "sex": "남" if c["sex"] == "M" else "여", "age": 2026 - y - ((12, 29) < (m, d)), "clinic": c["clinic"], "pharm": c["pharm"], "date": c["date"],
           "dx": [(k, "") for k in c["dx"]], "drugs": [(x["printed"], f"{x['dose']:g}{x['unit']}", x["times"], x["days"], x["how"]) for x in c["drugs"]]}
    b = io.BytesIO()
    (rx if c["kind"] == "rx" else bag)(doc).save(b, "PNG")
    return b.getvalue()


def one(c, base):
    out = WORK / "out" / f"{c['id']}.json"
    if out.exists() or STOP.is_set():
        return
    steps, save, tok, t0 = [], {}, None, time.time()
    with httpx.Client(base_url=base, timeout=240) as cli:
        def call(name, method, path, **kw):
            t = time.time()
            r = cli.request(method, path, headers={"Authorization": f"Bearer {tok}"} if tok else {}, **kw)
            try:
                b = r.json()
            except ValueError:
                b = {"text": r.text[:300]}
            steps.append({"step": name, "status": r.status_code, "ms": int((time.time() - t) * 1000), "ok": r.status_code < 300, **({} if r.status_code < 300 else {"body": str(b)[:300]})})
            return b if r.status_code < 300 else None
        try:
            email = f"{c['id'].lower()}.{'p2' if PILOT else 't'}1229@example.com"
            call("가입", "POST", "/auth/signup", json={"email": email, "password": PW, "name": c["name"], "gender": c["sex"], "birth_date": c["birth"]})
            if steps[-1]["status"] == 409:
                steps[-1]["ok"] = True  # 멈췄다가 이어서 돌린 경우
            tok = (call("로그인", "POST", "/auth/login", json={"email": email, "password": PW}) or {}).get("access_token")
            up = call("서류 올리기", "POST", "/documents", files={"file": (f"{c['id']}.png", image(c), "image/png")},
                      data={"doc_type": "PRESCRIPTION" if c["kind"] == "rx" else "MED_BAG", "consent_document_processing": "true", "consent_health_sensitive": "true", "consent_ai": "false"})
            if up:
                d = up["document_id"]
                save["owner"] = (call("본인 서류 확인", "GET", f"/documents/{d}/member-check") or {}).get("verdict")
                if save["owner"] != "DIFFERENT":
                    call("본인 서류예요", "POST", f"/documents/{d}/owner-check", json={"is_mine": True})
                    save["read"] = call("글자 읽기·약 연결", "POST", f"/documents/{d}/structure?ai=false")
                    save["items"] = its = call("약 목록", "GET", f"/documents/{d}/items")
                    for x in (its or {}).get("items", []):
                        if x.get("confirmed_by") is None:
                            q = {"matched_item_seq": x["matched_item_seq"]} if x.get("matched_item_seq") else {"unknown": True}
                            call("약 확정" if x.get("matched_item_seq") else "잘 모르겠어요", "PATCH", f"/documents/{d}/items/{x['item_id']}", json=q)
                    call("확인 완료", "PUT", f"/documents/{d}/confirmation")
                    g = call("안내서", "GET", f"/documents/{d}/guide")
                    save["guide_items"] = [x.get("item_seq") for x in (g or {}).get("items", [])]
                    save["guide"] = g is not None
                    save["notes"] = [{"category": x["category"], "drugs": x.get("drugs"), "text": x.get("text", "")[:200]} for x in (g or {}).get("approval_notes") or []]
                    save["schedule"] = call("시간표", "GET", f"/documents/{d}/schedule") is not None
        except httpx.HTTPError as e:
            STOP.set()  # 서버가 멈춘 경우: 이 사람은 저장하지 않고 다음에 처음부터 돌린다
            print("서버 연결이 끊겨 멈췄어요:", type(e).__name__, "| 서버를 켠 뒤 같은 명령을 다시 실행해 주세요.")
            return
    out.write_text(json.dumps({"id": c["id"], "steps": steps, "saved": save, "seconds": round(time.time() - t0, 1)}, ensure_ascii=False), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--pilot", action="store_true", help="도구 점검용 12건")
    a = ap.parse_args()
    if not a.base.startswith("http://127.0.0.1"):
        sys.exit("로컬 서버에서만 실행합니다.")
    try:
        httpx.get(a.base.split("/api")[0] + "/app", timeout=10)
    except httpx.HTTPError:
        sys.exit("로컬 서버(127.0.0.1:8000)가 꺼져 있어요. Docker Desktop을 켠 뒤 다시 실행해 주세요.")
    if not (WORK / "cases.json").exists():
        make_cases.main()
    freeze()
    (WORK / "out").mkdir(exist_ok=True)
    cases = json.loads((WORK / "cases.json").read_text(encoding="utf-8"))
    left = [c for c in cases if not (WORK / "out" / f"{c['id']}.json").exists()]
    print(f"남은 사람 {len(left)} / {len(cases)}")
    t0, done = time.time(), 0
    with ThreadPoolExecutor(a.workers) as ex:
        for _ in ex.map(lambda c: one(c, a.base), left):
            done += 1
            if done % 20 == 0 and not STOP.is_set():
                print(f"{len(cases) - len(left) + done} / {len(cases)}명, 남은 시간 약 {(time.time() - t0) / done * (len(left) - done) / 60:.0f}분", flush=True)
    if STOP.is_set():
        sys.exit(1)
    score.main()


if __name__ == "__main__":
    main()
