"""캡처한 화면을 사람마다 상황·처방약·진행 순서로 보는 페이지를 만든다. capture.py가 끝날 때 함께 실행된다.
결과: data/persona_test_1224/shots_<회차>/index.html (그림은 같은 폴더의 파일을 쓰므로 폴더째 옮긴다)"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CAP_ROOT") or Path(__file__).resolve().parents[2])
WORK = ROOT / "data/persona_test_1224"
PAGE = r'''<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>가상 이용자 100명 화면 캡처</title><style>
:root{color-scheme:light}*{box-sizing:border-box;min-width:0}body{margin:0;font:16px/1.6 "Apple SD Gothic Neo","Noto Sans KR",system-ui,sans-serif;color:#101418;background:#fff;display:grid;grid-template-columns:300px minmax(0,1fr);height:100vh}
nav{border-right:1px solid #dfe4e8;overflow:auto;padding:14px}nav input,nav select{width:100%;font:inherit;padding:7px 9px;border:1px solid #c5ccd2;margin-bottom:8px;background:#fff}nav button{display:block;width:100%;text-align:left;font:inherit;font-size:14.5px;line-height:1.4;padding:8px;border:0;border-bottom:1px solid #edf0f2;background:none;cursor:pointer}nav button[aria-current=true]{background:#101418;color:#fff}
main{overflow:auto;padding:22px 26px}h1{font-size:25px;line-height:1.3;margin:0 0 8px}h2{font-size:17px;margin:0 0 4px}.s{color:#5b6570;font-size:14.5px;margin:0}
.i{display:grid;grid-template-columns:1fr 1fr;gap:20px;padding:14px 0;border-block:1px solid #dfe4e8;margin:14px 0 20px}.i ul{margin:0;padding-left:1.2em}
.r{background:#f6f7f9;padding:14px 18px;margin:0 0 24px}.r dl{display:grid;grid-template-columns:9em minmax(0,1fr);gap:5px 14px;margin:8px 0 0}.r dt{font-weight:700}.r dd{margin:0}.r p{margin:12px 0 0;padding-top:10px;border-top:1px solid #dfe4e8}.r p b{display:block}.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:22px 18px}figure{margin:0}figcaption{min-height:5.6em}figcaption b{display:block;font-size:17px}.f{height:520px;overflow:auto;border:1px solid #c5ccd2;background:#f6f7f9}.f img{width:100%;display:block;cursor:zoom-in}
.m{display:flex;gap:8px;margin-bottom:12px}.m button,dialog button{font:inherit;padding:6px 14px;border:1px solid #101418;background:#fff;cursor:pointer}dialog{width:min(900px,96vw);height:94vh;padding:0;border:0}dialog img{width:100%;display:block}dialog div{position:sticky;top:0;background:#fff;padding:10px;display:flex;gap:8px;align-items:center;border-bottom:1px solid #dfe4e8}dialog b{flex:1}
@media(max-width:800px){body{display:block;height:auto}nav{border:0;max-height:38vh}.i{grid-template-columns:1fr}}
@media print{body{display:block;height:auto}nav,.m{display:none}main{overflow:visible}.g{display:block}.f{height:auto;overflow:visible}figure{break-before:page}}
</style></head><body><nav><input id="q" placeholder="이름·약·병명 찾기" aria-label="찾기"><select id="gr" aria-label="묶음"></select><div id="l"></div></nav><main id="m"></main><dialog id="d"><div><b id="dt"></b><button id="dp">이전</button><button id="dn">다음</button><button id="dx">닫기</button></div><img id="di" alt=""></dialog>
<script>const D=/*DATA*/;const E=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])),$=s=>document.querySelector(s);let C=D[0],K=0;
$('#gr').innerHTML='<option value="">전체 '+D.length+'명</option>'+[...new Set(D.map(x=>x.grp+' '+x.group))].sort().map(x=>`<option value="${x[0]}">${E(x)}</option>`).join('');
const vis=()=>{const q=$('#q').value.trim(),g=$('#gr').value;return D.filter(x=>(!g||x.grp===g)&&(!q||JSON.stringify([x.name,x.story,x.drugs]).includes(q)))};
const list=()=>{$('#l').innerHTML=vis().map(x=>`<button data-i="${x.id}" aria-current="${x===C}"><b>${x.id} ${E(x.name)}</b> ${E(x.short)}</button>`).join('')||'<p class="s">없음</p>'};
const show=()=>{const x=C;$('#m').innerHTML=`<div class="m"><button data-go="-1">이전 사람</button><button data-go="1">다음 사람</button></div><h1>${x.id} ${E(x.name)}</h1><p class="s">${E(x.grp+' '+x.group)} · 화면 ${x.steps.length}장 · ${E(x.error?'캡처 중단: '+x.error:x.end)}</p>
<div class="i"><div><h2>상황</h2><p style="margin:0">${E(x.story)}</p>${x.ev?`<p class="s">${E(x.ev)}</p>`:''}</div><div><h2>처방약</h2><ul>${x.drugs.map(d=>`<li>${E(d)}</li>`).join('')}</ul>${x.judge?`<p class="s">1차 시험의 승인 확인 안내 평가: ${E(x.judge)}</p>`:''}</div></div>
${x.ex?`<div class="r"><h2>서비스 결과</h2><dl>${x.ex.lines.map(([a,b])=>`<dt>${E(a)}</dt><dd>${E(b)}</dd>`).join('')}</dl>${x.ex.mean?`<p><b>결과의 의미</b> ${E(x.ex.mean)}</p>`:''}</div>`:''}<div class="g">${x.steps.map((s,i)=>`<figure><figcaption><b>${i+1}. ${E(s.title)}</b><span class="s">${E(s.note)}</span></figcaption><div class="f" tabindex="0"><img loading="lazy" data-k="${i}" src="${x.id}/${s.file}" alt="${x.id} ${E(s.title)} 화면"></div></figure>`).join('')}</div>`;$('#m').scrollTop=0;list();try{history.replaceState(null,'','#'+x.id)}catch(e){}};
const big=()=>{const s=C.steps[K];$('#di').src=C.id+'/'+s.file;$('#di').alt=s.title;$('#dt').textContent=`${C.id} ${K+1}/${C.steps.length} ${s.title}`;$('#d').scrollTop=0;if(!$('#d').open)$('#d').showModal()};
$('#l').onclick=e=>{const b=e.target.closest('button');if(b){C=D.find(x=>x.id===b.dataset.i);show()}};$('#q').oninput=$('#gr').onchange=list;
$('#m').onclick=e=>{const g=e.target.dataset.go,k=e.target.dataset.k;if(g){const v=vis().includes(C)?vis():D;C=v[(v.indexOf(C)+ +g+v.length)%v.length];show()}else if(k!==undefined){K=+k;big()}};
const mv=n=>{K=Math.max(0,Math.min(C.steps.length-1,K+n));big()};$('#dp').onclick=()=>mv(-1);$('#dn').onclick=()=>mv(1);$('#dx').onclick=()=>$('#d').close();addEventListener('keydown',e=>{if($('#d').open){if(e.key==='ArrowRight')mv(1);if(e.key==='ArrowLeft')mv(-1)}});
C=D.find(x=>'#'+x.id===location.hash)||D[0];show();</script></body></html>'''
JUDGE = {"ok": "의도대로 안내", "miss": "승인 확인 안내 없음", "combo": "병용 조합 미반영", "name": "병명 표기 차이", "stage": "치료 단계 미구분", "read": "약 이름 못 읽음"}


def build(rnd="1"):
    top = WORK / f"shots_{rnd}"
    ev = WORK / "evaluated.json"
    judge = {r["id"]: r["ev"] for r in json.loads(ev.read_text(encoding="utf-8"))} if ev.exists() else {}
    rep = WORK / "report_data.json"
    recs = {r["id"]: r for r in json.loads(rep.read_text(encoding="utf-8"))} if rep.exists() else {}
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from explain import explain
    data = []
    for c in json.loads((WORK / "cases.json").read_text(encoding="utf-8")):
        p, f = c["persona"], top / c["persona"]["id"] / "steps.json"
        if not f.exists():
            continue
        s, e, o = json.loads(f.read_text(encoding="utf-8")), c.get("evidence"), p["care"] or p
        txt = " · ".join(str(e[k]) for k in ("disease", "regimen", "target", "result", "reason") if e.get(k)) if e else ""
        r = recs.get(p["id"])
        res = s.get("result") or {"items": [], "approval": [], "dx_known": False, "dx_hit": [], "dur": [], "chat": None}
        r = r if "result" in s and not s["error"] else None  # 결과 값을 읽지 않은 캡처에는 설명을 붙이지 않는다
        data.append({"ex": explain(r, res, judge.get(p["id"]) if rnd.split("_")[0] == "1" else None) if r else None, "id": p["id"], "grp": p["grp"], "group": p["group"], "name": o["name"] + (f" (이용: {p['name']})" if p["care"] else ""), "story": p["story"], "short": " + ".join(p["drugs"]),
                     "drugs": [f"{t['printed_name']} · 1회 {t['dose']}, 하루 {t['times']}회, {t['days']}일" for t in c["truth"]], "ev": f"{e['source']} {e['no']}번: {txt}" if e else "",
                     "judge": JUDGE.get(judge.get(p["id"]), "") if rnd.split("_")[0] == "1" else "", "steps": s["steps"], "end": s["end"], "error": s["error"]})
    if not data:
        return None
    out = top / "index.html"
    out.write_text(PAGE.replace("/*DATA*/", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")), encoding="utf-8")
    print(f"모음 페이지: {out} ({len(data)}명, 화면 {sum(len(d['steps']) for d in data)}장)")
    return out


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "1")
