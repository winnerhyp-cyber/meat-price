# 수집 결과 점검 → status.json
#  - 이번에 수집한 종류마다, 오늘 받은 부위 수를 직전 수집일과 비교해요.
#  - 0건이거나 직전의 60% 미만이면 문제로 기록하고, 마지막 단계에서 작업을 "실패"로 표시해
#    깃허브가 저장소 주인에게 실패 메일을 보내게 해요. (화면 데이터는 받은 만큼 그대로 저장)
import glob, json, os, sys
from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))
base_dir = sys.argv[1] if len(sys.argv) > 1 else "parts"
try:
    planned = json.loads(os.environ.get("CATS") or "[]")
except Exception:
    planned = []
partial = bool((os.environ.get("IN_PARTS") or "").strip())

def load(p, default):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return default

def is_cat(r, cat):
    c = r.get("category") or ""
    return c == cat or c.startswith(cat + "(")

def parts_of(rows):
    return {r["part"] for r in rows if (r.get("total") or 0) > 0}

got = {}
for d in sorted(glob.glob(os.path.join(base_dir, "*"))):
    try:
        cat = open(os.path.join(d, "cat.txt"), encoding="utf-8").read().strip()
    except Exception:
        continue
    got[cat] = [r for r in load(os.path.join(d, "latest.json"), []) if is_cat(r, cat)]

hist = load("_src/history.json", [])
now = datetime.now(KST)
problems, cats = [], {}
for cat in planned:
    rows = got.get(cat, [])
    today = parts_of(rows)
    days = {r["day"] for r in rows}
    prev_days = sorted({r["day"] for r in hist if is_cat(r, cat) and r["day"] not in days and (r.get("total") or 0) > 0})
    prev = parts_of([r for r in hist if is_cat(r, cat) and prev_days and r["day"] == prev_days[-1]])
    cats[cat] = [len(today), len(prev)]
    if not today:
        problems.append(f"{cat}: 받은 단가가 없어요 (수집 실패)")
    elif not partial and prev and len(today) < 0.6 * len(prev):
        problems.append(f"{cat}: 부위 {len(today)}개만 받았어요 (직전 {len(prev)}개)")

if not planned:
    print("이번 실행은 수집 없음 (빠른 화면 갱신) → 점검 생략")
    sys.exit(0)

status = {"at": now.isoformat(timespec="minutes"), "ok": not problems, "cats": cats, "problems": problems}
json.dump(status, open("status.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for c, (a, b) in cats.items():
    print(f"{c}: 오늘 {a}개 부위 / 직전 {b}개")
summary = os.environ.get("GITHUB_STEP_SUMMARY")
lines = ["## 수집 점검", "✅ 이상 없음" if not problems else "⚠️ 문제 발견"] + [f"- {p}" for p in problems]
if summary:
    open(summary, "a", encoding="utf-8").write("\n".join(lines) + "\n")
if problems:
    print("\n".join(lines))
    open(os.environ.get("GITHUB_ENV", os.devnull), "a").write("COLLECT_PROBLEMS=" + " / ".join(problems) + "\n")
