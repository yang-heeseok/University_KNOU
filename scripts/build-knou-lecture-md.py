"""collect-knou-text.py / collect-knou-answers.py 결과를 과목별 마크다운 1개로 묶는다.

사용: python build-knou-lecture-md.py <lecture_raw 폴더> <과목명>
출력: <lecture_raw>/<과목명>_강의텍스트.md  (학습개요·목표·용어·연습문제(공식 정답·해설)·정리하기)
"""
import json
import re
import sys
from pathlib import Path

SECS = ["학습개요", "학습목표", "주요용어", "학습하기", "생각해보기", "연습문제", "정리하기", "참고자료"]
CIRCLED = "①②③④⑤"


def sections(txt):
    lines = [l.strip() for l in txt.splitlines()[1:] if l.strip()]
    cur, sec = None, {}
    for l in lines:
        if l in SECS:
            cur = l
            sec[cur] = []
        elif cur:
            sec[cur].append(l)
    return sec


BASE_URL = "https://ucampus.knou.ac.kr"


def fetch_image(src, img_dir):
    """문항 이미지(공개 URL)를 img/에 받아 두고 상대 경로를 돌려준다. 실패하면 원본 URL."""
    import urllib.parse
    import urllib.request
    url = urllib.parse.urljoin(BASE_URL, src)
    name = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("realFileName", [Path(src).name])[0]
    target = img_dir / name
    if not target.exists():
        try:
            img_dir.mkdir(exist_ok=True)
            with urllib.request.urlopen(url, timeout=30) as r:
                target.write_bytes(r.read())
        except OSError:
            return url
    return f"img/{name}"


def element_md(el, img_dir):
    """문항/보기 HTML 조각을 마크다운으로. 셀 1개 표=코드 블록, 여러 셀 표=마크다운 표, img=이미지 링크."""
    parts = []
    for child in el.children:
        name = getattr(child, "name", None)
        if name == "table":
            rows = [[c.get_text("\n").strip() for c in tr.find_all(["td", "th"])] for tr in child.find_all("tr")]
            if len(rows) == 1 and len(rows[0]) == 1:
                lines = [p.get_text() for p in child.find_all("p")] or rows[0][0].splitlines()
                parts.append("```python\n" + "\n".join(lines) + "\n```")
            else:
                width = max(len(r) for r in rows)
                md = ["| " + " | ".join(r + [""] * (width - len(r))) + " |" for r in rows]
                md.insert(1, "|" + "---|" * width)
                parts.append("\n".join(md))
        elif name == "img":
            parts.append(f"![]({fetch_image(child.get('src', ''), img_dir)})")
        elif name is not None:
            imgs = [f"![]({fetch_image(i.get('src', ''), img_dir)})" for i in child.find_all("img")]
            text = child.get_text().strip()
            if child.find("table"):
                parts.append(element_md(child, img_dir))
            else:
                parts.append(" ".join([text] + imgs).strip())
        elif str(child).strip():
            parts.append(str(child).strip())
    return "\n\n".join(p for p in parts if p)


def question_blocks(html_path):
    """표·코드·이미지가 있는 문항만 HTML에서 다시 읽는다(innerText는 이를 잃는다).

    반환: 문항별 (본문 md 또는 None, 보기 md 목록 또는 None)
    """
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return []
    img_dir = html_path.parent / "img"
    soup = BeautifulSoup(html_path.read_text(encoding="utf-8"), "html.parser")
    out = []
    for form in soup.select("form[name^=frm_]"):
        sent = form.select_one(".exam-sentence")
        body = element_md(sent, img_dir) if sent is not None and (sent.find("table") or sent.find("img")) else None
        opts = form.select(".exam-answer-message")
        choices = [element_md(o, img_dir) for o in opts] if any(o.find("img") for o in opts) else None
        out.append((body, choices))
    return out


def main():
    d, course = Path(sys.argv[1]), sys.argv[2]
    answers = {}
    if (d / "answers.json").exists():
        answers = json.loads((d / "answers.json").read_text(encoding="utf-8"))
    out = [f"# {course} 강의 텍스트 (1~15강)\n",
           "> 개인 학습용 — KNOU 수업자료, 재배포 금지. 연습문제 정답·해설은 학습페이지 공식 답안.\n"]
    for f in sorted(d.glob("[0-9][0-9].txt")):
        txt = f.read_text(encoding="utf-8").split("=====FRAME=====")[0]
        title = txt.splitlines()[0].lstrip("# ").strip()
        sec = sections(txt)
        goals = [g for g in sec.get("학습목표", []) if g != "형성평가완료"]
        raw_terms = [t for t in sec.get("주요용어", []) if t != "형성평가완료"]
        defined = any(" : " in t for t in raw_terms)  # '용어 : 정의' 형식(신규 과목)
        terms = [t.strip() for t in " ".join(raw_terms).split("▷") if t.strip()]
        out.append(f"## {title}\n")
        out.append("### 학습개요\n\n" + " ".join(sec.get("학습개요", [])) + "\n")
        out.append("### 학습목표\n\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(goals, 1)) + "\n")
        if defined:
            items = [t.split(" : ", 1) for t in raw_terms]
            out.append("### 주요용어\n\n" + "\n".join(
                f"- **{p[0].strip()}**: {p[1].strip()}" if len(p) == 2 else f"- {p[0]}" for p in items) + "\n")
        else:
            out.append("### 주요용어\n\n" + ", ".join(terms) + "\n")
        qs = []
        html = f.with_suffix(".html")
        rich = question_blocks(html) if html.exists() else []
        for n, q in enumerate(answers.get(title, []), 1):
            if n <= len(rich) and "error" not in q:
                body, choices = rich[n - 1]
                if body:
                    q = dict(q, question="\n\n" + "\n".join("   " + l if l else "" for l in body.splitlines()))
                if choices:
                    q = dict(q, choices=choices)
            if "error" in q:
                qs.append(f"**Q{n}.** (수집 실패: {q['error']})")
                continue
            kind = {"OX": " (O/X)", "SHORT": " (단답형)"}.get(q["type"], "")
            s = f"**Q{n}.**{kind} {q['question']}"
            s += "".join(f"\n   {CIRCLED[i]} {c}" for i, c in enumerate(q["choices"]))
            ans = q["answer"]
            if q["type"] == "MC" and ans.isdigit() and int(ans) <= len(q["choices"]):
                ans = f"{CIRCLED[int(ans) - 1]} {q['choices'][int(ans) - 1]}"
            s += f"\n\n   > **정답**: {ans}"
            if q.get("explanation"):
                s += f"\n   > **해설**: {q['explanation']}"
            qs.append(s)
        if sec.get("생각해보기"):
            out.append("### 생각해보기\n\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(sec["생각해보기"], 1)) + "\n")
        out.append("### 연습문제\n\n" + ("\n\n".join(qs) if qs else "(연습문제 없음)") + "\n")
        out.append("### 정리하기\n\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(sec.get("정리하기", []), 1)) + "\n")
        if sec.get("참고자료"):
            out.append("### 참고자료\n\n" + "\n".join(f"- {x}" for x in sec["참고자료"]) + "\n")
        out.append("---\n")
    target = d / f"{course}_강의텍스트.md"
    target.write_text("\n".join(out), encoding="utf-8")
    print(target, sum(len(v) for v in answers.values()), "questions")


if __name__ == "__main__":
    main()
