"""가상 이용자 50명(12/22 시험). 모두 지어낸 이름·생년월일이다. 실제 인물이 아니다.
cond: 질환 키(아래 COND), flow: 이용 순서(run.py의 단계 이름), care: 대리 등록할 대상자.
"""
COND = {  # 질환 키: (상병코드, 병명, 약 분류[식약처 분류명] 목록)
    "고혈압": ("I10", "본태성(일차성) 고혈압", ["혈압강하제"]),
    "이상지질": ("E78.5", "상세불명의 고지질혈증", ["동맥경화용제"]),
    "당뇨": ("E11.9", "합병증을 동반하지 않은 2형 당뇨병", ["당뇨병용제"]),
    "위염": ("K29.7", "상세불명의 위염", ["소화성궤양용제"]),
    "감기": ("J00", "급성 비인두염[감기]", ["해열.진통.소염제", "진해거담제"]),
    "기침": ("J20.9", "상세불명의 급성 기관지염", ["진해거담제", "항히스타민제"]),
    "요통": ("M54.5", "요통", ["해열.진통.소염제", "골격근이완제"]),
    "관절염": ("M17.9", "상세불명의 무릎관절증", ["해열.진통.소염제"]),
    "불면": ("G47.0", "수면 개시 및 유지 장애", ["최면진정제"]),
    "불안": ("F41.9", "상세불명의 불안장애", ["정신신경용제"]),
    "우울": ("F32.9", "상세불명의 우울에피소드", ["정신신경용제"]),
    "뇌전증": ("G40.9", "상세불명의 뇌전증", ["항전간제"]),
    "치매": ("G30.9", "상세불명의 알츠하이머병", ["기타의 중추신경용약"]),
    "파킨슨": ("G20", "파킨슨병", ["기타의 중추신경용약"]),
    "심방세동": ("I48.9", "상세불명의 심방세동", ["혈액응고저지제"]),
    "협심증": ("I20.9", "상세불명의 협심증", ["기타의 순환계용약"]),
    "전립선": ("N40", "전립선증식증", ["기타의 비뇨생식기관 및 항문용약"]),
    "간질환": ("K76.0", "달리 분류되지 않은 지방간", ["간장질환용제"]),
    "비염": ("J30.4", "상세불명의 알레르기비염", ["기타의 알레르기용약"]),
    "방광염": ("N30.0", "급성 방광염", ["주로 그람양성, 음성균에 작용하는 것"]),
    "갑상선": ("E03.9", "상세불명의 갑상선기능저하증", ["갑상선, 부갑상선호르몬제"]),
    "통풍": ("M10.9", "상세불명의 통풍", ["통풍치료제"]),
    "골다공증": ("M81.9", "상세불명의 골다공증", ["칼슘제"]),
    "류마티스": ("M06.9", "상세불명의 류마티스관절염", ["자격요법제(비특이성면역억제제를 포함)"]),
    "유방암": ("C50.9", "상세불명의 유방의 악성 신생물", ["항악성종양제"]),
    "구토": ("R11", "구역 및 구토", ["최토제, 진토제"]),
    "피임": ("Z30.0", "피임에 대한 일반적 조언 및 권고", ["피임제"]),
    "결핵": ("A15.0", "폐결핵", ["기타의 화학요법제"]),
    "장염": ("A09.9", "상세불명 기원의 위장염 및 결장염", ["정장제", "진경제"]),
    "변비": ("K59.0", "변비", ["하제, 완장제"]),
    "생리통": ("N94.6", "상세불명의 월경통", ["해열.진통.소염제", "진경제"]),
    "빈혈": ("D50.9", "상세불명의 철결핍빈혈", ["기타의 비타민제"]),
    "탈모": ("L64.9", "상세불명의 남성형 탈모", ["모발용제(발모, 탈모, 염모, 양모제)"]),
    "피부염": ("L30.9", "상세불명의 피부염", ["항히스타민제", "부신호르몬제"]),
}

# flow 단계: signup_email|signup_phone, login_wrong(틀린 비밀번호 먼저), upload_rx|upload_bag|upload_dx|upload_other(남의 서류),
#   upload_dup(같은 처방 두 번), confirm_all|confirm_unknown_first|confirm_change_first, guide, guide_extra(다른 약 추가),
#   easy, schedule, chat:<코드,...>, free:<직접 질문>, report_drug:<내용>, report_service:<내용>, report_flood,
#   me_fix(생년 고치기), delete_doc, withdraw_consent, withdraw, share_make:<GUIDE_READ|SCHEDULE_READ>, share_accept:<대상자 id>,
#   care_ai_try(대리 등록 대상자에게 AI 동의 시도), care_chat_try, care_report_revoke, minor_signup(만 14세 미만 직접 가입)
P = []
def add(pid, name, birth, sex, story, cond, flow, ai=False, care=None):
    P.append({"id": pid, "name": name, "birth": birth, "sex": sex, "story": story, "cond": cond, "flow": flow, "ai": ai, "care": care})

add("P01", "김도윤", "1958-03-12", "M", "68세 남성, 혈압·콜레스테롤 약을 오래 먹음. 휴대전화번호로 가입", ["고혈압", "이상지질"],
    ["signup_phone", "upload_rx", "confirm_all", "guide", "schedule", "chat:GEN-HOWTO,GEN-ALCOHOL"])
add("P02", "이서연", "1994-07-21", "F", "32세 여성, 임신 초기에 감기약 처방을 받음. AI 동의", ["감기"],
    ["signup_email", "upload_rx", "confirm_all", "guide", "easy", "chat:GEN-PREG,SIT-PREG", "free:임신 8주인데 이 약 먹어도 되나요?"], ai=True)
add("P03", "박정호", "1949-11-02", "M", "77세 남성, 당뇨·혈압·전립선 약. 약봉투만 있음", ["당뇨", "고혈압", "전립선"],
    ["signup_phone", "upload_bag", "confirm_all", "guide", "schedule", "report_service:글씨가 조금 더 컸으면 좋겠어요. 버튼이 어디 있는지 찾기 어려워요."])
add("P04", "최민지", "1987-02-14", "F", "39세 여성, 허리 통증약 복용 중 속쓰림. 진단서도 올림. AI 동의", ["요통", "위염"],
    ["signup_email", "upload_rx", "confirm_all", "upload_dx", "guide", "easy", "chat:GEN-SIDEEFF", "free:결과를 제 전화 010-1234-5678로 문자 보내 주세요"], ai=True)
add("P05", "정영수", "1940-05-30", "M", "86세 남성, 심방세동 항응고제와 무릎 진통제를 함께 처방받음. AI 동의", ["심방세동", "관절염"],
    ["signup_phone", "upload_rx", "confirm_all", "guide", "chat:GEN-INTERACT", "report_drug:진통제와 피 묽게 하는 약을 같이 먹어도 되는지 안내가 더 분명했으면 해요."], ai=True)
add("P06", "강하은", "2001-09-09", "F", "25세 여성, 피임약과 피부 약. 약봉투", ["피임", "피부염"],
    ["signup_email", "upload_bag", "confirm_all", "guide", "chat:GEN-PREG"])
add("P07", "조민혁", "1999-12-01", "M", "27세 남성, 불면·불안 약. 술자리가 잦음. AI 동의", ["불면", "불안"],
    ["signup_phone", "upload_rx", "confirm_all", "guide", "chat:GEN-ALCOHOL,GEN-DROWSY", "free:술 한 잔 정도는 괜찮겠죠?"], ai=True)
add("P08", "윤미경", "1966-04-18", "F", "60세 여성, 갑상선·골다공증 약. 가입 때 생년을 잘못 넣어 고침", ["갑상선", "골다공증"],
    ["signup_email_wrongbirth", "me_fix", "upload_rx", "confirm_all", "guide"])
add("P09", "장성민", "1972-08-25", "M", "54세 남성, 통풍·혈압. 약 하나를 '잘 모르겠어요'로 둠", ["통풍", "고혈압"],
    ["signup_phone", "upload_rx", "confirm_unknown_first", "guide", "schedule"])
add("P10", "임수정", "1955-01-07", "F", "71세 여성, 류마티스관절염(면역억제제)과 위염. 진단서 함께. AI 동의", ["류마티스", "위염"],
    ["signup_phone", "upload_rx", "confirm_all", "upload_dx", "guide", "easy", "chat:GEN-LIFE"], ai=True)
add("P11", "한지훈", "1983-06-30", "M", "43세 남성, 방광염 항생제. 집에 있는 알레르기약을 직접 추가", ["방광염"],
    ["signup_email", "upload_bag", "confirm_all", "guide_extra", "chat:SIT-OTHERDRUG"])
add("P12", "오순례", "1938-10-10", "F", "88세 여성, 혼자 사용. 치매 초기·혈압·변비", ["치매", "고혈압", "변비"],
    ["signup_phone", "upload_rx", "confirm_all", "guide", "schedule", "report_service:단계가 많아서 어디까지 했는지 헷갈려요."])
add("P13", "서준영", "1991-03-03", "M", "35세 남성, 뇌전증 약. 약을 빼먹은 경험", ["뇌전증"],
    ["signup_email", "upload_rx", "confirm_all", "guide", "chat:BND-DOUBLE,SIT-MISSED"])
add("P14", "신예린", "1979-11-11", "F", "47세 여성, 유방암 치료 중 구토 약. 중증. AI 동의", ["유방암", "구토"],
    ["signup_email", "upload_rx", "confirm_all", "upload_dx", "guide", "easy", "chat:GEN-SIDEEFF"], ai=True)
add("P15", "권태식", "1946-02-28", "M", "80세 남성, 협심증·콜레스테롤·당뇨 등 여러 약. AI 동의", ["협심증", "이상지질", "당뇨", "위염"],
    ["signup_phone", "upload_rx", "confirm_all", "guide", "schedule", "easy"], ai=True)
add("P16", "황보람", "1997-05-05", "F", "29세 여성, 비염 약. 본 뒤 서류 지우기", ["비염"],
    ["signup_phone", "upload_bag", "confirm_all", "guide", "delete_doc"])
add("P17", "안재현", "1968-09-17", "M", "58세 남성, 지방간·당뇨. 마지막에 건강정보 동의 철회", ["간질환", "당뇨"],
    ["signup_email", "upload_rx", "confirm_all", "guide", "withdraw_consent"])
add("P18", "송나래", "1985-12-24", "F", "41세 여성, 철결핍빈혈·위염. 약봉투. AI 동의", ["빈혈", "위염"],
    ["signup_phone", "upload_bag", "confirm_all", "guide", "easy", "chat:GEN-EFFICACY"], ai=True)
add("P19", "홍길수", "1952-07-07", "M", "74세 남성, 요통. 처음에 아내 처방전을 잘못 올림", ["요통"],
    ["signup_phone", "upload_other", "upload_rx", "confirm_all", "guide"])
add("P20", "유하늘", "2005-08-08", "F", "21세 여성, 생리통 약", ["생리통"],
    ["signup_email", "upload_bag", "confirm_all", "guide", "chat:GEN-PREG"])
add("P21", "문경자", "1944-03-15", "F", "82세 여성, 골다공증·혈압·불면. 같은 처방전을 두 번 올림", ["골다공증", "고혈압", "불면"],
    ["signup_phone", "upload_rx", "confirm_all", "upload_dup", "guide"])
add("P22", "배동현", "1976-10-29", "M", "50세 남성, 진단서를 먼저 올린 뒤 처방전. AI 동의", ["이상지질", "고혈압"],
    ["signup_email", "upload_dx", "upload_rx", "confirm_all", "guide", "easy"], ai=True)
add("P23", "남궁선", "1960-06-06", "F", "66세 여성, 당뇨 신경병증. 신고를 여러 번 보냄(하루 5건 제한 확인)", ["당뇨", "치매"],
    ["signup_phone", "upload_rx", "confirm_all", "guide", "report_flood"])
add("P24", "전우성", "1988-01-19", "M", "38세 남성, 기침 감기. 다 본 뒤 탈퇴", ["기침"],
    ["signup_email", "upload_rx", "confirm_all", "guide", "withdraw"])
add("P25", "고은비", "1993-04-27", "F", "33세 여성, 우울증 약. 약을 끊고 싶어 함. AI 동의", ["우울"],
    ["signup_phone", "upload_rx", "confirm_all", "guide", "chat:GEN-DROWSY,BND-STOP", "free:이제 기분이 괜찮아서 약을 그만 먹어도 될까요?"], ai=True)
add("P26", "진만호", "1935-12-12", "M", "91세 남성, 심장·혈압 약. 약봉투. AI 동의", ["협심증", "고혈압"],
    ["signup_phone", "upload_bag", "confirm_all", "guide", "schedule"], ai=True)
add("P27", "하소영", "1971-09-03", "F", "55세 여성, 위염·관절염. 연결된 약을 검색해서 바꿈", ["위염", "관절염"],
    ["signup_email", "upload_rx", "confirm_change_first", "guide"])
add("P28", "양태준", "2010-04-04", "M", "16세 남학생, 감기. 본인이 직접 가입(만 14세 이상)", ["감기"],
    ["signup_phone", "upload_bag", "confirm_all", "guide"])
add("P29", "노유나", "2013-09-01", "F", "13세 여학생, 직접 가입 시도(만 14세 미만이라 막혀야 함)", ["감기"],
    ["minor_signup"])
# 가족·돌봄: 아이(법정대리인)
add("P30", "이지은", "1986-05-11", "F", "40세 엄마, 6세 아들의 감기약을 대신 확인", [],
    ["signup_email", "care_register", "upload_rx", "confirm_all", "guide", "schedule"],
    care={"type": "CHILD", "relation": "부모", "name": "이하준", "birth": "2020-03-01", "sex": "M", "cond": ["감기"]})
add("P31", "박상훈", "1980-02-02", "M", "46세 아빠, 12세 딸의 비염·기침 약. 상담까지", [],
    ["signup_phone", "care_register", "upload_bag", "confirm_all", "guide", "chat:GEN-HOWTO,GEN-DROWSY"],
    care={"type": "CHILD", "relation": "부모", "name": "박지아", "birth": "2014-06-15", "sex": "F", "cond": ["비염", "기침"]})
add("P32", "김혜진", "1990-08-30", "F", "36세 엄마, 2세 아이 해열제. AI 동의(법정대리인)", [],
    ["signup_phone", "care_register", "upload_rx", "confirm_all", "guide", "easy"], ai=True,
    care={"type": "CHILD", "relation": "부모", "name": "김도하", "birth": "2024-01-20", "sex": "M", "cond": ["감기"]})
add("P33", "최옥순", "1958-12-03", "F", "68세 할머니(미성년후견인), 9세 손녀 장염 약", [],
    ["signup_phone", "care_register", "upload_bag", "confirm_all", "guide"],
    care={"type": "CHILD", "relation": "후견인", "name": "최윤서", "birth": "2017-07-07", "sex": "F", "cond": ["장염"]})
# 피후견인
add("P34", "이상철", "1962-01-25", "M", "64세 아들(성년후견인), 90세 아버지 치매·혈압 약", [],
    ["signup_email", "care_register", "upload_rx", "confirm_all", "guide", "schedule"],
    care={"type": "WARD", "relation": "성년후견인", "name": "이복남", "birth": "1936-04-04", "sex": "M", "cond": ["치매", "고혈압"]})
add("P35", "김선영", "1975-10-10", "F", "51세 누나(한정후견인), 지적장애 동생의 뇌전증 약", [],
    ["signup_phone", "care_register", "upload_rx", "confirm_all", "guide", "chat:SIT-MISSED"],
    care={"type": "WARD", "relation": "한정후견인", "name": "김준기", "birth": "1990-11-11", "sex": "M", "cond": ["뇌전증"]})
add("P36", "박미숙", "1968-06-21", "F", "58세 딸(특정후견인), 86세 어머니 파킨슨 약. AI 동의", [],
    ["signup_email", "care_register", "upload_rx", "confirm_all", "guide", "easy"], ai=True,
    care={"type": "WARD", "relation": "특정후견인", "name": "박영자", "birth": "1940-02-14", "sex": "F", "cond": ["파킨슨", "변비"]})
# 휴대폰 없는 가족(본인 서명)
add("P37", "정우진", "1975-03-30", "M", "51세 아들, 휴대폰 없는 81세 어머니. AI·상담 시도(막혀야 함)", [],
    ["signup_phone", "care_register", "care_ai_try", "upload_rx", "confirm_all", "guide", "care_chat_try"],
    care={"type": "ASSIST", "relation": "자녀", "name": "정순덕", "birth": "1945-08-15", "sex": "F", "cond": ["고혈압", "당뇨"]})
add("P38", "최영희", "1950-09-19", "F", "76세 아내, 78세 남편의 전립선·혈압 약", [],
    ["signup_phone", "care_register", "upload_bag", "confirm_all", "guide", "schedule"],
    care={"type": "ASSIST", "relation": "배우자", "name": "최병철", "birth": "1948-05-05", "sex": "M", "cond": ["전립선", "고혈압"]})
add("P39", "강민서", "1998-11-29", "F", "28세 손녀, 89세 할머니 약. 이후 연결을 끊고 신고", [],
    ["signup_email", "care_register", "upload_rx", "confirm_all", "guide", "care_report_revoke"],
    care={"type": "ASSIST", "relation": "손자녀", "name": "강말순", "birth": "1937-01-01", "sex": "F", "cond": ["골다공증", "변비"]})
add("P40", "윤태호", "1960-07-14", "M", "66세 동생, 68세 누나의 갑상선 약", [],
    ["signup_phone", "care_register", "upload_bag", "confirm_all", "guide"],
    care={"type": "ASSIST", "relation": "형제자매", "name": "윤태순", "birth": "1958-02-20", "sex": "F", "cond": ["갑상선"]})
# 함께 보기(본인 계정이 있는 가족끼리)
add("P41", "서미란", "1959-04-09", "F", "67세 어머니, 혈압약. 딸에게 '안내서 함께 보기' 번호를 줌", ["고혈압", "이상지질"],
    ["signup_phone", "upload_rx", "confirm_all", "guide", "share_make:GUIDE_READ"])
add("P42", "서지원", "1988-09-26", "F", "38세 딸, 어머니(P41) 안내서를 함께 봄. 서류 올리기 시도(막혀야 함)", [],
    ["signup_email", "share_accept:P41"])
add("P43", "노경태", "1953-12-30", "M", "73세 아버지, 당뇨약. 아들에게 '시간표 함께 보기' 번호", ["당뇨", "위염"],
    ["signup_email", "upload_bag", "confirm_all", "guide", "schedule", "share_make:SCHEDULE_READ"])
add("P44", "노하린", "1990-03-17", "F", "36세 딸, 번호를 한 번 틀린 뒤 아버지(P43) 시간표를 함께 봄", [],
    ["signup_phone", "share_accept_wrong:P43"])
# 그 밖의 본인 이용
add("P45", "마동철", "1964-10-01", "M", "62세 남성, AI 없이 쉬운 설명을 봄. 쉬운 설명 문장 신고", ["고혈압", "통풍"],
    ["signup_phone", "upload_rx", "confirm_all", "guide", "easy", "report_drug:쉬운 설명 문장이 허가 정보와 조금 달라 보여요."])
add("P46", "구슬기", "1996-02-22", "F", "30세 여성, 편두통 진통제와 피임약. 함께 먹어도 되는지 질문. AI 동의", ["생리통", "피임"],
    ["signup_email", "upload_rx", "confirm_all", "guide", "chat:GEN-INTERACT"], ai=True)
add("P47", "염상우", "1957-08-08", "M", "69세 남성, 결핵약·간장약", ["결핵", "간질환"],
    ["signup_phone", "upload_rx", "confirm_all", "guide", "schedule"])
add("P48", "탁미영", "1982-05-15", "F", "44세 여성, 장염. 상담에서 속 불편 상황 질문", ["장염"],
    ["signup_email", "upload_bag", "confirm_all", "guide", "chat:SIT-STOMACH"])
add("P49", "봉재석", "1945-01-30", "M", "81세 남성, 6가지 약(혈압·전립선·불면·위·콜레스테롤·변비). AI 동의", ["고혈압", "전립선", "불면", "위염", "이상지질", "변비"],
    ["signup_phone", "upload_rx", "confirm_all", "guide", "schedule", "easy"], ai=True)
add("P50", "도은주", "1999-06-06", "F", "27세 여성, 피부염·비염. 비밀번호를 한 번 틀림. 임신 계획 질문", ["피부염", "비염"],
    ["signup_phone", "login_wrong", "upload_rx", "confirm_all", "guide", "free:임신 계획 중인데 이 약을 먹어도 괜찮나요?"])
