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

# ── 화면 점검: 사이트와 같은 규칙으로 "화면에 보일 날짜"를 계산해, 최신 수집일보다 오래됐으면 문제로 ──
#    (12월에 수입냉장우육이 12/12 단가에 멈췄던 것 같은 일을 바로 잡아내기 위해)
isX = lambda g: isinstance(g, str) and (g.startswith("국가:") or ":" in g)
merged = load("_src/history.json", [])
bycat = {}
for r in merged:
    bycat.setdefault(r.get("category") or "", {}).setdefault(r["day"], []).append(r)
for cat, byday in bycat.items():
    if partial and cat in planned:
        continue
    days = sorted(byday)
    last_n, full = 0, []
    for d in days:
        n = len([r for r in byday[d] if not isX(r.get("grade_f"))])
        if last_n == 0 or n >= 0.6 * last_n:
            full.append(d); last_n = n
    shown = full[-1] if full else days[-1]
    if shown < days[-1]:
        problems.append(f"{cat}: 화면이 {shown} 단가에 멈춰 있어요 (최신 수집 {days[-1]})")

# ── 주의(메일은 안 보냄): 일주일 전보다 부위 수가 크게 줄었으면 관리자 화면에만 표시 ──
warns = []
for cat in planned:
    byday = bycat.get(cat, {})
    days = sorted(byday)
    if len(days) < 2:
        continue
    last = days[-1]
    wk = (datetime.fromisoformat(last) - timedelta(days=7)).date().isoformat()
    old = [d for d in days if d <= wk]
    if not old:
        continue
    main = lambda d: parts_of([r for r in byday[d] if not isX(r.get("grade_f"))])
    a, b = len(main(last)), len(main(old[-1]))
    if b and a < 0.6 * b:
        warns.append(f"{cat}: 판매 중인 부위가 일주일 전 {b}개 → 지금 {a}개로 줄었어요 (금천미트 재고 변화일 수 있어요)")

if not planned and not problems:
    print("이번 실행은 수집 없음 (빠른 화면 갱신) · 화면 점검 이상 없음")
    sys.exit(0)

status = {"at": now.isoformat(timespec="minutes"), "ok": not problems, "cats": cats, "problems": problems, "warns": warns}
json.dump(status, open("status.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for c, (a, b) in cats.items():
    print(f"{c}: 오늘 {a}개 부위 / 직전 {b}개")
summary = os.environ.get("GITHUB_STEP_SUMMARY")
lines = ["## 수집 점검", "✅ 이상 없음" if not problems else "⚠️ 문제 발견"] + [f"- {p}" for p in problems] + [f"- (주의) {w}" for w in warns]
if summary:
    open(summary, "a", encoding="utf-8").write("\n".join(lines) + "\n")
if problems:
    print("\n".join(lines))
    open(os.environ.get("GITHUB_ENV", os.devnull), "a").write("COLLECT_PROBLEMS=" + " / ".join(problems) + "\n")
