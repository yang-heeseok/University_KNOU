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
        for n, q in enumerate(answers.get(title, []), 1):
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
