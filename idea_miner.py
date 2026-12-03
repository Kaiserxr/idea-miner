#!/usr/bin/env python3
"""
Idea Miner
==========
Runs nonstop in the background: it invents an idea, searches several free
sources to see whether something like it already exists, saves the result,
waits a bit, and repeats. Stop it any time with Ctrl+C; next time it resumes
and never re-checks an idea it already checked.

No API keys, no paid AI, no extra installs: only Python 3.8+ standard library.

Sources it checks (all free):
  - DuckDuckGo web search   (general web: sites, articles, products)
  - Apple App Store search  (existing apps)
  - GitHub repositories     (existing code projects)
  - Hacker News             (launched side projects, "Show HN" posts)

Usage:
  python idea_miner.py                      # mine forever
  python idea_miner.py --max 30             # stop after 30 ideas
  python idea_miner.py --delay 60           # wait 60 s between ideas (gentler)
  python idea_miner.py --check "an app that reminds roommates to buy toilet paper"
  python idea_miner.py --ollama llama3.2    # pick which local Ollama model invents ideas
  python idea_miner.py --no-ollama          # only use the built-in idea mixer

If Ollama (https://ollama.com) is running, the miner finds it automatically
and lets it invent most of the ideas. Nothing is sent to any paid service.

Results go into the folder  idea_miner_data/ :
  report.html     open in your browser; most promising ideas at the top
  promising.csv   only ideas that looked new
  checked.jsonl   everything it ever checked (used to resume)

Note: "possibly new" means "these free searches found no close match".
It is a strong hint, not proof. Always double-check your favourites by hand.
"""

import argparse
import csv
import html
import json
import os
import random
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

DATA_DIR = Path("idea_miner_data")
CHECKED_FILE = DATA_DIR / "checked.jsonl"
PROMISING_FILE = DATA_DIR / "promising.csv"
REPORT_FILE = DATA_DIR / "report.html"

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
TIMEOUT = 20

EXISTS_AT = 0.99    # a single result mentions every part of the idea
SIMILAR_AT = 0.60   # a result mentions most parts of the idea

# ---------------------------------------------------------------------------
# Building blocks for ideas
#   Each entry: (text shown in the idea, [words that count as a match])
#   The match words include synonyms so "dog" also matches "pet", "puppy"...
# ---------------------------------------------------------------------------

AUDIENCES = [
    ("students", ["student", "college", "university", "school"]),
    ("nurses", ["nurse", "nursing"]),
    ("truck drivers", ["trucker", "truck"]),
    ("new parents", ["parent", "baby", "newborn"]),
    ("dog owners", ["dog", "pet", "puppy"]),
    ("gamers", ["gamer", "gaming", "game"]),
    ("beginner programmers", ["programmer", "coder", "developer", "coding"]),
    ("small restaurant owners", ["restaurant", "cafe"]),
    ("elderly people living alone", ["elderly", "senior", "older"]),
    ("musicians", ["musician", "band"]),
    ("home gardeners", ["garden", "gardener", "plant"]),
    ("roommates", ["roommate", "flatmate", "housemate"]),
    ("teachers", ["teacher", "classroom"]),
    ("freelancers", ["freelancer", "freelance"]),
    ("runners", ["runner", "running"]),
    ("cyclists", ["cyclist", "bike", "cycling"]),
    ("language learners", ["language", "learner"]),
    ("researchers", ["researcher", "research", "lab"]),
    ("international students", ["international", "abroad"]),
    ("night-shift workers", ["night", "shift"]),
    ("chess players", ["chess"]),
    ("home cooks", ["cook", "cooking", "recipe"]),
    ("volunteers", ["volunteer"]),
    ("people who just moved to a new city", ["moved", "newcomer", "relocat"]),
    ("small online sellers", ["seller", "etsy", "shop"]),
    ("hikers", ["hiker", "hiking", "trail"]),
    ("people caring for a sick family member", ["caregiver", "caring"]),
    ("club and team captains", ["club", "team", "captain"]),
]

PROBLEMS = [
    ("remember what they promised other people", ["promise", "commitment"]),
    ("split shared costs fairly", ["split", "expense", "cost"]),
    ("practice a skill for 5 minutes a day", ["practice", "daily", "skill"]),
    ("swap things they no longer need", ["swap", "trade", "exchange"]),
    ("rehearse a difficult conversation", ["conversation", "rehears", "difficult"]),
    ("keep track of what they lend and borrow", ["lend", "borrow", "loan"]),
    ("plan meals from what is already in the fridge", ["meal", "fridge", "leftover"]),
    ("stay focused during long tasks", ["focus", "concentrat"]),
    ("learn from their past mistakes", ["mistake", "error", "lesson"]),
    ("find a quiet place to work nearby", ["quiet", "study spot", "workspace"]),
    ("hand over their routine to someone covering for them", ["handover", "cover", "instruction"]),
    ("make decisions faster", ["decision", "decide", "choose"]),
    ("keep a habit going without burning out", ["habit", "streak", "burnout"]),
    ("get honest feedback anonymously", ["feedback", "anonymous"]),
    ("organize old photos and memories", ["photo", "memories", "album"]),
    ("prepare for emergencies", ["emergency", "prepar"]),
    ("stop wasting money on forgotten subscriptions", ["subscription", "recurring"]),
    ("find others with the same niche hobby", ["hobby", "community", "niche"]),
    ("compare their progress with their past self", ["progress", "past self", "improvement"]),
    ("never miss paperwork deadlines", ["deadline", "paperwork", "form"]),
    ("warm up before a performance or exam", ["warm up", "warmup", "pre-exam", "nerves"]),
    ("notice when they are about to quit", ["quit", "give up", "motivation"]),
    ("share skills with neighbors", ["neighbor", "neighbour", "skill share"]),
    ("reduce food waste", ["food waste", "waste"]),
    ("keep notes about the people they meet", ["contact", "people", "networking"]),
]

METHODS = [
    ("using only photos", ["photo", "picture", "camera"]),
    ("with a 1-minute weekly check-in", ["weekly", "check-in", "checkin"]),
    ("by turning it into a game", ["game", "gamif"]),
    ("with a shared QR code", ["qr"]),
    ("by pairing them with a buddy", ["buddy", "partner", "pair"]),
    ("with an app that works fully offline", ["offline"]),
    ("by voice only, with no typing", ["voice", "speak"]),
    ("with a browser extension", ["extension", "chrome", "browser"]),
    ("with a Discord bot", ["discord", "bot"]),
    ("with a tappable NFC sticker", ["nfc", "sticker", "tag"]),
    ("with a printable paper template", ["printable", "paper", "template"]),
    ("over plain text messages (SMS)", ["sms", "text message"]),
    ("with a smartwatch", ["watch", "wearable"]),
    ("with spaced repetition", ["spaced repetition", "flashcard"]),
    ("on a shared map", ["map"]),
    ("with a group leaderboard", ["leaderboard", "competition"]),
    ("with an e-ink display at home", ["e-ink", "eink", "display"]),
    ("with a daily one-question prompt", ["daily question", "prompt", "journal"]),
]

STOPWORDS = set("""
a an the and or but for to of in on at by with without from into onto over
that this these those it its is are be been being was were their them they
who whom which what when where why how all any some more most other such
only own same so than too very can will just should now app tool website
help helps helping using use make makes people someone something them
""".split())

# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def fetch(url, data=None, headers=None):
    """Download a URL and return the text. Raises on network errors."""
    h = {"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"}
    if headers:
        h.update(headers)
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers=h)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read().decode("utf-8", errors="replace")


def clean(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def normalize(text):
    return " " + re.sub(r"[^a-z0-9]+", " ", (text or "").lower()) + " "


def group_matches(group, text_norm):
    """True if any word/phrase of the group appears in the text.
    Matches word starts, so 'gamif' matches 'gamified' and 'student' matches 'students'."""
    for w in group:
        w = normalize(w).strip()
        if w and (" " + w) in text_norm:
            return True
    return False


def keywords_from_text(text, limit=8):
    """For free-text ideas: turn the sentence into keyword groups."""
    words = re.findall(r"[a-zA-Z][a-zA-Z\-]+", text.lower())
    seen, groups = set(), []
    for w in words:
        if w in STOPWORDS or len(w) < 3:
            continue
        stem = w[:-1] if w.endswith("s") and len(w) > 4 else w
        if stem not in seen:
            seen.add(stem)
            groups.append([stem])
        if len(groups) >= limit:
            break
    return groups

# ---------------------------------------------------------------------------
# Idea generators
# ---------------------------------------------------------------------------

def template_idea(rng):
    a = rng.randrange(len(AUDIENCES))
    p = rng.randrange(len(PROBLEMS))
    m = rng.randrange(len(METHODS))
    text = (f"Help {AUDIENCES[a][0]} {PROBLEMS[p][0]} {METHODS[m][0]}.")
    return {
        "key": f"t-{a}-{p}-{m}",
        "idea": text,
        "groups": [AUDIENCES[a][1], PROBLEMS[p][1], METHODS[m][1]],
        "short_query": f"{AUDIENCES[a][1][0]} {PROBLEMS[p][1][0]} {METHODS[m][1][0]}",
        "core_query": f"{AUDIENCES[a][1][0]} {PROBLEMS[p][1][0]}",
    }


OLLAMA_URL = "http://localhost:11434"
PREFERRED_MODELS = ["llama3.2", "llama3.1", "qwen2.5", "gemma3", "gemma2", "mistral", "phi3"]

FIELDS = ["health", "money", "school", "work", "travel", "food", "pets", "sports", "music",
          "gaming", "home", "family", "friendship", "hobbies", "environment", "safety",
          "learning", "fashion", "cars", "local community", "science", "art", "events"]


def find_ollama_model(wanted):
    """Return a model name if Ollama is running on this computer, else None.
    wanted = 'auto' picks the best installed model; any other value is used as-is."""
    try:
        with urllib.request.urlopen(OLLAMA_URL + "/api/tags", timeout=3) as resp:
            installed = [m["name"] for m in json.loads(resp.read()).get("models", [])]
    except Exception:
        return None
    if not installed:
        log("Ollama is running but has no models. Run:  ollama pull llama3.2")
        return None
    if wanted != "auto":
        for name in installed:
            if name == wanted or name.split(":")[0] == wanted:
                return name
        log(f"Model '{wanted}' is not installed (you have: {', '.join(installed)}). "
            f"Install it with:  ollama pull {wanted}")
        return None
    for pref in PREFERRED_MODELS:
        for name in installed:
            if name.split(":")[0] == pref:
                return name
    return installed[0]


def ollama_idea(model, rng):
    """Ask a local Ollama model (free, runs on your own computer) for one idea
    plus the keywords to search for it."""
    who = rng.choice(AUDIENCES)[0]
    field = rng.choice(FIELDS)
    twist = rng.choice(METHODS)[0] if rng.random() < 0.4 else "any format you like"
    prompt = f"""Invent ONE specific, unusual, buildable app/website/tool idea.
Target users: {who}. Life area: {field}. How it works: {twist}.
It must solve a real, concrete annoyance. Avoid generic ideas (to-do lists, fitness trackers, chatbots).

Reply with JSON only, in exactly this shape:
{{"idea": "one sentence, under 25 words",
  "parts": [["main word", "synonym", "synonym"], ["main word", "synonym"], ["main word", "synonym"]],
  "search": "3 to 5 word web search query"}}
"parts" = the 3 or 4 essential parts of the idea (who, what problem, how), each with short synonyms."""
    req = urllib.request.Request(
        OLLAMA_URL + "/api/generate",
        data=json.dumps({"model": model, "prompt": prompt, "stream": False,
                         "format": "json",
                         "options": {"temperature": 1.0}}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as resp:
        raw = json.loads(resp.read())["response"]

    try:
        data = json.loads(raw)
        text = str(data["idea"]).strip()
        groups = [[str(w).lower() for w in part if str(w).strip()]
                  for part in data.get("parts", []) if isinstance(part, list) and part]
        search = str(data.get("search", "")).strip()
    except (json.JSONDecodeError, KeyError, TypeError):
        raise ValueError("model's reply wasn't in the expected format")
    if len(text) < 15:
        raise ValueError("model returned an empty or too-short idea")
    if len(groups) < 2:
        groups = keywords_from_text(text, limit=5)
    groups = groups[:5]
    if not search:
        search = " ".join(g[0] for g in groups)
    return {"key": "o-" + normalize(text).strip()[:120], "idea": text,
            "groups": groups, "short_query": search,
            "core_query": " ".join(g[0] for g in groups[:3])}


def free_text_idea(text):
    groups = keywords_from_text(text)
    words = " ".join(g[0] for g in groups)
    return {"key": "u-" + normalize(text).strip()[:120], "idea": text,
            "groups": groups, "short_query": words,
            "core_query": " ".join(g[0] for g in groups[:4])}

# ---------------------------------------------------------------------------
# Search sources. Each returns a list of {source, title, text, url}
# ---------------------------------------------------------------------------

def search_duckduckgo(query):
    page = fetch("https://html.duckduckgo.com/html/", data={"q": query})
    if "anomaly" in page.lower() or "captcha" in page.lower():
        raise RuntimeError("DuckDuckGo asked for a captcha (too many searches)")
    results = []
    blocks = re.split(r'class="result results_links', page)[1:]
    for b in blocks[:15]:
        m = re.search(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', b, re.S)
        if not m:
            continue
        url = html.unescape(m.group(1))
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        if "uddg" in q:
            url = q["uddg"][0]
        s = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', b, re.S)
        results.append({"source": "Web", "title": clean(m.group(2)),
                        "text": clean(s.group(1)) if s else "", "url": url})
    return results


def search_appstore(query):
    url = ("https://itunes.apple.com/search?" +
           urllib.parse.urlencode({"term": query, "entity": "software", "limit": 25}))
    data = json.loads(fetch(url))
    return [{"source": "App Store", "title": r.get("trackName", ""),
             "text": (r.get("description") or "")[:1500],
             "url": r.get("trackViewUrl", "")} for r in data.get("results", [])]


def search_github(query):
    url = ("https://api.github.com/search/repositories?" +
           urllib.parse.urlencode({"q": query, "per_page": 20}))
    headers = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    data = json.loads(fetch(url, headers=headers))
    return [{"source": "GitHub", "title": r.get("full_name", ""),
             "text": r.get("description") or "", "url": r.get("html_url", "")}
            for r in data.get("items", [])]


def search_hackernews(query):
    url = ("https://hn.algolia.com/api/v1/search?" +
           urllib.parse.urlencode({"query": query, "tags": "story", "hitsPerPage": 20}))
    data = json.loads(fetch(url))
    return [{"source": "Hacker News", "title": h.get("title") or "",
             "text": clean(h.get("story_text") or ""),
             "url": h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}"}
            for h in data.get("hits", [])]


# name -> (function, which query to use)
SOURCES = {
    "Web":         (search_duckduckgo, ["short_query", "core_query"]),
    "App Store":   (search_appstore,   ["core_query"]),
    "GitHub":      (search_github,     ["core_query"]),
    "Hacker News": (search_hackernews, ["core_query"]),
}

# If a source keeps failing (rate limit), rest it for a while.
cooldown_until = {name: 0.0 for name in SOURCES}

# ---------------------------------------------------------------------------
# Checking one idea
# ---------------------------------------------------------------------------

def check_idea(idea):
    all_results, ok_sources, failed = [], [], []
    for name, (func, query_keys) in SOURCES.items():
        if time.time() < cooldown_until[name]:
            failed.append(f"{name} (resting)")
            continue
        got_any = False
        for qk in query_keys:
            try:
                res = func(idea[qk])
                all_results.extend(res)
                got_any = True
            except Exception as e:  # network error, rate limit, site change...
                log(f"   ! {name} failed: {str(e)[:80]}")
                cooldown_until[name] = time.time() + 10 * 60  # rest 10 minutes
                break
            time.sleep(2)  # be polite between requests
        (ok_sources if got_any else failed).append(name)

    # Score: how many parts of the idea does each result mention?
    n = len(idea["groups"]) or 1
    scored = []
    for r in all_results:
        text = normalize(r["title"] + " " + r["text"])
        hits = sum(group_matches(g, text) for g in idea["groups"])
        scored.append((hits / n, r))
    scored.sort(key=lambda x: x[0], reverse=True)

    best = scored[0][0] if scored else 0.0
    close = [r for s, r in scored if s >= SIMILAR_AT]

    if len(ok_sources) < 2:
        verdict = "NOT CHECKED"   # too many sources failed; retry later
    elif best >= EXISTS_AT:
        verdict = "EXISTS"
    elif best >= SIMILAR_AT:
        verdict = "SIMILAR EXISTS"
    else:
        verdict = "POSSIBLY NEW"

    return {
        "time": datetime.now().isoformat(timespec="seconds"),
        "key": idea["key"],
        "idea": idea["idea"],
        "verdict": verdict,
        "best_score": round(best, 2),
        "close_matches": len(close),
        "sources_ok": ok_sources,
        "sources_failed": failed,
        "top_matches": [{"score": round(s, 2), **{k: r[k] for k in ("source", "title", "url")}}
                        for s, r in scored[:5]],
    }

# ---------------------------------------------------------------------------
# Saving results
# ---------------------------------------------------------------------------

def load_checked():
    records = []
    if CHECKED_FILE.exists():
        with open(CHECKED_FILE, encoding="utf-8") as f:
            for line in f:
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return records


def save_record(rec):
    DATA_DIR.mkdir(exist_ok=True)
    with open(CHECKED_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    if rec["verdict"] == "POSSIBLY NEW":
        new_file = not PROMISING_FILE.exists()
        with open(PROMISING_FILE, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new_file:
                w.writerow(["time", "idea", "best_score", "sources_checked"])
            w.writerow([rec["time"], rec["idea"], rec["best_score"],
                        ", ".join(rec["sources_ok"])])


VERDICT_ORDER = {"POSSIBLY NEW": 0, "SIMILAR EXISTS": 1, "EXISTS": 2, "NOT CHECKED": 3}
VERDICT_COLOR = {"POSSIBLY NEW": "#1a7f37", "SIMILAR EXISTS": "#b35900",
                 "EXISTS": "#8a8a8a", "NOT CHECKED": "#6b6bd6"}


def write_report(records):
    latest = {}
    for r in records:            # keep the newest result per idea
        latest[r["key"]] = r
    rows = sorted(latest.values(),
                  key=lambda r: (VERDICT_ORDER.get(r["verdict"], 9), r["best_score"]))
    counts = {v: sum(1 for r in rows if r["verdict"] == v) for v in VERDICT_ORDER}

    out = []
    for r in rows:
        matches = "".join(
            f'<li><span class="src">{html.escape(m["source"])}</span> '
            f'<a href="{html.escape(m["url"])}" target="_blank">{html.escape(m["title"][:90]) or "(link)"}</a> '
            f'<span class="sc">{int(m["score"]*100)}% match</span></li>'
            for m in r["top_matches"][:3])
        out.append(
            f'<tr data-v="{r["verdict"]}"><td><span class="badge" style="background:{VERDICT_COLOR.get(r["verdict"], "#999")}">'
            f'{r["verdict"]}</span></td><td class="idea">{html.escape(r["idea"])}</td>'
            f'<td><ul>{matches or "<li>No results</li>"}</ul></td>'
            f'<td class="t">{r["time"].replace("T", " ")}</td></tr>')

    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<title>Idea Miner report</title>
<style>
body{{font-family:system-ui,sans-serif;margin:24px;color:#222;background:#fafafa}}
h1{{margin:0 0 4px}} .sub{{color:#666;margin-bottom:16px}}
.filters button{{margin-right:6px;padding:6px 10px;border:1px solid #ccc;background:#fff;border-radius:6px;cursor:pointer}}
table{{border-collapse:collapse;width:100%;background:#fff;margin-top:12px}}
td{{border-bottom:1px solid #eee;padding:10px;vertical-align:top}}
.badge{{color:#fff;padding:3px 8px;border-radius:10px;font-size:12px;white-space:nowrap}}
.idea{{font-weight:600;max-width:420px}} ul{{margin:0;padding-left:16px;font-size:13px}}
.src{{color:#555;font-size:11px;text-transform:uppercase}} .sc{{color:#888;font-size:11px}}
.t{{color:#888;font-size:12px;white-space:nowrap}}
</style></head><body>
<h1>Idea Miner</h1>
<div class="sub">Updated {datetime.now():%Y-%m-%d %H:%M} &middot; {len(rows)} ideas checked &middot;
{counts["POSSIBLY NEW"]} possibly new &middot; {counts["SIMILAR EXISTS"]} similar exists &middot; {counts["EXISTS"]} exists.
Refresh this page to see new results.</div>
<div class="filters">
<button onclick="f('')">All</button><button onclick="f('POSSIBLY NEW')">Possibly new</button>
<button onclick="f('SIMILAR EXISTS')">Similar exists</button><button onclick="f('EXISTS')">Exists</button></div>
<table>{''.join(out)}</table>
<script>function f(v){{document.querySelectorAll('tr').forEach(t=>t.style.display=(!v||t.dataset.v===v)?'':'none')}}</script>
</body></html>"""
    DATA_DIR.mkdir(exist_ok=True)
    REPORT_FILE.write_text(page, encoding="utf-8")

# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def print_result(rec):
    log(f"   => {rec['verdict']}  (best match {int(rec['best_score']*100)}%, "
        f"sources: {', '.join(rec['sources_ok']) or 'none'})")
    for m in rec["top_matches"][:2]:
        log(f"      {m['source']}: {m['title'][:70]}  [{int(m['score']*100)}%]")


def main():
    ap = argparse.ArgumentParser(description="Invent ideas and check if they already exist.")
    ap.add_argument("--max", type=int, default=0, help="stop after N ideas (0 = run forever)")
    ap.add_argument("--delay", type=float, default=30, help="seconds to wait between ideas (default 30)")
    ap.add_argument("--check", type=str, help="check one idea you type, then stop")
    ap.add_argument("--ollama", type=str, default="auto",
                    help="Ollama model to invent ideas (default: auto-detect; e.g. llama3.2)")
    ap.add_argument("--no-ollama", action="store_true",
                    help="don't use Ollama; only use the built-in idea mixer")
    ap.add_argument("--mix", type=float, default=0.8,
                    help="share of ideas made by Ollama when it's available (0 to 1, default 0.8)")
    ap.add_argument("--seed", type=int, default=None, help="random seed (optional)")
    args = ap.parse_args()

    DATA_DIR.mkdir(exist_ok=True)
    records = load_checked()
    done_keys = {r["key"] for r in records if r["verdict"] != "NOT CHECKED"}
    rng = random.Random(args.seed)

    if args.check:
        idea = free_text_idea(args.check)
        log(f"Checking: {idea['idea']}")
        rec = check_idea(idea)
        print_result(rec)
        save_record(rec)
        records.append(rec)
        write_report(records)
        log(f"Report: {REPORT_FILE.resolve()}")
        return

    total_combos = len(AUDIENCES) * len(PROBLEMS) * len(METHODS)
    model = None if args.no_ollama else find_ollama_model(args.ollama)
    if model:
        log(f"Using Ollama model '{model}' for {int(args.mix*100)}% of ideas (free, runs on your computer).")
    elif not args.no_ollama:
        log("Ollama not found, so using the built-in idea mixer only. "
            "(Install it from https://ollama.com and run: ollama pull llama3.2)")
    log(f"Idea Miner started. {len(done_keys)} ideas already checked "
        f"({total_combos} possible template ideas).")
    log(f"Open this file in your browser to see results: {REPORT_FILE.resolve()}")
    log("Press Ctrl+C to stop. It will resume where it left off next time.\n")

    count = 0
    ollama_fails = 0
    try:
        while args.max == 0 or count < args.max:
            # 1. invent an idea we have not checked yet
            idea = None
            for _ in range(200):
                use_ai = model and rng.random() < args.mix
                try:
                    cand = ollama_idea(model, rng) if use_ai else template_idea(rng)
                    if use_ai:
                        ollama_fails = 0
                except Exception as e:
                    ollama_fails += 1
                    log(f"Ollama had a problem ({str(e)[:80]}); using a built-in idea this time.")
                    if ollama_fails >= 3:
                        log("Ollama keeps failing, so switching to built-in ideas only. "
                            "Restart the miner once Ollama works again.")
                        model = None
                    cand = template_idea(rng)
                if cand["key"] not in done_keys:
                    idea = cand
                    break
            if idea is None:
                log("Ran out of new template ideas! Add more building blocks at the top of the file.")
                break

            # 2. search for it
            count += 1
            log(f"#{count}  {idea['idea']}")
            rec = check_idea(idea)
            print_result(rec)

            # 3. save
            save_record(rec)
            records.append(rec)
            if rec["verdict"] != "NOT CHECKED":
                done_keys.add(idea["key"])
            write_report(records)

            # 4. rest, then repeat (longer rest if everything is failing)
            wait = args.delay if rec["verdict"] != "NOT CHECKED" else max(args.delay, 300)
            time.sleep(wait * rng.uniform(0.8, 1.2))
    except KeyboardInterrupt:
        print()
        log("Stopped. Your results are saved; run again to continue.")

    write_report(records)
    log(f"Report: {REPORT_FILE.resolve()}")


if __name__ == "__main__":
    main()
