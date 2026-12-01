"""KNOU 강의 학습페이지 연습문제의 공식 정답·해설 수집.

정답은 HTML에 없고 '확인'으로 답안을 제출해야 서버가 돌려준다. 이 스크립트는
문항마다 임의의 답(첫 보기 / O / '모름')을 제출하고, 화면에 채워진 정답·해설을
JSON으로 저장한다. 사용자 계정에 연습문제 제출 기록이 남는다(형성평가 배점과 무관).

로그인과 강의 목록 펼치기는 사용자가 열린 Chrome 창에서 직접 한다.
"""
import argparse
import json
import os
import re
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

LIST_PAGE = "https://ucampus.knou.ac.kr/ekp/user/study/retrieveUMYStudy.sdo"
PROFILE_DIR = Path(os.environ["LOCALAPPDATA"]) / "UniversityKNOU" / "ChromeProfile"
ROW = re.compile(r"^\s*(\d{1,2})강\.\s*(.+?)\s*$")

ANSWER_JS = """
async (form) => {
  const q = form.querySelector('.exam-sentence')?.innerText.trim() || '';
  const choices = [...form.querySelectorAll('.lists .exam-answer-message')].map(e => e.innerText.trim());
  const isOX = !!form.querySelector('.ox');
  const span = form.querySelector('[name=exqsCansCn]');
  const expl = form.querySelector('.exqsExplCn');
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const radios = [...form.querySelectorAll('input.answerCh')];
  for (let attempt = 0; attempt < 4 && !span.innerText.trim(); attempt++) {
    if (radios.length) radios[Math.min(attempt, radios.length - 1)].checked = true;
    form.querySelectorAll('.answerTxt').forEach(t => { t.value = '모름'; });
    form.querySelector('.confirmAnswer').click();
    for (let i = 0; i < 30 && !span.innerText.trim(); i++) await sleep(200);
  }
  return {question: q, type: isOX ? 'OX' : (choices.length ? 'MC' : 'SHORT'), choices,
          answer: span.innerText.trim(), explanation: expl ? expl.innerText.trim() : '',
          result: form.querySelector('.cansYn')?.innerText.trim() || ''};
}
"""


def find_rows(page, last_title):
    for frame in page.frames:
        try:
            buttons = frame.get_by_text("강의보기", exact=True)
            found = []
            for i in range(buttons.count()):
                b = buttons.nth(i)
                if not b.is_visible():
                    continue
                row_text = b.evaluate(
                    "el => { let n = el; for (let k = 0; k < 6 && n; k++) {"
                    " n = n.parentElement; if (n && /\\d+강\\./.test(n.innerText)) return n.innerText; }"
                    " return ''; }")
                line = next((l for l in row_text.splitlines() if ROW.match(l)), "")
                if line:
                    found.append((line.strip(), b))
            if found and any(last_title in t for t, _ in found):
                return found
        except Exception:
            continue
    return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--last-title", default="", help="마지막 강 제목 일부(과목 식별용, 생략 가능)")
    ap.add_argument("--out", required=True, help="저장할 JSON 파일")
    ap.add_argument("--expect", type=int, default=15)
    ap.add_argument("--save-pages", action="store_true",
                    help="강의 원문(NN.html, NN.txt)도 --out과 같은 폴더에 저장")
    args = ap.parse_args()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(str(PROFILE_DIR), channel="chrome",
                                                   headless=False, no_viewport=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(LIST_PAGE)
        print("로그인 후 과목의 강의 목록을 펼쳐 주세요. 대기 중...", flush=True)
        deadline = time.time() + 1800
        rows = []
        while time.time() < deadline:
            for pg in ctx.pages:
                rows = find_rows(pg, args.last_title)
                if len(rows) >= args.expect:
                    page = pg
                    break
            if len(rows) >= args.expect:
                break
            time.sleep(5)
        else:
            raise SystemExit("강의 목록을 찾지 못했습니다.")
        print(f"강의 {len(rows)}개 발견", flush=True)

        result = {}
        for idx in range(len(rows)):
            title, btn = find_rows(page, args.last_title)[idx]
            with ctx.expect_page(timeout=30000) as info:
                btn.click()
            lp = info.value
            lp.on("dialog", lambda d: d.accept())
            lp.wait_for_load_state("networkidle", timeout=60000)
            time.sleep(2)
            if args.save_pages:  # 답안 제출 전 원문(collect-knou-text.py와 같은 형식) 저장
                num = int(ROW.match(title).group(1))
                (out.parent / f"{num:02d}.html").write_text(lp.content(), encoding="utf-8")
                body = lp.evaluate("() => document.body ? document.body.innerText : ''")
                (out.parent / f"{num:02d}.txt").write_text(f"# {title}\n\n{body}", encoding="utf-8")
            items = []
            for form in lp.locator("form[name^=frm_]").element_handles():
                try:
                    items.append(lp.evaluate(ANSWER_JS, form))
                except Exception as e:  # 한 문항 실패가 전체를 멈추지 않게
                    items.append({"error": str(e)})
            result[title] = items
            got = sum(1 for i in items if i.get("answer"))
            print(f"{title}: 문항 {len(items)}개, 정답 확보 {got}개", flush=True)
            out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            lp.close()
            time.sleep(1)
        ctx.close()
    print("완료", flush=True)


if __name__ == "__main__":
    main()
