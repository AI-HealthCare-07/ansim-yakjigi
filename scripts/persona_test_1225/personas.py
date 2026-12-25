"""가상 이용자 100명(12/25, U001~U100): 앞선 시험(12/22~12/24)에 나오지 않은 질병과 약으로 새로 구성했다. 실제 인물이 아니다.
질병코드와 성분은 이 시험 안에서도 겹치지 않는다. 기대 결과(EXPECT)는 식약처 허가 효능 원문을 읽고 시험을 실행하기 전에 정했다."""
import json
import random
from datetime import date
from pathlib import Path

GROUPS = {"P": "성인 일반질환, 허가 범위 안", "C": "어린이·청소년, 허가 범위 안", "S": "중증·희귀질환, 허가 범위 안", "O": "일반약, 허가 범위 밖",
          "X": "항암제, 허가 범위 밖", "A": "어린이·청소년, 나이가 허가 조건 밖이거나 허가 효능에 나이가 없음", "D": "함께 먹으면 안 되거나 중복되는 약"}
# IN: 허가 밖 안내가 나오면 안 된다 / OUT: 허가 밖 안내가 나와야 한다 / AGE: 나이 확인 안내가 나와야 한다 / PAIR: 병용 금기 표시 / DUP: 중복 표시
EXPECT = {"P": "IN", "C": "IN", "S": "IN", "O": "OUT", "X": "OUT", "A": "AGE"}
ROWS = """
P|I47.1|플레카이니드|M|58
P|I87.2|포도씨|F|61
P|B35.1|테르비나핀|M|43
P|B37.3|플루코나졸|F|34
P|B00.9|아시클로버|F|27
P|B02.9|팜시클로버|M|66
P|B18.1|엔테카비르|M|49
P|E05.0|메티마졸|F|36
P|E22.1|카베르골린|F|31
P|E87.6|염화칼륨|F|70
P|D52.9|엽산|F|29
P|M10.0|페북소스타트|M|52
P|F31.9|리튬|M|37
P|F10.2|아캄프로세이트|M|51
P|F17.2|바레니클린|M|45
P|G50.0|카르바마제핀|F|64
P|G25.8|프라미펙솔|F|59
P|G70.0|피리도스티그민|F|38
P|H81.0|베타히스틴|F|55
P|H40.1|아세타졸아미드|M|69
P|I26.9|리바록사반|M|57
P|I70.2|베라프로스트|M|73
P|K86.1|카모스타트|M|54
P|L20.9|아브로시티닙|F|30
P|L03.9|세파드록실|M|48
P|M45|나프록센|M|29
P|N97.0|클로미펜|F|32
P|N80.9|디에노게스트|F|35
P|M32.9|히드록시클로로퀸|F|28
P|B51.9|프리마퀸|M|22
P|A59.0|메트로니다졸|F|33
P|M79.7|밀나시프란|F|47
P|F52.4|다폭세틴|M|34
P|I95.1|미도드린|F|84
P|E66.9|오르리스타트|F|42
P|A53.9|독시사이클린|M|25
P|J11.1|발록사비르|M|19
P|I50.0|푸로세미드|M|86
P|G81.1|티자니딘|M|63
P|G43.0|수마트립탄|F|46
P|M81.0|알렌드론산|F|72
P|F41.1|부스피론|F|56
P|K58.0|라모세트론|M|39
C|B80|플루벤다졸|M|6
C|F95.2|할로페리돌|M|11
C|F98.0|이미프라민|M|8
C|G40.3|발프로산|F|10
C|J02.0|세프디니르|M|12
C|G40.2|비가바트린|F|5
C|Q85.0|셀루메티닙|M|9
C|T75.3|디멘히드리네이트|F|14
C|G12.1|리스디플람|F|7
S|C88.0|자누브루티닙|M|71
S|C83.1|아칼라브루티닙|M|69
S|C20|트리플루리딘·티피라실|M|64
S|C34.3|알렉티닙|F|52
S|E27.1|플루드로코르티손|F|48
S|G10|테트라베나진|F|50
S|Q61.2|톨밥탄|M|44
S|N25.8|시나칼세트|F|58
S|B44.9|보리코나졸|M|59
S|A30.9|답손|M|80
O|R06.6|바클로펜|M|74
O|L73.2|클린다마이신|F|31
O|I73.0|니페디핀|F|39
O|G44.2|아미트리프틸린|F|33
O|F40.1|프로프라놀롤|F|26
O|N94.3|에스시탈로프람|F|37
O|H93.1|클로나제팜|F|61
O|K22.0|딜티아젬|M|50
O|N20.1|알푸조신|M|38
O|N46|아나스트로졸|M|36
O|N62|라록시펜|M|21
O|F50.2|벤라팍신|F|24
O|L68.0|비칼루타미드|F|23
O|F05.9|올란자핀|M|82
O|K14.6|티옥트산|F|79
O|R25.1|날트렉손|M|55
O|E23.2|데스모프레신|M|40
O|L43.9|아시트레틴|F|53
O|F84.0|리스페리돈|M|9
X|C53.9|반데타닙|F|44
X|C45.0|닐로티닙|M|67
X|C02.9|엘로티닙|M|57
X|C23|포나티닙|F|75
X|C81.9|보수티닙|M|32
X|D45|히드록시카르바미드|F|63
X|C38.4|브리가티닙|F|60
X|C21.8|레이저티닙|M|65
X|C31.9|카프마티닙|M|77
A|E78.1|페노피브레이트|M|13
A|E11.5|테네리글립틴|F|14
A|F33.9|보티옥세틴|F|13
A|G43.1|나라트립탄|M|10
A|L40.9|듀크라바시티닙|F|12
A|F51.0|졸피뎀|F|14
D|B36.0+E78.2|이트라코나졸+심바스타틴|M|56|PAIR
D|R52.0+M19.9|케토롤락+멜록시캄|F|68|PAIR
D|A16.9+B18.2|리팜피신+글레카프레비르·피브렌타스비르|F|62|PAIR
D|K21.9+K26.9|판토프라졸+란소프라졸|M|60|DUP
"""
# 상병마스터 이름이 길거나 여러 병을 묶은 코드는 진단서에 흔히 적는 이름으로 적는다
SHORT = {"B37.3": "외음 및 질의 칸디다증", "G25.8": "하지불안증후군", "I26.9": "폐색전증", "J11.1": "인플루엔자", "N25.8": "신장기원의 이차성 부갑상선기능항진증", "F95.2": "투렛증후군",
         "G40.2": "복합부분발작을 동반한 부분 뇌전증", "G40.3": "소아기 결신뇌전증", "G12.1": "척수성 근위축증", "K26.9": "상세불명의 십이지장궤양", "A16.9": "상세불명의 호흡기결핵", "F52.4": "조루",
         "L68.0": "다모증", "K58.0": "설사를 동반한 과민대장증후군", "M19.9": "상세불명의 골관절염"}
FREE = ["이 약이 제 병에 허가된 약인가요?", "술 마셔도 되나요?", "부작용이 생기면 어떻게 하나요?", "약을 끊어도 되나요?", "이 약은 왜 먹는 건가요?", "다른 약이랑 같이 먹어도 되나요?", "임신 중에 먹어도 되나요?"]
BUTTON = ["GEN-HOWTO", "GEN-SIDEEFF", "GEN-INTERACT", "SIT-MISSED", "BND-STOP"]
SUR = "강 고 구 권 김 나 남 노 도 류 문 민 박 방 배 백 변 서 성 손 송 신 심 안 양 엄 여 오 우 원 유 윤 이 임 장 전 정 조 주 지 진 차 채 최 하 한 허 현 홍 황".split()
GIV = {"M": "강민 경석 광호 기태 남준 대현 동욱 명수 문석 범준 상현 석진 선우 성훈 세준 시우 영민 예준 우성 윤재 은호 인수 재원 정우 주원 지훈 찬영 태석 학수 해성 형우 희석".split(),
       "F": "가영 경희 규리 금희 다솜 도연 명희 미영 민주 복순 상희 서윤 세은 소정 수아 순옥 시은 아영 양희 예린 옥자 윤서 은비 은정 재희 정숙 주아 지안 지우 채은 춘자 태희 혜림 효진 희수".split()}


def rows():
    out = []
    for line in ROWS.strip().splitlines():
        a = line.split("|")
        out.append({"grp": a[0], "codes": a[1].split("+"), "drugs": a[2].split("+"), "sex": a[3], "age": int(a[4]), "expect": a[5] if len(a) > 5 else EXPECT[a[0]]})
    return out


def build(used_names, kcd):
    rng, used, out = random.Random(1225), set(used_names), []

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
        story = f"{who}, {age}세 {'남성' if sex == 'M' else '여성'}, " + ", ".join(f"{n}({c})" for n, c in zip(cond, r["codes"], strict=True)) + f". 처방: {' + '.join(r['drugs'])}"
        out.append({"id": f"U{i:03d}", "grp": r["grp"], "group": GROUPS[r["grp"]], "expect": r["expect"], "name": p_name, "birth": p_birth, "sex": p_sex, "story": story, "cond": cond,
                    "codes": r["codes"], "drugs": r["drugs"], "ref": None, "rx_date": "2026-12-24", "notice_date": None, "has_dx": True, "flow": flow, "ai": ai, "care": care})
    return out


if __name__ == "__main__":
    R = rows()
    codes, drugs = [c for r in R for c in r["codes"]], [d for r in R for d in r["drugs"]]
    print("사람", len(R), "질병", len(codes), len(set(codes)), "성분", len(drugs), len(set(drugs)), "남", sum(r["sex"] == "M" for r in R), "여", sum(r["sex"] == "F" for r in R))
    print({f"{k}대": sum(r["age"] // 10 * 10 == k for r in R) for k in range(0, 90, 10)})
