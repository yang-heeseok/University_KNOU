"""BizRouter 고급 모델 3종(Claude / GPT / Gemini)으로 기말과제를 교차 검토한다.

- base_url: https://api.bizrouter.ai/v1 (OpenAI 호환)
- 키: 사용자 환경 변수 BIZROUTER_API_KEY
- GPT-6.2 Astra 는 Responses API 전용이므로 /v1/responses 로 호출한다.
"""
import io
import json
import os
import sys
import threading
import time
from pathlib import Path

import requests

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

BASE = "https://api.bizrouter.ai/v1"
KEY = os.environ.get("BIZROUTER_API_KEY")
if not KEY and os.name == "nt":
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
        KEY = winreg.QueryValueEx(k, "BIZROUTER_API_KEY")[0]

HERE = Path(__file__).resolve().parent
ESSAY = (HERE.parent / "대중영화의이해_2026-2_기말과제.md").read_text(encoding="utf-8")

TASK = """[과목] 대중영화의이해 (한국방송통신대 미디어영상학과 등 1학년 개설, 50점)
[과제명]
1. 영화에서 미장센의 개념을 설명하고, 미장센의 구성 요소 중 두 가지를 선택하여, 영화 사례를 통해 각각의 의미와 표현 효과에 대해 설명하시오. (20점)
2. 영화의 장르(genre) 개념을 설명하고, 영화 한 편을 선택하여 해당 영화에 나타난 장르적 특징을 구체적인 사례와 함께 분석하시오. (30점)
[지시사항]
- 1번: 교재 제5장 참고 / 2번: 교재 제6장 참고
- 1번, 2번 모두 구체적인 사례를 반드시 제시
- 상용자료·학생 간 표절 금지 / 참고문헌·인터넷 자료 참조 시 반드시 인용표시·출처표기
- 분량: A4 5매 내외(표지 제외, 1번 2장 내외·2번 3장 내외), 11pt, 워드 줄간격 1.0
- 참고문헌: 장일·김예란(2024). <대중영화의이해>. 한국방송통신대학교출판문화원.
[학교 과제물 작성법 요약] 서론-본론-결론 구성, 번호 체계, 퇴고(글 전체-문단-문장-단어),
직접/간접인용 시 출처(저자, 연도, 쪽수) 표기, 참고문헌 형식(저자, 『서명』, 출판사, 연도).
[제출본 docx 실측] A4, 맑은 고딕 11pt, 줄간격 1.0, 표지 포함 총 6쪽
(1번: 1~3쪽, 2번: 4~6쪽, 참고문헌 6쪽). 본문 약 5,650자.
[확인된 사실] 6강 강의 녹취에서 '장르=규칙/관습', 멜로드라마 '만남-장애물(집안의 반대)-극복' 규칙,
1920년대 슬랩스틱~1950년대 스파이 스릴러 역사, '장르 영화=주류/할리우드' 설명은 실제로 확인됨.
강의에는 패러디·패스티시·오마주, 장르 관습의 풍자·변주도 다뤄짐."""

INSTRUCTION = """당신은 대학 '대중영화의이해' 과목의 엄격하지만 공정한 채점위원이자 글쓰기 지도교수입니다.
아래 학생 과제물을 '새로운 시각'에서 검토하되, 평가 기준은 '대학교 1학년 학부 수준의 표현력'입니다.
(전문 비평가 수준의 문장이나 이론을 요구하지 말고, 1학년이 쓸 법한 명료하고 정확한 문장인지,
반대로 1학년치고 지나치게 매끈해서 AI 대필이나 상용자료처럼 보일 위험은 없는지도 판단하십시오.)

반드시 한국어로, 아래 형식의 마크다운으로 답하십시오.

## 1. 총평 (3~5문장)과 예상 점수 (1번 /20, 2번 /30, 합계 /50, 근거 포함)
## 2. 과제 요구사항 충족도 점검표 (표: 항목 | 충족 여부 | 근거/문제점)
   - 개념 설명, 구성요소 2가지 선택, 구체적 사례, 교재 5·6장 반영, 인용·출처 표기, 분량, 서론-본론-결론 구성 등
## 3. 내용 검토 (사실 오류·과장 가능성, 영화 장면 묘사의 정확성, 논리 비약, 개념 사용의 정확성)
   - 영화 내용 중 사실과 다르거나 확인이 필요한 서술이 있으면 구체적으로 지적
## 4. 새로운 시각의 보완 제안 (기존 글이 놓친 관점 2~4개, 1학년 수준에서 무리 없이 추가 가능한 것)
## 5. 1학년 학부 수준 표현력 검토
   - 어렵거나 어색한 표현, 지나치게 문어적·평론가적인 표현, 반복 표현, 문장 길이, 맞춤법·띄어쓰기
   - 반드시 "원문 → 수정안" 형식으로 최소 8개
## 6. 형식 검토 (인용 표기 방식, 참고문헌 형식, 소제목·번호 체계, 분량 배분)
## 7. 우선순위별 수정 목록 (필수 / 권장 / 선택)

[과제 정보]
{task}

[학생 제출 원고]
{essay}
"""

PROMPT = INSTRUCTION.format(task=TASK, essay=ESSAY)

MODELS = {
    "claude": ("anthropic/claude-fable-5.2", "chat"),
    "gpt": ("openai/gpt-6.2-astra", "responses"),
    "gemini": ("google/gemini-4-argon", "chat"),
}
HEADERS = {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}


def call(name, model, api):
    out = HERE / f"review_{name}.md"
    t0 = time.time()
    try:
        if api == "responses":
            body = {"model": model, "input": PROMPT, "max_output_tokens": 32000}
            r = requests.post(f"{BASE}/responses", headers=HEADERS, json=body, timeout=900)
            r.raise_for_status()
            j = r.json()
            text = j.get("output_text") or "".join(
                c.get("text", "")
                for item in j.get("output", [])
                if item.get("type") == "message"
                for c in item.get("content", [])
            )
        else:
            body = {
                "model": model,
                "messages": [{"role": "user", "content": PROMPT}],
                "max_tokens": 32000,
            }
            r = requests.post(f"{BASE}/chat/completions", headers=HEADERS, json=body, timeout=900)
            r.raise_for_status()
            j = r.json()
            text = j["choices"][0]["message"]["content"]
        routed = r.headers.get("x-bizrouter-routed-model", model)
        out.write_text(f"<!-- model: {routed} / {time.time()-t0:.0f}s -->\n\n{text}", encoding="utf-8")
        print(f"[OK] {name} {routed} {len(text)} chars {time.time()-t0:.0f}s", flush=True)
    except Exception as e:  # noqa: BLE001
        detail = getattr(getattr(e, "response", None), "text", "")[:2000]
        (HERE / f"review_{name}.error.txt").write_text(f"{e}\n{detail}", encoding="utf-8")
        print(f"[ERR] {name} {e} {detail[:300]}", flush=True)


if __name__ == "__main__":
    targets = sys.argv[1:] or list(MODELS)
    threads = [threading.Thread(target=call, args=(n, *MODELS[n])) for n in targets]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    print("DONE", flush=True)
