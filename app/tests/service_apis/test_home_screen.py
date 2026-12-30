"""홈 화면에 추가(12/24): 설정 파일과 아이콘이 있고, 정해 둔 파일만 내준다."""

import asyncio
import json
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.apis.v1.home_routers import ICON_DIR, ICONS, MANIFEST, icon, manifest

ROOT = Path(__file__).resolve().parents[3]


def test_manifest_points_to_existing_icons():
    body = json.loads(asyncio.run(manifest()).body)
    assert body["start_url"] == "/app" and body["display"] == "standalone" and body["short_name"] == "복약이"
    assert all((ICON_DIR / i["src"].rsplit("/", 1)[1]).is_file() for i in MANIFEST["icons"])
    assert all((ICON_DIR / n).read_bytes()[:4] == b"\x89PNG" for n in ICONS)


def test_only_listed_icons_are_served():
    assert asyncio.run(icon("icon-192.png")).media_type == "image/png"
    for bad in ("../review.html", "review.html", ".env"):
        with pytest.raises(HTTPException):
            asyncio.run(icon(bad))


def test_page_links_manifest_and_router_is_registered():
    html = (ROOT / "app/static/review.html").read_text(encoding="utf-8")
    assert "/api/v1/home/manifest.json" in html and "홈 화면에 추가하기" in html
    assert "include_router(home_router)" in (ROOT / "app/apis/v1/__init__.py").read_text(encoding="utf-8")


def test_bottom_menu_shows_one_screen_only():
    """시간표에서 안내서나 상담을 눌러도 화면이 안 바뀌던 문제(12/28). 아래 메뉴는 한 화면만 남기는 navTo를 거친다."""
    from pathlib import Path
    html = Path("app/static/review.html").read_text(encoding="utf-8")
    assert "const go=()=>navTo(el.dataset.flow)" in html and "showOnly(ok?id:from)" in html


def test_first_screen_takes_prescription_and_diagnosis_together():
    """첫 화면에서 처방전과 진단서를 함께 고른다(12/28). 진단서 칸은 파일을 고르기 전부터 보인다."""
    from pathlib import Path
    html = Path("app/static/review.html").read_text(encoding="utf-8")
    assert '<div id="pick2" class="pick2">' in html and "splitPick();pickDraw()" in html


def test_voice_tells_the_most_urgent_first():
    """음성은 금기와 응급을 먼저 짧게 말하고, 그 다음에 처음부터 차례로 안내한다(12/28)."""
    from pathlib import Path
    html = Path("app/static/review.html").read_text(encoding="utf-8")
    body = html[html.index("function speakText(g){"):]
    order = ["가장 중요한 내용부터", "함께 드시면 안 되는 약입니다", "모든 약에 공통되는 안내입니다.", "여기까지가 가장 중요한 내용입니다", "처방받으신 약은 모두"]
    assert [body.index(k) for k in order] == sorted(body.index(k) for k in order)


def test_approval_check_is_emphasized_on_every_screen():
    """허가·승인을 확인할 약은 안내서, 시간표, 상담에 같은 강조 상자로 보인다(12/28)."""
    from pathlib import Path
    html = Path("app/static/review.html").read_text(encoding="utf-8")
    assert html.count("aprDiv(window.__g||{})") == 2 and "[aprDiv(g,true)]" in html
    assert "병원과 약국에 꼭 확인하세요" in html and "승인 여부를 판정하지 않고" in html


def test_each_document_keeps_its_own_diagnoses():
    """서류가 바뀌면 앞 서류의 병명과 추가한 약을 비운다(12/28)."""
    from pathlib import Path
    html = Path("app/static/review.html").read_text(encoding="utf-8")
    assert "function docSync(){if(MEMDOC===DOC)return;" in html
    for f in ("load", "openGuide", "openSchedule", "openChat", "restoreExtra", "restoreDx", "restoreDxf"):
        head = html[html.index(f"function {f}(){{"):][:60]
        assert "docSync();" in head, f


def test_nested_parentheses_are_removed_from_drug_names():
    """'소라닙정200밀리그램(소라페닙토실레이트(미분화))'에서 닫는 괄호가 남아 '소라닙정200밀리그램)'으로 보이던 문제(12/28)."""
    from app.services.chat_builder import PAREN_RE
    from app.services.guide_builder import PAREN_RE_G
    for pat in (PAREN_RE, PAREN_RE_G):
        assert pat.sub("", "소라닙정200밀리그램(소라페닙토실레이트(미분화))") == "소라닙정200밀리그램"
        assert pat.sub("", "이트랄정(이트라코나졸고체분산체)") == "이트랄정"


def test_voice_hint_has_no_health_info_and_yields_to_guide():
    """안내서를 열 때 하는 말에는 약·병 이름을 넣지 않고, [안내 듣기]를 누르면 바로 안내서를 읽는다."""
    from pathlib import Path
    html = Path("app/static/review.html").read_text(encoding="utf-8")
    hint = html[html.index("function voiceHint(){") : html.index("function hintStop(){")]
    assert "안내 듣기를 눌러 주세요" in hint
    assert "__g" not in hint and "speakText" not in hint
    assert '$("#showGuide").onclick=async()=>{voiceHint();' in html
    speak = html[html.index("function speak(g){") :][:500]
    assert speak.index("hintStop()") < speak.index("y.speaking||y.pending")


def test_voice_choice_comes_before_listening_and_keeps_natural_speed():
    """목소리는 [안내 듣기]보다 먼저 고르고, 기본 음질 목소리는 빠르기를 바꾸지 않아 울리지 않게 한다(12/29)."""
    from pathlib import Path
    html = Path("app/static/review.html").read_text(encoding="utf-8")
    box = html[html.index('<section class="voice"'):]
    assert box.index('id="voKind"') < box.index('id="readIt"')
    assert "vRate=()=>voiceSlow()&&vBest(voicePick().v)?.9:1" in html
    assert "u.pitch" not in html and "u.rate=.9" not in html


def test_signup_password_is_separate_and_confirmed():
    """가입 비밀번호는 로그인 칸과 따로 받고 한 번 더 확인하며, 로그인과 가입을 오가면 비운다(12/30)."""
    from pathlib import Path
    html = Path("app/static/review.html").read_text(encoding="utf-8")
    assert 'id="aPwNew" type="password" autocomplete="new-password"' in html
    assert 'id="aPwNew2" type="password" autocomplete="new-password"' in html
    assert 'if(p!==$("#aPwNew2").value)return' in html
    assert 'const password=$(UP?"#aPwNew":"#aPw").value' in html
    assert "if(up!==UP){pwClear();" in html
    assert 'sessionStorage.setItem("ansim_out","1")' in html
