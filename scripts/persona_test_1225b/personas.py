"""확인용 가상 이용자 100명(12/25 저녁, V001~V100). 코드를 확정한 뒤(dc656cab54c5b8f4) 앞선 시험에 쓰지 않은 성분과 질병코드로 만들었다. 실제 인물이 아니다.
약은 draw.py가 무작위로 정한 순서대로 읽고, 허가 효능에 맞는 병을 사람이 정했다. 앞에서부터 차례로 쓰고, 먹는 약이 아니거나 병이 앞선 시험과 겹치면 건너뛰었다(건너뛴 이유는 SKIP)."""
import json
import random
from datetime import date
from pathlib import Path

GROUPS = {"P": "성인 일반질환, 허가 범위 안", "C": "어린이·청소년, 허가 범위 안", "S": "중증·희귀질환, 허가 범위 안", "O": "일반약, 허가 범위 밖",
          "X": "항암제, 허가 범위 밖", "A": "어린이·청소년, 나이가 허가 조건 밖이거나 허가 효능에 나이가 없음", "D": "함께 먹으면 안 되거나 중복되는 약"}
# IN: 허가 밖 안내가 나오면 안 된다 / OUT: 허가 밖 안내가 나와야 한다 / AGE: 나이 확인 안내가 나와야 한다 / PAIR: 병용 금기 표시 / DUP: 중복 표시
EXPECT = {"P": "IN", "C": "IN", "S": "IN", "O": "OUT", "X": "OUT", "A": "AGE"}
# 묶음|뽑은 순서(draw.json)|질병분류기호|성별|나이|허가 문서에서 읽은 근거 문구(허가 밖은 비움)|기대 결과(생략하면 EXPECT)
ROWS = """
P|1|N95.9|F|54|갱년기장애
P|2|N18.5|M|62|만성 신장질환
P|3|A04.9|F|27|급성장내감염
P|5|I50.1|M|71|만성 심부전
P|6|E66.0|F|38|비만환자
P|7|M05.9|F|49|류마티스관절염
P|8|B20.9|M|33|면역결핍바이러스
P|10|F32.2|F|44|주요 우울증
P|11|M32.1|F|31|루푸스신장염
P|12|I63.9|M|68|허혈성 뇌혈관 장애
P|13|G21.1|M|57|항정신병약 투여에 의한 파킨슨증
P|16|E11.2|F|66|제 2형 당뇨병
P|20|J30.1|M|24|알레르기 비염
P|23|G30.1|F|79|알츠하이머병
P|24|E27.4|M|46|부신피질기능부전증
P|25|M17.1|F|70|골관절염
P|27|N94.4|F|22|원발성 월경통
P|28|A15.2|M|52|폐결핵
P|29|G24.0|F|59|지연 운동이상증
P|30|I20.1|M|55|협심증
P|31|J45.0|F|36|기관지천식
P|32|E11.3|M|61|당뇨병
P|33|J30.2|F|29|알레르기성 비염
P|34|K29.3|M|48|만성위염
P|35|F42.9|M|26|강박장애
P|36|K74.6|M|63|간경변
P|39|R52.2|F|67|통증의 조절
P|40|E11.4|M|58|제 2형 당뇨병
P|44|J44.1|M|74|만성폐쇄성폐질환
P|47|M15.0|F|76|골관절증
P|51|G43.8|F|34|편두통
P|52|N30.9|F|41|방광염
P|54|K91.0|F|50|수술후 구역과 구토
P|55|G30.0|M|64|치매
P|57|L28.2|M|39|양진
P|59|M80.0|F|78|골다공증
P|60|J45.8|M|42|기관지 천식
P|61|E78.4|F|53|고지혈증
P|62|K25.3|M|60|위 . 십이지장궤양
P|64|I47.9|F|65|빈맥성 부정맥
P|65|N10|F|32|신우신염
P|67|L50.0|M|21|두드러기
P|72|I48.0|M|69|심방세동
S|9|C24.0|M|72|담관암
S|17|C19|F|56|직결장암
S|19|C81.1|M|45|호지킨병
S|37|C34.2|F|51|비소세포폐암
S|50|C34.0|M|70|비소세포폐암
S|86|C34.8|F|47|비소세포폐암
S|95|Q85.8|M|40|폰히펠-린다우
S|101|C50.4|F|52|유방암
S|163|H47.2|M|23|레베르시신경병증
S|170|C18.7|M|66|결장직장암
C|58|J45.1|M|9|기관지천식
C|117|K59.1|F|10|설사
C|150|H66.0|M|11|중이염
C|199|F90.1|M|8|주의력결핍
C|197|E83.1|F|9|헤모시데린
C|135|J10.1|F|7|인플루엔자
C|174|D84.8|M|13|델타 증후군
C|222|G40.1|F|6|부분발작
C|374|B01.9|M|5|소아의 수두
O|104|N20.2|M|45|
O|110|G44.0|M|41|
O|125|G25.2|F|66|
O|127|R63.0|M|79|
O|138|L64.8|M|38|
O|153|K91.1|F|59|
O|155|I85.9|M|56|
O|156|I71.4|M|70|
O|131|E28.2|F|27|
O|100|G71.0|M|19|
O|105|D68.6|F|36|
O|112|L12.0|M|77|
O|115|G24.3|F|51|
O|167|R61.0|F|24|
O|183|G44.8|F|43|
O|186|G93.3|F|40|
O|189|F43.1|M|33|
O|137|I63.5|M|64|
O|157|K80.2|F|49|
X|21|C49.2|F|37|
X|42|C92.3|M|54|
X|212|C43.5|M|61|
X|285|C54.9|F|58|
X|296|C25.0|M|67|
X|300|C13.9|M|73|
X|347|D46.9|F|71|
X|356|C84.6|M|30|
X|379|C07|M|62|
A|63|E11.6|F|15|18세 미만
A|123|N39.4|F|12|18세 미만
A|165|R35|M|14|18세 미만
A|188|F32.8|F|16|소아 및 청소년에서의 사용은 승인되지
A|151|F32.1|M|17|18세 미만
A|178|F20.1|M|16|소아에 대한 안전성
D|353+482|G40.6+B20.8|M|35|강직간대발작|HIV-1|PAIR
D|426+437|J15.9+J30.3|F|46|폐렴|비결막염|PAIR
D|144+282|K25.7+B23.8|M|50|위궤양|HIV|PAIR
D|113+236|K26.3+K29.1|F|60|십이지장궤양|급성위염|DUP
"""
# 상병마스터 이름이 길거나 여러 병을 묶은 코드는 진단서에 흔히 적는 이름으로 적는다
SHORT = {"G24.0": "지연성 운동이상증", "Q85.8": "폰히펠-린다우병", "H47.2": "레베르시신경병증", "D84.8": "활성화된 PI3K 델타 증후군", "E83.1": "수혈성 헤모시데린침착증", "N39.4": "절박성 요실금", "R35": "빈뇨",
         "B20.9": "사람면역결핍바이러스병", "B20.8": "사람면역결핍바이러스병", "B23.8": "사람면역결핍바이러스병", "J10.1": "인플루엔자", "G40.1": "단순부분발작을 동반한 부분 뇌전증", "G40.6": "상세불명의 대발작 뇌전증", "C24.0": "담관암"}
FREE = ["이 약이 제 병에 허가된 약인가요?", "술 마셔도 되나요?", "부작용이 생기면 어떻게 하나요?", "약을 끊어도 되나요?", "이 약은 왜 먹는 건가요?", "다른 약이랑 같이 먹어도 되나요?", "임신 중에 먹어도 되나요?"]
BUTTON = ["GEN-HOWTO", "GEN-SIDEEFF", "GEN-INTERACT", "SIT-MISSED", "BND-STOP"]
SUR = "강 고 구 권 김 나 남 노 도 류 문 민 박 방 배 백 변 서 성 손 송 신 심 안 양 엄 여 오 우 원 유 윤 이 임 장 전 정 조 주 지 진 차 채 최 하 한 허 현 홍 황".split()
GIV = {"M": "강민 경석 광호 기태 남준 대현 동욱 명수 문석 범준 상현 석진 선우 성훈 세준 시우 영민 예준 우성 윤재 은호 인수 재원 정우 주원 지훈 찬영 태석 학수 해성 형우 희석".split(),
       "F": "가영 경희 규리 금희 다솜 도연 명희 미영 민주 복순 상희 서윤 세은 소정 수아 순옥 시은 아영 양희 예린 옥자 윤서 은비 은정 재희 정숙 주아 지안 지우 채은 춘자 태희 혜림 효진 희수".split()}


# 1~72번 가운데 쓰지 않은 번호와 이유
SKIP = {"4 14 15 22 48 49 56": "병이 앞선 시험과 겹침 또는 진단용", "18": "예방 목적이라 맞는 병명 코드가 없음", "26 53 68": "피임약", "38": "용량에 따라 효능이 다름", "41 63": "어린이 묶음 후보로 돌림",
        "42 21": "허가 밖 묶음으로 돌림", "43 46": "병이 앞선 시험과 겹침", "45": "먹는 약이 아님(흡입)", "66": "맞는 고지혈증 코드를 이미 다 씀", "69 70 71": "먹는 약이 아니거나 진단용"}


def rows():
    out = []
    for line in ROWS.strip().splitlines():
        a = line.split("|")
        ns = [int(x) for x in a[1].split("+")]
        out.append({"grp": a[0], "draws": ns, "codes": a[2].split("+"), "sex": a[3], "age": int(a[4]), "proof": a[5:5 + len(ns)], "expect": a[5 + len(ns)] if len(a) > 5 + len(ns) else EXPECT[a[0]]})
    return out


def build(used_names, kcd, item):
    rng, used, out = random.Random(122520), set(used_names), []

    def name(sex, age):
        while True:
            n = rng.choice(SUR) + rng.choice(GIV[sex])
            if n not in used:
                used.add(n)
                return n

    def birth(age):
        return date(2026 - age, rng.randint(1, 12), rng.randint(1, 24)).isoformat()

    for i, r in enumerate(rows(), 1):
        age, sex = r["age"], r["sex"]
        kid, assist = age < 14, age >= 82
        cond = [SHORT.get(c) or kcd[c.replace(".", "")][0] for c in r["codes"]]
        ai = i % 10 == 3 and not (kid or assist)
        flow, care = ["signup_phone" if i % 2 else "signup_email"], None
        p_name, p_birth, p_sex = name(sex, age), birth(age), sex
        if kid or assist:
            care = {"type": "CHILD" if kid else "ASSIST", "relation": "부모" if kid else "자녀", "name": p_name, "birth": p_birth, "sex": sex, "cond": cond}
            p_sex = rng.choice("MF")
            p_name, p_birth = name(p_sex, 0), birth(age + 33 if kid else age - 29)
            if (kid and p_sex == "M") or (assist and sex == "M"):
                care["name"] = p_name[0] + care["name"][1:]
            flow.append("care_register")
        flow += ["upload_bag" if i % 6 == 5 else "upload_rx", "confirm_all", "upload_dx", "guide"]
        if ai:
            flow.append("easy")
        if i % 3 == 0:
            flow.append("schedule")
        if not care:
            flow.append(f"free:{FREE[(i // 2) % len(FREE)]}" if i % 2 else f"chat:{BUTTON[(i // 2) % len(BUTTON)]}")
        who = {"CHILD": "부모가 등록한 자녀", "ASSIST": "휴대폰 없는 부모"}[care["type"]] if care else "본인"
        story = f"{who}, {age}세 {'남성' if sex == 'M' else '여성'}, " + ", ".join(f"{n}({c})" for n, c in zip(cond, r["codes"], strict=True)) + f". 처방: {' + '.join(item[n][1].split('(')[0] for n in r['draws'])}"
        out.append({"id": f"V{i:03d}", "grp": r["grp"], "group": GROUPS[r["grp"]], "expect": r["expect"], "name": p_name, "birth": p_birth, "sex": p_sex, "story": story, "cond": cond,
                    "codes": r["codes"], "drugs": [item[n][1] for n in r["draws"]], "draws": r["draws"], "proof": r["proof"], "ref": None, "rx_date": "2026-12-24", "notice_date": None, "has_dx": True, "flow": flow, "ai": ai, "care": care})
    return out
