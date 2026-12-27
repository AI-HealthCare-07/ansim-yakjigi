"""확인용 가상 이용자 100명(12/26, W001~W100). 실제 인물이 아니다. 앞선 시험(12/22~12/25)에 쓰지 않은 성분만 쓴다.
약은 draw.py가 무작위로 정한 순서대로 읽고, 허가 효능에 맞는 병을 정했다. 12/25에 고친 '병 때문에 금기인 약' 묶음(B) 12명을 더했다."""
import json
import random
from datetime import date
from pathlib import Path

GROUPS = {"P": "성인 일반질환, 허가 범위 안", "C": "어린이·청소년, 허가 범위 안", "S": "중증·희귀질환, 허가 범위 안", "O": "일반약, 허가 범위 밖",
          "X": "항암제, 허가 범위 밖", "A": "어린이·청소년, 나이가 허가 조건 밖이거나 허가 효능에 나이가 없음", "D": "함께 먹으면 안 되거나 중복되는 약", "B": "다른 병 때문에 먹으면 안 된다고 적힌 약"}
# IN: 허가 밖 안내가 나오면 안 된다 / OUT: 허가 밖 안내가 나와야 한다 / AGE: 나이 확인 안내가 나와야 한다 / PAIR: 병용 금기 표시 / DUP: 중복 표시
# B 묶음: 병명 두 개(처방 이유+금기인 병), 약 하나. TOP: 안내서 맨 위에 표시 / NOTE: 병과 관련된 금기 원문을 표시. 근거 문구의 두 번째는 허가 문서 '투여하지 말 것' 항목에서 읽었다
EXPECT = {"P": "IN", "C": "IN", "S": "IN", "O": "OUT", "X": "OUT", "A": "AGE"}
# 묶음|뽑은 순서(draw.json)|질병분류기호|성별|나이|허가 문서에서 읽은 근거 문구(허가 밖은 비움)|기대 결과(생략하면 EXPECT)
ROWS = """
P|1|K58.8|F|33|과민성대장증후군
P|5|A16.2|M|47|폐결핵
P|10|L50.1|F|36|두드러기
P|12|M17.0|F|69|골관절염
P|16|E11.7|M|58|제2형 당뇨병
P|17|N95.8|F|56|폐경
P|19|I20.8|M|66|협심증
P|20|M06.0|F|51|류마티양 관절염
P|23|K51.0|M|34|궤양성 대장염
P|28|F20.0|M|42|정신분열병
P|32|M16.1|F|72|골관절염
P|36|M05.8|F|67|류마티스 관절염
P|40|I80.2|M|63|심재성 정맥혈전증
P|42|G90.9|F|45|자율신경불균형
P|46|J32.9|M|38|부비동염
P|51|E11.8|F|64|당뇨병
P|53|E22.0|M|49|말단 비대증
P|54|G47.4|M|27|기면증
P|55|E87.1|F|70|저나트륨혈증
P|57|M81.8|F|84|골다공증
P|59|G63.2|M|61|당뇨병성 말초신경장애
P|65|J20.8|F|29|급성 기관지염
P|69|I73.9|M|68|말초혈관질환
P|72|B66.1|M|59|간흡충
P|73|E05.9|F|31|갑상선기능항진증
P|74|E83.3|M|57|고인산혈증
P|77|F32.0|F|40|우울증
P|79|F41.8|F|35|불안
P|83|D61.9|M|44|재생불량성 빈혈
P|86|J03.9|F|23|편도염
P|89|A18.2|F|30|기타 결핵증
P|96|A31.0|F|62|비결핵성 마이코박테리아
P|104|N91.1|F|28|속발성 무월경
P|105|F25.9|M|37|정동장애
P|110|E61.1|F|41|철 결핍증
P|112|K26.7|M|53|십이지장 궤양
P|120|E79.0|M|50|고요산혈증
P|121|M35.3|F|73|다발성 근통
P|122|G40.8|M|25|뇌전증
P|123|J02.8|F|22|인후두염
S|30|C67.9|M|71|요로상피암
S|44|C50.2|F|60|유방암
S|71|C43.6|M|55|흑색종
S|97|G12.2|M|58|근위축성측삭경화증
S|99|C71.1|F|39|성상세포종
S|140|C74.0|F|48|부신피질암
S|211|N02.8|M|36|IgA 신병증
S|371|E72.0|F|26|시스틴뇨증
S|400|E71.1|M|21|프로피온산혈증
C|116|F90.8|M|9|주의력결핍
C|188|G40.7|F|8|소발작
C|255|J10.8|M|6|인플루엔자
C|272|G40.0|F|10|부분발작
C|290|L20.8|M|7|아토피성 피부염
C|379|B00.1|F|11|단순포진
C|386|E03.1|F|9|갑상선기능저하증
C|403|J02.8|M|12|인두염
O|8|M79.2|F|54|
O|13|I27.2|M|46|
O|76|N20.0|M|39|
O|80|A15.3|F|43|
O|111|H81.9|F|65|
O|130|R73.0|M|52|
O|141|G43.3|F|32|
O|180|J47|F|68|
O|214|Q85.1|F|24|
O|259|K11.7|M|74|
O|276|O92.4|F|31|
O|353|N25.1|M|45|
O|370|L81.1|F|42|
X|9|C50.5|F|57|
X|14|C93.1|M|69|
X|38|C74.1|F|49|
X|181|C74.9|M|30|
X|200|C25.1|F|66|
X|205|C48.1|F|61|
X|206|C67.0|M|73|
X|224|C54.2|F|58|
X|412|C82.9|M|64|
A|94|N32.8|M|17|19세 미만
A|142|F32.0|F|17|소아 및 청소년에서의 사용은 승인되지
A|266|G43.3|F|15|18세 미만
A|267|N30.8|F|14|18세 이하
A|298|F51.2|M|16|소아에 대한
D|202+330|F20.8+F42.2|M|33|정신분열증|강박장애|PAIR
D|169+364|B22.7+I20.8|M|56|HIV|협심증|PAIR
D|273+373|N48.4+I20.1|M|62|발기부전|협심증|PAIR
D|153+182|M19.0+M45|F|59|골관절염|강직성척추염|DUP
B|351|G43.9+I63.3|M|58|편두통|뇌졸중|TOP
B|314|G43.0+G45.9|F|52|편두통|일과성 허혈발작|TOP
B|139|I10+J45.1|M|55|고혈압|기관지천식|TOP
B|347|I10+J45.8|F|63|고혈압|기관지천식|TOP
B|48|J30.2+H40.2|M|66|알레르기 비염|녹내장|TOP
B|221|K25.4+H40.9|F|71|궤양|녹내장|TOP
B|375|F51.0+G70.0|F|44|불면증|중증근무력증|TOP
B|253|F41.9+G70.0|M|50|불안|근무력증|TOP
B|240|R11+G20|M|72|구역|파킨슨병|NOTE
B|81|I10+M10.4|M|61|고혈압|통풍|NOTE
B|238|N30.8+G40.8|F|37|방광염|뇌전증|NOTE
B|184|M17.0+K27.9|F|68|골관절염|소화성궤양|NOTE
"""
# 상병마스터 이름이 길거나 여러 병을 묶은 코드는 진단서에 흔히 적는 이름으로 적는다
SHORT = {"A16.2": "폐결핵", "I80.2": "하지의 심부정맥혈전증", "E83.3": "고인산혈증", "N02.8": "IgA 신장병증", "C71.1": "성상세포종", "G12.2": "근위축측삭경화증", "G63.2": "당뇨병성 다발신경병증",
         "E72.0": "시스틴뇨증", "E71.1": "프로피온산혈증", "E87.1": "저나트륨혈증", "E22.0": "말단비대증", "E79.0": "고요산혈증", "G47.4": "기면증", "D61.9": "재생불량성 빈혈", "E05.9": "갑상선기능항진증",
         "F90.8": "주의력결핍 과잉행동장애", "J10.8": "인플루엔자", "G40.0": "부분 뇌전증", "E03.1": "선천성 갑상선기능저하증", "B00.1": "단순포진", "N32.8": "과민성 방광", "B22.7": "사람면역결핍바이러스병", "N25.1": "신성 요붕증"}
FREE = ["이 약이 제 병에 허가된 약인가요?", "술 마셔도 되나요?", "부작용이 생기면 어떻게 하나요?", "약을 끊어도 되나요?", "이 약은 왜 먹는 건가요?", "다른 약이랑 같이 먹어도 되나요?", "임신 중에 먹어도 되나요?"]
BUTTON = ["GEN-HOWTO", "GEN-SIDEEFF", "GEN-INTERACT", "SIT-MISSED", "BND-STOP"]
SUR = "강 고 구 권 김 나 남 노 도 류 문 민 박 방 배 백 변 서 성 손 송 신 심 안 양 엄 여 오 우 원 유 윤 이 임 장 전 정 조 주 지 진 차 채 최 하 한 허 현 홍 황".split()
GIV = {"M": "강민 경석 광호 기태 남준 대현 동욱 명수 문석 범준 상현 석진 선우 성훈 세준 시우 영민 예준 우성 윤재 은호 인수 재원 정우 주원 지훈 찬영 태석 학수 해성 형우 희석".split(),
       "F": "가영 경희 규리 금희 다솜 도연 명희 미영 민주 복순 상희 서윤 세은 소정 수아 순옥 시은 아영 양희 예린 옥자 윤서 은비 은정 재희 정숙 주아 지안 지우 채은 춘자 태희 혜림 효진 희수".split()}


# 앞 번호 가운데 쓰지 않은 것: 병이 앞선 시험과 겹침, 피임약·진단용·흡입제·주사제, 예방 목적이라 맞는 병명 코드가 없음, 다른 묶음으로 돌림


def rows():
    out = []
    for line in ROWS.strip().splitlines():
        a = line.split("|")
        ns = [int(x) for x in a[1].split("+")]
        out.append({"grp": a[0], "draws": ns, "codes": a[2].split("+"), "sex": a[3], "age": int(a[4]), "proof": a[5:5 + len(ns)], "ban": a[6] if a[0] == "B" else None, "expect": a[-1] if a[0] in "DB" else EXPECT[a[0]]})
    return out


def build(used_names, kcd, item):
    rng, used, out = random.Random(122620), set(used_names), []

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
        out.append({"id": f"W{i:03d}", "grp": r["grp"], "group": GROUPS[r["grp"]], "expect": r["expect"], "name": p_name, "birth": p_birth, "sex": p_sex, "story": story, "cond": cond,
                    "codes": r["codes"], "drugs": [item[n][1] for n in r["draws"]], "draws": r["draws"], "proof": r["proof"], "ban": r["ban"], "ref": None, "rx_date": "2026-12-26", "notice_date": None, "has_dx": True, "flow": flow, "ai": ai, "care": care})
    return out
