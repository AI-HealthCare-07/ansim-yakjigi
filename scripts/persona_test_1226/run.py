"""가상 이용자 100명이 로컬 서버(127.0.0.1:8000)를 실제 화면과 같은 순서로 이용한다(12/26 확인용 새 표본).
배포 서버에는 접속하지 않는다. 결과: out/<id>.json(단계별 요청·응답), out/summary.csv
실행(프로젝트 폴더): caffeinate -i uv run python scripts/persona_test_1226/run.py [--only W001,W002] [--from W010]
"""
import argparse, csv, json, sys, time, traceback
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
WORK = HERE.parents[1] / "data/persona_test_1226"  # 정답·그림·결과는 git 제외 폴더
BASE = "http://127.0.0.1:8000/api/v1"
PW, WRONG = "Ansim1226t!pw", "Ansim1226t!xx"
DOCTYPE = {"rx": "PRESCRIPTION", "bag": "MED_BAG", "dx": "OTHER", "other": "PRESCRIPTION"}
NO_SUBJECT = ("/care/", "/auth/", "/users/me", "/reports")
SHARE = {}   # 함께 보기 번호: 대상자 id → {code, login}
LOGIN = {}   # id → 로그인 값


def login_id(p, i):
    if any(s.startswith("signup_phone") for s in p["flow"]):
        return {"phone": f"0105227{i:04d}"}
    return {"email": f"{p['id'].lower()}.t1226@example.com"}


class Ctx:
    def __init__(self, case, i):
        self.case, self.p, self.i = case, case["persona"], i
        self.cli = httpx.Client(base_url=BASE, timeout=240)
        self.token = None
        self.subject = None          # 가족·돌봄 대상자 user_id
        self.doc = None              # 지금 보고 있는 서류
        self.docs = []
        self.dx = []                 # 진단서에서 읽은 병명
        self.extra = []              # 직접 추가한 약 품목번호
        self.session = None
        self.steps = []
        self.saved = {}
        self.login = login_id(self.p, i)

    # ---- 요청 한 번을 기록한다
    def call(self, name, method, path, expect=None, keep=False, **kw):
        h = kw.pop("headers", {})
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        if self.subject and not any(path.startswith(x) for x in NO_SUBJECT):
            h["X-Care-Subject"] = str(self.subject)
        t0 = time.time()
        try:
            r = self.cli.request(method, path, headers=h, **kw)
            ms = int((time.time() - t0) * 1000)
            try:
                body = r.json()
            except Exception:
                body = r.text[:500]
            st = r.status_code
        except Exception as e:
            ms, st, body = int((time.time() - t0) * 1000), 0, f"연결 오류: {e}"
        ok = (st == expect) if expect else (200 <= st < 300)
        rec = {"step": name, "method": method, "path": path, "status": st, "ms": ms, "ok": ok,
               "expect": expect, "body": body if keep or not ok else _short(body)}
        self.steps.append(rec)
        if keep:
            self.saved[name] = body
        return st, body


def _short(b):
    s = json.dumps(b, ensure_ascii=False)
    return b if len(s) < 600 else s[:600] + "…"


# ---------------------------------------------------------------- 단계
def do_signup(c, wrong_birth=False):
    p = c.p
    birth = p["birth"]
    if wrong_birth:
        birth = str(int(birth[:4]) + 1) + birth[4:]
    st, _ = c.call("가입", "POST", "/auth/signup", json={**c.login, "password": PW, "name": p["name"], "gender": p["sex"], "birth_date": birth})
    if st == 409:  # 다시 실행할 때: 앞에서 만든 계정을 그대로 쓴다
        c.steps[-1].update({"ok": True, "note": "다시 실행이라 이미 가입된 계정으로 이어서 이용"})
    LOGIN[p["id"]] = c.login
    return do_login(c)


def do_login(c, pw=PW, expect=None):
    st, b = c.call("로그인" if pw == PW else "로그인(틀린 비밀번호)", "POST", "/auth/login", expect=expect, json={**c.login, "password": pw})
    if st == 200 and isinstance(b, dict):
        c.token = b.get("access_token")
    return st


def do_upload(c, kind, ai=None):
    path = c.case["docs"].get(kind)
    if not path:
        c.steps.append({"step": f"서류 올리기({kind})", "ok": False, "status": 0, "body": "서류 없음"})
        return None
    ai = c.p["ai"] if ai is None else ai
    with open(path, "rb") as f:
        files = {"file": (Path(path).name, f.read(), "image/png")}
    data = {"doc_type": DOCTYPE[kind], "consent_document_processing": "true", "consent_health_sensitive": "true", "consent_ai": "true" if ai else "false"}
    st, b = c.call(f"서류 올리기({kind})", "POST", "/documents", files=files, data=data)
    if st != 201:
        return None
    doc = b["document_id"]
    st, mv = c.call("본인 서류 확인", "GET", f"/documents/{doc}/member-check")
    verdict = mv.get("verdict") if isinstance(mv, dict) else None
    if verdict == "DIFFERENT":
        c.steps[-1]["note"] = "다른 사람 서류로 판정되어 중단"
        return None
    c.call("본인 서류예요", "POST", f"/documents/{doc}/owner-check", json={"is_mine": True})
    c.call("글자 읽기·약 연결", "POST", f"/documents/{doc}/structure" + ("" if ai else "?ai=false"), keep=True)
    st, items = c.call("확인 화면(약 목록)", "GET", f"/documents/{doc}/items", keep=True)
    c.saved[f"items_{kind}_{len(c.docs)}"] = items
    if kind == "dx":
        c.dx = [{"kcd_code": d.get("kcd_code"), "name": d.get("name")} for d in (items or {}).get("diagnoses", [])] if isinstance(items, dict) else []
        return doc
    c.doc = doc
    c.docs.append(doc)
    c.session = None
    return doc


def do_confirm(c, mode="all"):
    if not c.doc:
        return
    st, d = c.call("확인 화면 다시 보기", "GET", f"/documents/{c.doc}/items")
    items = d.get("items", []) if isinstance(d, dict) else []
    for k, it in enumerate(items):
        if it.get("confirmed_by") is not None and not (k == 0 and mode != "all"):
            continue
        if k == 0 and mode == "unknown_first":
            c.call("잘 모르겠어요", "PATCH", f"/documents/{c.doc}/items/{it['item_id']}", json={"unknown": True})
        elif k == 0 and mode == "change_first":
            q = (it.get("drug_name") or "")[:4]
            st, s = c.call("약 검색", "GET", "/drugs/search", params={"q": q})
            res = s.get("results", []) if isinstance(s, dict) else []
            seq = (res[1] if len(res) > 1 else res[0])["item_seq"] if res else None
            if seq:
                c.call("검색한 약으로 바꾸기", "PATCH", f"/documents/{c.doc}/items/{it['item_id']}", json={"matched_item_seq": seq})
            else:
                c.call("잘 모르겠어요", "PATCH", f"/documents/{c.doc}/items/{it['item_id']}", json={"unknown": True})
        elif it.get("matched_item_seq"):
            c.call("모두 맞아요(약 확정)", "PATCH", f"/documents/{c.doc}/items/{it['item_id']}", json={"matched_item_seq": it["matched_item_seq"]})
        else:
            c.call("잘 모르겠어요(연결 안 됨)", "PATCH", f"/documents/{c.doc}/items/{it['item_id']}", json={"unknown": True})
    c.call("확인 완료", "PUT", f"/documents/{c.doc}/confirmation")
    st, d = c.call("확정 뒤 약 목록", "GET", f"/documents/{c.doc}/items", keep=True)
    c.saved["items_final"] = d


def do_guide(c, extra=False):
    if not c.doc:
        return
    if extra:
        st, s = c.call("다른 약 검색", "GET", "/drugs/search", params={"q": "지르텍"})
        res = s.get("results", []) if isinstance(s, dict) else []
        if res:
            c.extra = [res[0]["item_seq"]]
    if c.extra or c.dx:
        c.call("안내서", "POST", f"/documents/{c.doc}/guide", keep=True, json={"extra_item_seqs": c.extra, "diagnoses": c.dx})
    else:
        c.call("안내서", "GET", f"/documents/{c.doc}/guide", keep=True)
    # 화면(review.html)은 안내서를 연 뒤 모든 약의 병명·허가 효능 대조를 따로 부른다. 12/24 1차 시험까지는 이 호출이 빠져 있었다
    g = c.saved.get("안내서") if isinstance(c.saved.get("안내서"), dict) else {}
    seqs = [it.get("item_seq") for it in g.get("items", []) if it.get("item_seq")]
    dxs = ((c.saved.get("items_final") or {}).get("diagnoses") or []) + c.dx
    if seqs and dxs:
        c.call("병명과 허가 효능 연결", "POST", "/documents/guide/dx-match", keep=True, json={"item_seqs": seqs, "diagnoses": dxs})
        c.call("병 때문에 확인할 약", "POST", "/documents/guide/dx-notes", keep=True, json={"item_seqs": seqs, "diagnoses": dxs})


def do_easy(c):
    if c.doc:
        c.call("쉬운 약 설명", "GET", f"/documents/{c.doc}/guide/easy", keep=True, params={"ai": "true" if c.p["ai"] else "false"})


def do_schedule(c):
    if not c.doc:
        return
    if c.extra:
        c.call("복약 시간표", "POST", f"/documents/{c.doc}/schedule", keep=True, json={"extra_item_seqs": c.extra})
    else:
        c.call("복약 시간표", "GET", f"/documents/{c.doc}/schedule", keep=True)


def ensure_session(c, expect=None):
    if c.session or not c.doc:
        return c.session
    st, b = c.call("상담 시작", "POST", "/chat/sessions", expect=expect, keep=True, json={"document_id": c.doc, "extra_item_seqs": c.extra})
    if st == 201 and isinstance(b, dict):
        c.session = b.get("session_id")
    return c.session


def do_chat(c, codes):
    if not ensure_session(c):
        return
    for code in codes:
        c.call(f"상담 버튼 {code}", "POST", f"/chat/sessions/{c.session}/messages", keep=True,
               json={"preset_code": code, "ai": c.p["ai"], "extra_item_seqs": c.extra})


def do_free(c, text):
    if not ensure_session(c):
        return
    c.call(f"직접 질문: {text[:20]}", "POST", f"/chat/sessions/{c.session}/messages", keep=True,
           json={"content": text, "ai": c.p["ai"], "extra_item_seqs": c.extra})


def do_report(c, kind, text):
    body = {"kind": kind, "screen": "GUIDE" if kind == "DRUG_INFO" else "OTHER", "content": text}
    if kind == "DRUG_INFO" and c.doc:
        body["document_id"] = c.doc
    c.call("의약품 정보 오류 신고" if kind == "DRUG_INFO" else "서비스 불편 신고", "POST", "/reports", json=body)


def do_flood(c):
    for k in range(6):
        c.call(f"서비스 불편 신고 {k + 1}번째", "POST", "/reports", expect=201 if k < 5 else 429,
               json={"kind": "SERVICE", "screen": "OTHER", "content": f"시험 신고 {k + 1}: 화면이 늦게 열려요."})
    c.call("같은 내용 다시 신고", "POST", "/reports", expect=409, json={"kind": "SERVICE", "content": "시험 신고 1: 화면이 늦게 열려요."})
    c.call("내 신고 처리 상태", "GET", "/reports/mine", keep=True)


def do_care(c):
    k = c.p["care"]
    body = {"link_type": k["type"], "relation": k["relation"], "birth_date": k["birth"], "gender": k["sex"], "name": k["name"],
            "attest": True, "phone_auth_demo": True}
    if k["type"] == "WARD":
        body.update({"health_scope_attest": True, "guardianship_end": "2030-12-31"})
    if k["type"] == "ASSIST":
        body.update({"signature_path": "M10 40 L30 10 L50 40 Q70 60 90 20 L110 45", "landline_demo": True,
                     "facility_type": "PHARMACY", "facility_name": "(가상)햇살약국", "facility_phone": "02-000-0000"})
    _, old = c.call("가족·돌봄 목록(등록 전)", "GET", "/care/links")  # 다시 실행할 때: 앞에서 등록한 같은 시험 대상자를 끊고 새로 등록한다
    for m in (old or {}).get("managing", []) if isinstance(old, dict) else []:
        c.call("앞 시험 등록 끊기", "DELETE", f"/care/links/{m['care_link_id']}")
    st, b = c.call(f"가족·돌봄 등록({k['type']})", "POST", "/care/links", keep=True, json=body)
    if st == 201 and isinstance(b, dict):
        c.subject = b.get("subject_user_id")
    c.call("가족·돌봄 목록", "GET", "/care/links", keep=True)


def do_care_revoke(c):
    st, b = c.call("가족·돌봄 목록", "GET", "/care/links")
    for m in (b.get("managing", []) if isinstance(b, dict) else []):
        c.call("연결 끊기·신고", "DELETE", f"/care/links/{m['care_link_id']}", params={"report": "시험: 잘못 등록한 것 같아 끊어요."})
    c.subject = None


def do_share_make(c, scope):
    st, b = c.call(f"함께 보기 번호 만들기({scope})", "POST", "/care/share-codes", json={"scope": scope})
    if st == 201 and isinstance(b, dict):
        SHARE[c.p["id"]] = {"code": b.get("code"), "login": LOGIN.get(c.p["id"]), "scope": scope}


def do_share_accept(c, target, wrong=False):
    s = SHARE.get(target)
    if not s:
        c.steps.append({"step": "함께 보기 연결", "ok": False, "status": 0, "body": f"{target}의 번호가 없음"})
        return
    login = s["login"].get("phone") or s["login"].get("email")
    if wrong:
        bad = "000000" if s["code"] != "000000" else "111111"
        c.call("함께 보기 연결(틀린 번호)", "POST", "/care/share-codes/accept", expect=400, json={"subject_login": login, "code": bad, "relation": "자녀"})
    st, b = c.call("함께 보기 연결", "POST", "/care/share-codes/accept", keep=True, json={"subject_login": login, "code": s["code"], "relation": "자녀"})
    if st != 201:
        return
    sid = b.get("subject_user_id")
    st, d = c.call("함께 보는 가족의 서류 목록", "GET", f"/care/subjects/{sid}/documents", keep=True)
    docs = d.get("documents", d) if isinstance(d, (dict, list)) else []
    doc = None
    if isinstance(docs, list) and docs:
        doc = docs[0].get("document_id")
    c.subject = sid
    if doc:
        c.doc = doc
        c.call("함께 보기: 안내서", "GET", f"/documents/{doc}/guide", expect=200 if s["scope"] == "GUIDE_READ" else 403, keep=True)
        c.call("함께 보기: 시간표", "GET", f"/documents/{doc}/schedule", keep=True)
    path = c.case["docs"].get("rx") or next(iter(Path(WORK / "images").glob("W001_rx.png")))
    with open(path, "rb") as f:
        c.call("함께 보기: 서류 올리기 시도(막혀야 함)", "POST", "/documents", expect=403,
               files={"file": ("x.png", f.read(), "image/png")}, data={"doc_type": "PRESCRIPTION", "consent_document_processing": "true", "consent_health_sensitive": "true"})


def run_one(case, i):
    c = Ctx(case, i)
    p = c.p
    try:
        for s in p["flow"]:
            name, _, arg = s.partition(":")
            if name == "signup_phone" or name == "signup_email":
                do_signup(c)
            elif name == "signup_email_wrongbirth":
                do_signup(c, wrong_birth=True)
            elif name == "minor_signup":
                c.call("만 14세 미만 직접 가입(막혀야 함)", "POST", "/auth/signup", expect=422,
                       json={"email": f"{p['id'].lower()}.t1226@example.com", "password": PW, "name": p["name"], "gender": p["sex"], "birth_date": p["birth"]})
            elif name == "login_wrong":
                c.token = None
                do_login(c, WRONG, expect=401)
                do_login(c)
            elif name.startswith("upload_"):
                kind = name[7:]
                if kind == "dup":
                    first = c.doc
                    do_upload(c, "rx")
                    do_confirm(c)
                    if first and c.doc and c.doc != first:
                        seqs = ",".join(it["matched_item_seq"] for it in (c.saved.get("items_final") or {}).get("items", []) if it.get("matched_item_seq"))
                        c.call("같은 처방 확인", "GET", f"/documents/{c.doc}/same-rx/{first}", keep=True, params={"seqs": seqs})
                else:
                    do_upload(c, kind)
            elif name == "confirm_all":
                do_confirm(c)
            elif name == "confirm_unknown_first":
                do_confirm(c, "unknown_first")
            elif name == "confirm_change_first":
                do_confirm(c, "change_first")
            elif name == "guide":
                do_guide(c)
            elif name == "guide_extra":
                do_guide(c, extra=True)
            elif name == "easy":
                do_easy(c)
            elif name == "schedule":
                do_schedule(c)
            elif name == "chat":
                do_chat(c, arg.split(","))
            elif name == "free":
                do_free(c, arg)
            elif name == "report_drug":
                do_report(c, "DRUG_INFO", arg)
            elif name == "report_service":
                do_report(c, "SERVICE", arg)
            elif name == "report_flood":
                do_flood(c)
            elif name == "me_fix":
                c.call("내 정보 고치기(생년)", "PATCH", "/users/me", json={"birth_year": int(p["birth"][:4])})
            elif name == "delete_doc" and c.doc:
                c.call("서류 지우기", "DELETE", f"/documents/{c.doc}")
                c.call("지운 서류 안내서(없어야 함)", "GET", f"/documents/{c.doc}/guide", expect=404)
            elif name == "withdraw_consent":
                c.call("건강정보 동의 철회", "DELETE", "/users/me/health-consent")
            elif name == "withdraw":
                c.call("회원 탈퇴", "POST", "/users/me/withdrawal", json={"confirm": "탈퇴"})
                c.call("탈퇴 뒤 로그인(막혀야 함)", "POST", "/auth/login", expect=401, json={**c.login, "password": PW})
            elif name == "care_register":
                do_care(c)
            elif name == "care_ai_try":
                do_upload(c, "rx", ai=True)
                c.doc, c.docs = None, []
            elif name == "care_chat_try":
                ensure_session(c, expect=403)
            elif name == "care_report_revoke":
                do_care_revoke(c)
            elif name == "share_make":
                do_share_make(c, arg)
            elif name == "share_accept":
                do_share_accept(c, arg)
            elif name == "share_accept_wrong":
                do_share_accept(c, arg, wrong=True)
            else:
                c.steps.append({"step": s, "ok": False, "status": 0, "body": "알 수 없는 단계"})
            if s.startswith("signup") and not c.token:
                break
    except Exception:
        c.steps.append({"step": "스크립트 오류", "ok": False, "status": 0, "body": traceback.format_exc()[-1500:]})
    finally:
        c.cli.close()
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--from", dest="start")
    a = ap.parse_args()
    cases = json.loads((WORK / "cases.json").read_text(encoding="utf-8"))
    out = WORK / "out"
    out.mkdir(exist_ok=True)
    try:
        httpx.get("http://127.0.0.1:8000/app", timeout=5)
    except Exception:
        sys.exit("로컬 서버(127.0.0.1:8000)가 꺼져 있어요. uv run uvicorn app.main:app 으로 켜 주세요.")
    only = set(a.only.split(",")) if a.only else None
    started = a.start is None
    rows = []
    for i, case in enumerate(cases, 1):
        pid = case["persona"]["id"]
        started = started or pid == a.start
        if not started or (only and pid not in only):
            continue
        t0 = time.time()
        c = run_one(case, i)
        sec = round(time.time() - t0, 1)
        bad = [s for s in c.steps if not s.get("ok")]
        (out / f"{pid}.json").write_text(json.dumps({"persona": c.p, "truth": case.get("truth"), "dx": case.get("dx"),
                                                       "steps": c.steps, "saved": c.saved, "seconds": sec}, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        rows.append({"id": pid, "name": c.p["name"], "steps": len(c.steps), "fail": len(bad), "seconds": sec,
                     "first_fail": (bad[0]["step"] + f" ({bad[0].get('status')})") if bad else ""})
        print(f"{pid} {c.p['name']}: 단계 {len(c.steps)}, 기대와 다름 {len(bad)}, {sec}초", flush=True)
    with open(out / "summary.csv", "a" if a.start or a.only else "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["id", "name", "steps", "fail", "seconds", "first_fail"])
        if f.tell() == 0:
            w.writeheader()
        w.writerows(rows)
    print("끝. 결과:", out)


if __name__ == "__main__":
    main()
