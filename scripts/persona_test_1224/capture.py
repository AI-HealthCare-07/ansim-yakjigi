"""가상 이용자 100명이 실제 화면(http://127.0.0.1:8000/app)을 순서대로 쓰는 모습을 그대로 캡처한다(12/24).

run.py로 만든 시험 계정으로 로그인해, 서류를 다시 올리고 화면이 바뀔 때마다 한 장씩 찍는다. 로컬 서버에서만 쓴다.
실행(프로젝트 폴더): caffeinate -i uv run --with playwright python scripts/persona_test_1224/capture.py [--only T001,T002] [--round 1]
맥에 설치된 크롬을 쓴다. 이미 끝난 사람은 건너뛰므로, 멈추면 같은 명령을 다시 실행하면 된다(다시 찍기: --again).
결과: data/persona_test_1224/shots_<회차>/<번호>/NN.jpg, steps.json
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("CAP_ROOT") or HERE.parents[1])
WORK = ROOT / "data/persona_test_1224"
BASE = "http://127.0.0.1:8000"
PW = "Ansim1224t!pw"  # run.py가 만든 로컬 시험 계정의 비밀번호
WAIT = 90_000


class User:
    def __init__(self, page, case, idx, out):
        self.pg, self.c, self.p, self.i, self.out = page, case, case["persona"], idx, out
        self.steps, self.alerts, self.result = [], [], None
        page.on("dialog", self._dialog)

    def _dialog(self, d):
        self.alerts.append(d.message)
        d.accept()

    def shot(self, title, note=""):
        self.pg.wait_for_timeout(350)
        self.pg.evaluate("window.scrollTo(0,0)")
        name = f"{len(self.steps) + 1:02d}.jpg"
        self.pg.screenshot(path=str(self.out / name), full_page=True, type="jpeg", quality=72)
        self.steps.append({"file": name, "title": title, "note": note, "alerts": self.alerts[:]})
        self.alerts.clear()

    def vis(self, sel):
        return self.pg.locator(sel).first.is_visible()

    def wait_any(self, *sels):
        end = time.time() + WAIT / 1000
        while time.time() < end:
            for s in sels:
                if self.vis(s):
                    return s
            self.pg.wait_for_timeout(150)
        raise TimeoutError("화면이 바뀌지 않음: " + ", ".join(sels))

    def quiet(self):
        self.pg.wait_for_load_state("networkidle", timeout=WAIT)
        self.pg.wait_for_timeout(250)

    # ---- 화면 순서
    def login(self):
        pg = self.pg
        pg.goto(BASE + "/app")
        phone = any(s.startswith("signup_phone") for s in self.p["flow"])
        pg.click(f'#idTabs [data-idm="{"phone" if phone else "email"}"]')
        pg.fill("#aPhone" if phone else "#aEmail", f"0105125{self.i:04d}" if phone else f"{self.p['id'].lower()}.t1224@example.com")
        pg.fill("#aPw", PW)
        self.shot("로그인", "가입한 방법으로 로그인한다.")
        pg.click("#authGo")
        pg.wait_for_function("document.querySelector('#memberBar').innerText.trim() || document.querySelector('#authErr').innerText.trim()", timeout=WAIT)
        if not pg.inner_text("#memberBar").strip():
            raise RuntimeError("로그인 실패: " + pg.inner_text("#authErr"))
        self.quiet()

    def care(self):
        pg, k = self.pg, self.p["care"]
        pg.evaluate("careOpen()")
        pg.wait_for_selector("#careBox h3", timeout=WAIT)
        self.shot("가족·돌봄 목록", f"돌보는 사람({k['name']})을 고른다.")
        pg.locator("#careBox .card", has_text=k["name"]).get_by_role("button", name="이분 기록 보기").first.click()
        pg.wait_for_selector("#careBanner:not(.hide)", timeout=WAIT)
        self.quiet()

    def upload(self):
        pg = self.pg
        bag = "upload_bag" in self.p["flow"]
        pg.select_option("#dt", "MED_BAG" if bag else "PRESCRIPTION")
        pg.set_input_files("#file", str(ROOT / self.c["docs"]["bag" if bag else "rx"]))
        pg.check("#c1")
        pg.check("#c2")
        if self.p["ai"]:
            pg.check("#cai")
        self.shot("서류 올리기", f"{'약봉투를' if bag else '처방전을'} 고르고 필수 동의를 표시한다." + (" AI 이용에도 동의한다." if self.p["ai"] else " AI 이용에는 동의하지 않는다."))
        pg.click("#go")
        if self.wait_any(".askmine .y", ".notme") == ".notme":
            self.shot("다른 사람 서류 안내")
            return False
        self.shot("본인 서류 확인", "이름과 출생 연도를 견준 뒤 본인에게 묻는다.")
        pg.click(".askmine .y")
        self.wait_any("#rv", ".needrx", "#msg:has-text('못'), .notme")
        self.quiet()
        return self.vis("#rv")

    def confirm(self):
        pg = self.pg
        self.shot("약 확인", "읽어 낸 약과 연결된 약을 확인한다.")
        if self.vis("#all"):
            pg.click("#all")
            pg.wait_for_selector("#all", state="detached", timeout=WAIT)
        for _ in range(8):
            if not self.vis("#list .card.warn .unk"):
                break
            n = pg.locator("#list .card.warn .unk").count()
            pg.locator("#list .card.warn .unk").first.click()
            pg.wait_for_function("n=>document.querySelectorAll('#list .card.warn .unk').length<n", arg=n, timeout=WAIT)
        self.quiet()
        if pg.locator("#done").is_disabled() or not pg.locator("#list .card").count():
            self.shot("약을 읽지 못함", "읽은 약이 없어 다음 단계로 갈 수 없다.")
            return False
        pg.click("#done")
        try:
            pg.wait_for_selector("#showGuide:not(.hide)", timeout=15_000)
        except Exception:
            self.shot("확인 완료가 되지 않음", " ".join(self.alerts))
            return False
        self.shot("확인 완료", "확인한 약 목록이 나오고 원본 사진은 지워진다.")
        return True

    def guide(self):
        pg = self.pg
        pg.click("#showGuide")
        pg.wait_for_selector("#gd:not(.hide)", timeout=WAIT)
        self.quiet()
        self.shot("안내서", "처방전·약봉투만 올린 상태의 안내서.")

    def add_dx(self):
        pg = self.pg
        pg.evaluate("()=>{const d=document.getElementById('rowAdd');if(d)d.open=true}")  # 새 안내서는 목록 안에 있다
        pg.click("#docOpen")
        pg.select_option("#d2t", "MEDICAL_RECORD_PDF")
        pg.set_input_files("#d2f", str(ROOT / self.c["docs"]["dx"]))
        pg.check("#d2c1")
        pg.check("#d2c2")
        pg.click("#d2go")
        self.wait_any("#gd .askmine .y")
        pg.click("#gd .askmine .y")
        pg.wait_for_function("document.querySelector('#d2res').innerText.trim()", timeout=WAIT)
        if self.vis("#d2same"):
            pg.check("#d2same")
            pg.click("#d2ok")
        self.quiet()
        self.shot("진단서를 더한 안내서", "진단서의 병명이 약의 허가 효능에 있는지 견준 결과가 보인다.")

    def read_result(self):
        """안내서 화면에서 결과 값을 읽는다(결과 설명에 쓴다)."""
        self.result = self.pg.evaluate("""()=>{const g=window.__g||{},it=g.items||[],box=document.querySelector('#dxMatch');
          const hit=[...(box?box.querySelectorAll('.sent .tag'):[])].map(x=>x.textContent.trim());const base=n=>n.replace(/\\(.*?\\)/g,'').trim();
          return {items:it.map(x=>x.item_name),approval:(g.approval_notes||[]).map(n=>[n.title,n.drugs]),dx_known:!!(box&&box.innerText.trim()),
            dx_hit:it.map(x=>x.item_name).filter(n=>hit.includes(base(n))),dur:it.map(x=>[x.item_name,(x.dur_items||[]).filter(d=>d.applies&&!d.muted).map(d=>d.label)]),chat:null}}""")

    def flow_to(self, scr):
        self.pg.click(f'#flowBar [data-flow="{scr}"]')
        self.pg.wait_for_selector(f"#{scr}:not(.hide)", timeout=WAIT)
        self.quiet()

    def schedule(self):
        self.flow_to("sch")
        self.shot("복약 시간표", "처방 횟수에 맞춰 먹는 시간을 배치한다.")
        self.pg.evaluate("document.querySelector('#backGd').click()")  # 새 화면은 아래 메뉴로 옮겨 다녀 단추가 보이지 않는다

    def chat(self, step):
        pg = self.pg
        kind, _, arg = step.partition(":")
        pg.click('#flowBar [data-flow="chat"]')
        end = time.time() + 20
        while not self.vis("#chat") and not self.alerts and time.time() < end:
            pg.wait_for_timeout(150)
        if not self.vis("#chat"):
            self.shot("상담을 시작하지 못함", " ".join(self.alerts))
            return
        self.quiet()
        if kind == "free":
            pg.fill("#freeQ", arg)
            pg.click("#sendQ")
        else:
            pg.click(f'#chat .chip[data-c="{arg}"]')
        pg.wait_for_function("document.querySelector('#thread').innerText.trim()", timeout=WAIT)
        self.quiet()
        self.result["chat"] = pg.evaluate("""()=>{const t=document.querySelector('#thread'),c=[...t.querySelectorAll('.card')],b=c[1];if(!b)return null;
          const h=b.querySelector('h2').innerText;return {q:c[0].innerText.trim(),a:(b.querySelector('.sent')||{innerText:''}).innerText,status:h.includes('안전')?'REFUSED':h.includes('확인할 수 없')?'NO_EVIDENCE':'ANSWERED'}}""")
        self.shot("복약 상담", ("직접 입력: " + arg) if kind == "free" else "질문 버튼을 누른다.")

    def run(self):
        f = self.p["flow"]
        self.login()
        if self.p["care"]:
            self.care()
        if not self.upload() or not self.confirm():
            return "약을 읽지 못해 여기서 끝남"
        self.guide()
        if "upload_dx" in f:
            self.add_dx()
        self.read_result()
        if "schedule" in f:
            self.schedule()
        for s in f:
            if s.startswith(("free:", "chat:")):
                self.chat(s)
        return "끝까지 이용"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--round", default="1")
    ap.add_argument("--again", action="store_true")
    ap.add_argument("--theme", help="색 견본(예: lemon). 서비스 코드는 두고 theme_<이름>.css를 화면에 입혀 찍는다")
    a = ap.parse_args()
    cases = json.loads((WORK / "cases.json").read_text(encoding="utf-8"))
    only = set(a.only.split(",")) if a.only else None
    theme = (HERE / f"theme_{a.theme}.css").read_text(encoding="utf-8") if a.theme else None
    a.round += f"_{a.theme}" if a.theme else ""
    top = WORK / f"shots_{a.round}"
    bad = []
    with sync_playwright() as pw:
        try:
            br = pw.chromium.launch(channel=os.environ.get("CAP_CHANNEL", "chrome") or None)
        except Exception as e:
            sys.exit(f"크롬을 열지 못했어요. 맥에 Google Chrome이 설치되어 있는지 확인해 주세요.\n{str(e)[:300]}")
        for i, case in enumerate(cases, 1):
            pid = case["persona"]["id"]
            if only and pid not in only:
                continue
            out = top / pid
            if (out / "steps.json").exists() and not a.again:
                old = json.loads((out / "steps.json").read_text(encoding="utf-8"))
                if not old.get("error") and "result" in old:
                    continue
            out.mkdir(parents=True, exist_ok=True)
            t0 = time.time()
            cx = br.new_context(viewport={"width": 760, "height": 1000}, locale="ko-KR", color_scheme="light", reduced_motion="reduce")
            pg = cx.new_page()
            pg.set_default_timeout(WAIT)
            if theme:
                pg.add_init_script("addEventListener('DOMContentLoaded',()=>{const s=document.createElement('style');s.textContent=" + json.dumps(theme) + ";document.head.append(s)})")
            u, err, end = User(pg, case, i, out), None, ""
            try:
                end = u.run()
            except Exception as e:
                err = f"{type(e).__name__}: {str(e)[:400]}"
                try:
                    u.shot("캡처 중단", err)
                except Exception:
                    pass
                bad.append(pid)
            cx.close()
            (out / "steps.json").write_text(json.dumps({"id": pid, "steps": u.steps, "result": u.result, "end": end, "error": err, "seconds": round(time.time() - t0, 1)}, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"{pid} 화면 {len(u.steps)}장, {time.time() - t0:.0f}초{' · 중단: ' + err[:120] if err else ''}", flush=True)
        br.close()
    done = len(list(top.glob("*/steps.json")))
    sys.path.insert(0, str(HERE))
    from make_gallery import build
    build(a.round)
    print(f"끝. {done}명 저장: {top}" + (f"\n다시 필요한 사람: {','.join(bad)}" if bad else ""))


if __name__ == "__main__":
    main()
