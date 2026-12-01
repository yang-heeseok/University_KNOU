"""KNOU 강의 학습페이지(학습개요·목표·용어·연습문제·정리하기) 원문 수집.

로그인은 사용자가 열린 Chrome 창에서 직접 한다. 강의 목록(강의보기 버튼)이
보이면 1강부터 차례로 열어 HTML·텍스트를 저장한다.
"""
import argparse
import os
import re
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

LIST_PAGE = "https://ucampus.knou.ac.kr/ekp/user/study/retrieveUMYStudy.sdo"
PROFILE_DIR = Path(os.environ["LOCALAPPDATA"]) / "UniversityKNOU" / "ChromeProfile"
ROW = re.compile(r"^\s*(\d{1,2})강\.\s*(.+?)\s*$")


def find_rows(page, last_title):
    """last_title(마지막 강 제목 일부)이 보이는 과목의 강의보기 버튼 목록."""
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
            if any(last_title in t for t, _ in found):
                return found
        except Exception:
            continue
    return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--last-title", required=True, help="마지막 강 제목 일부(과목 식별용)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--expect", type=int, default=15)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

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
            dbg = []
            for pi, pg in enumerate(ctx.pages):
                try:
                    dbg.append(f"page{pi} {pg.url} frames={len(pg.frames)} rows={len(find_rows(pg, ''))}")
                    for fi, fr in enumerate(pg.frames):
                        (out / f"_debug_p{pi}_f{fi}.html").write_text(fr.content(), encoding="utf-8")
                except Exception as e:
                    dbg.append(f"page{pi} err {e}")
            print(" | ".join(dbg), flush=True)
            time.sleep(10)
        else:
            raise SystemExit("강의 목록을 찾지 못했습니다.")
        print(f"강의 {len(rows)}개 발견", flush=True)

        for idx in range(len(rows)):
            title, btn = find_rows(page, args.last_title)[idx]
            num = int(ROW.match(title).group(1))
            with ctx.expect_page(timeout=30000) as info:
                btn.click()
            lp = info.value
            lp.wait_for_load_state("networkidle", timeout=60000)
            time.sleep(2)
            html = lp.content()
            texts = [f.evaluate("() => document.body ? document.body.innerText : ''")
                     for f in lp.frames]
            hidden = [f.evaluate("() => document.body ? document.body.textContent : ''")
                      for f in lp.frames]
            (out / f"{num:02d}.html").write_text(html, encoding="utf-8")
            (out / f"{num:02d}.txt").write_text(
                f"# {title}\n\n" + "\n\n=====FRAME=====\n\n".join(texts), encoding="utf-8")
            (out / f"{num:02d}.textContent.txt").write_text(
                "\n\n=====FRAME=====\n\n".join(hidden), encoding="utf-8")
            print(f"저장: {title}", flush=True)
            lp.close()
            time.sleep(1)
        ctx.close()
    print("완료", flush=True)


if __name__ == "__main__":
    main()
