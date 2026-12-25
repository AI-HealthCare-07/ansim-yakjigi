"""시연 전용 가상 인물 서류 만들기(12/17, 12/21 가족·돌봄 인물 2명 추가). 실존하지 않는 이름·생년월일, 공개 약 이름만 쓴다.
시험 세트(tune·holdout)와 무관하다. 출력: data/demo_persona/<id>_{rx,bag,dx}.png (git 제외)
  python3 scripts/make_demo_persona.py
"""
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS = [("/System/Library/Fonts/AppleSDGothicNeo.ttc", 0), ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 1)]
OUT = Path("data/demo_persona")

PERSONAS = [
    {"id": "A_noai", "name": "한소망", "rrn": "571203-2******", "sex": "여", "age": 69, "clinic": "(가상)새봄내과의원",
     "pharm": "(가상)햇살약국", "date": "2026-12-16", "dx": [("J00", "급성 비인두염[감기]"), ("I10", "본태성(일차성) 고혈압")],
     "doctor": "윤가람", "opinion": ["상기 환자는 콧물·인후통으로 내원하여 급성 비인두염으로 진단함.", "고혈압으로 지속 치료 중이며 혈압약을 계속 복용함."],
     "drugs": [("타이레놀정500밀리그람", "1정", 3, 5, "식후 30분"), ("페니라민정2밀리그램", "1정", 3, 5, "식후 30분"),
               ("노바스크정5밀리그램", "1정", 1, 30, "아침 식후")]},
    {"id": "A2_heart", "name": "한소망", "rrn": "571203-2******", "sex": "여", "age": 69, "clinic": "(가상)한빛순환기내과의원",
     "pharm": "(가상)햇살약국", "date": "2026-12-18", "dx": [("I49.9", "상세불명의 심장부정맥"), ("I10", "본태성(일차성) 고혈압")],
     "doctor": "김다솜", "opinion": ["상기 환자는 두근거림으로 내원하여 심전도 검사상 부정맥으로 진단함.", "고혈압약은 계속 복용하며 부정맥약을 추가함."],
     "drugs": [("소타론정(소타롤염산염)", "1정", 2, 30, "아침·저녁 식후"), ("노바스크정5밀리그램", "1정", 1, 30, "아침 식후")]},
    {"id": "C_young", "name": "양현우", "rrn": "900315-1******", "sex": "남", "age": 36, "clinic": "(가상)바른정형외과의원",
     "pharm": "(가상)초록약국", "date": "2026-12-18", "dx": [("M54.5", "요통"), ("K29.7", "상세불명의 위염")],
     "doctor": "한누리", "opinion": ["상기 환자는 허리 통증으로 내원하여 요통으로 진단함.", "진통소염제 복용 중 속쓰림이 있어 위염약을 함께 처방함."],
     "drugs": [("쎄레브렉스캡슐200밀리그램", "1캡슐", 1, 7, "아침 식후"), ("무코스타정100밀리그램", "1정", 3, 7, "식후 30분"),
               ("지르텍정10밀리그램", "1정", 1, 7, "취침 전")]},
    {"id": "B_ai", "name": "도하늘", "rrn": "621203-1******", "sex": "남", "age": 64, "clinic": "(가상)푸른숲가정의학과의원",
     "pharm": "(가상)바른약국", "date": "2026-12-16", "dx": [("E78.5", "고지혈증"), ("J30.4", "상세불명의 알레르기비염")],
     "dx_doc": [("E78.0", "순수 고콜레스테롤혈증"), ("J30.2", "기타 계절알레르기비염")],  # 진단서는 처방전(상세불명)보다 구체적인 병명
     "doctor": "서다온", "opinion": ["상기 환자는 혈액검사상 LDL-콜레스테롤이 높아 순수 고콜레스테롤혈증으로 진단함.", "봄·가을에 콧물·재채기가 반복되어 계절알레르기비염으로 치료함."],
     "drugs": [("리피토정10밀리그램", "1정", 1, 30, "저녁 식후"), ("지르텍정10밀리그램", "1정", 1, 7, "취침 전")]},
    # 12/21 가족·돌봄 시연: 아이(법정대리인 등록), 피후견인(후견인 등록). 한소망은 '휴대폰 없는 가족', 도하늘은 '함께 보기'로 다시 쓴다.
    {"id": "D_child", "name": "양서윤", "rrn": "190508-4******", "sex": "여", "age": 7, "clinic": "(가상)해맑은소아청소년과의원",
     "pharm": "(가상)초록약국", "date": "2026-12-21", "dx": [("J06.9", "상세불명의 급성 상기도감염")],
     "doctor": "문하은", "opinion": ["상기 환아는 발열·기침으로 내원하여 급성 상기도감염으로 진단함.", "해열제와 기침약을 3일간 처방함."],
     "drugs": [("부루펜시럽(이부프로펜)", "5mL", 3, 3, "식후 30분"), ("코푸시럽", "4mL", 3, 3, "식후 30분")]},
    {"id": "E_ward", "name": "백순자", "rrn": "410214-2******", "sex": "여", "age": 85, "clinic": "(가상)늘봄신경과의원",
     "pharm": "(가상)햇살약국", "date": "2026-12-21", "dx": [("G30.9", "상세불명의 알츠하이머병"), ("I10", "본태성(일차성) 고혈압")],
     "doctor": "정이안", "opinion": ["상기 환자는 기억력 저하로 내원하여 알츠하이머병으로 진단함.", "보호자(성년후견인) 동반 하에 약을 계속 복용함."],
     "drugs": [("아리셉트정5밀리그램(도네페질)", "1정", 1, 30, "취침 전"), ("노바스크정5밀리그램", "1정", 1, 30, "아침 식후")]},
    # 12/25: 식약처 금기 조합 자료(DUR)에는 없고 허가 문서에만 적힌 병용 금기 시연
    {"id": "F_pair", "name": "임민준", "rrn": "841203-1******", "sex": "남", "age": 42, "clinic": "(가상)맑은숲내과의원",
     "pharm": "(가상)바른약국", "date": "2026-12-24", "dx": [("B35.1", "손발톱백선"), ("E78.0", "순수 고콜레스테롤혈증")],
     "doctor": "차은솔", "opinion": ["상기 환자는 발톱 변색과 두꺼워짐으로 내원하여 손발톱백선으로 진단함.", "고콜레스테롤혈증으로 콜레스테롤약을 계속 복용 중임."],
     "drugs": [("이트랄정(이트라코나졸고체분산체)", "2정", 1, 28, "아침 식후"), ("에이프로젠심바스타틴정20밀리그램", "1정", 1, 30, "저녁 식후")]},
]


def font(size):
    for p, i in FONTS:
        if os.path.exists(p):
            return ImageFont.truetype(p, size, index=i)
    raise SystemExit("한글 글꼴 없음")


def rx(p):
    im = Image.new("RGB", (1240, 1100), "white")
    d, f, b = ImageDraw.Draw(im), font(30), font(46)
    d.text((470, 40), "처 방 전", font=b, fill="black")
    rows = [f"교부 연월일 {p['date']}", f"환자 성명 {p['name']}", f"주민등록번호 {p['rrn']}", f"의료기관 {p['clinic']}",
            "질병분류기호 " + ", ".join(c for c, _ in p["dx"])]
    y = 130
    for t in rows:
        d.text((80, y), t, font=f, fill="black")
        y += 50
    y += 20
    d.line((70, y, 1170, y), fill="black", width=2)
    y += 15
    for x, t in ((80, "처방 의약품의 명칭"), (560, "1회 투약량"), (740, "1일 투여횟수"), (930, "총 투약일수"), (1080, "용법")):
        d.text((x, y), t, font=f, fill="black")
    y += 55
    for n, dose, tm, days, how in p["drugs"]:
        for x, t in ((80, n), (590, dose), (790, f"{tm}회"), (960, f"{days}일"), (1060, how)):
            d.text((x, y), t, font=f, fill="black")
        y += 60
    d.line((70, y, 1170, y), fill="black", width=2)
    d.text((80, y + 30), "사용기간 교부일로부터 3일간", font=f, fill="black")
    d.text((80, y + 90), "가상 시연 문서입니다(실제 환자·처방이 아님).", font=font(24), fill="gray")
    return im


def bag(p):
    im = Image.new("RGB", (900, 1000), "white")
    d, f = ImageDraw.Draw(im), font(30)
    y = 40
    for t in (p["pharm"], "복약 안내 · 약봉투", f"성명 {p['name']}({p['sex']}/{p['age']}세)", f"조제일 {p['date']} 조제약사 (가상)",
              f"병원 {p['clinic']}"):
        d.text((60, y), t, font=f, fill="black")
        y += 50
    y += 20
    for n, dose, tm, days, how in p["drugs"]:
        d.text((60, y), n, font=font(32), fill="black")
        d.text((60, y + 45), f"1회{dose}·하루{tm}번·{days}일분", font=f, fill="black")
        d.text((60, y + 90), f"복용:{how}", font=f, fill="black")
        y += 150
    d.text((60, y + 20), "가상 시연 문서입니다(실제 환자·처방이 아님).", font=font(22), fill="gray")
    return im


def dx(p):
    """진단서: 병명·상병코드·소견. 처방전과 같은 병명(시연에서 병명↔허가 효능 연결 확인용)."""
    im = Image.new("RGB", (1240, 1300), "white")
    d, f, b = ImageDraw.Draw(im), font(30), font(46)
    d.text((500, 40), "진 단 서", font=b, fill="black")
    y = 140
    for t in (f"환자 성명 {p['name']}", f"주민등록번호 {p['rrn']}", f"성별 {p['sex']}  나이 {p['age']}세"):
        d.text((80, y), t, font=f, fill="black")
        y += 50
    y += 20
    d.line((70, y, 1170, y), fill="black", width=2)
    y += 20
    for i, (c, n) in enumerate(p.get("dx_doc") or p["dx"]):
        d.text((80, y), f"{'(주)상병' if i == 0 else '(부)상병'} [{c}] {n}", font=f, fill="black")
        y += 55
    d.text((80, y), "임상적 추정 ■ 최종 진단", font=f, fill="black")
    y += 55
    d.text((80, y), f"발병일 미상   진단일 {p['date']}", font=f, fill="black")
    y += 70
    d.text((80, y), "치료 내용 및 향후 치료에 대한 소견", font=f, fill="black")
    y += 50
    for t in p["opinion"]:
        d.text((100, y), t, font=f, fill="black")
        y += 48
    y += 30
    d.line((70, y, 1170, y), fill="black", width=2)
    y += 25
    for t in ("용도 제출용", f"발행일 {p['date']}", f"의료기관 {p['clinic']}", f"의사 {p['doctor']} (면허번호 가상-00000)"):
        d.text((80, y), t, font=f, fill="black")
        y += 50
    d.text((80, y + 30), "가상 시연 문서입니다(실제 환자·진단이 아님).", font=font(24), fill="gray")
    return im


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for p in PERSONAS:
        rx(p).save(OUT / f"{p['id']}_rx.png")
        bag(p).save(OUT / f"{p['id']}_bag.png")
        dx(p).save(OUT / f"{p['id']}_dx.png")
        print(p["id"], p["name"], p["rrn"][:6], [x[0] for x in p["drugs"]])
