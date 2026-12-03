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
  - Web search (DuckDuckGo)
  - Apple App Store search  (existing apps)
  - GitHub repositories     (existing code projects)
  - Hacker News             (launched side projects, "Show HN" posts)

Usage:
  python idea_miner.py                      # mine forever
  python idea_miner.py --max 30             # stop after 30 ideas
  python idea_miner.py --delay 60           # wait 60 s between ideas (gentler)
  python idea_miner.py --check "an app that reminds roommates to buy toilet paper"
  python idea_miner.py --ollama llama3.2    # pick which local Ollama model to use
  python idea_miner.py --no-ollama          # only use the built-in idea mixer

If Ollama (https://ollama.com) is running, the miner finds it automatically and
uses it twice: to invent sensible ideas, and as a judge that reads the search
results and decides whether any of them really does the same thing.
Nothing is sent to any paid service.

Results go into the folder  idea_miner_data/ :
  report.html     open in your browser; most promising ideas at the top
  promising.csv   only ideas that looked new
  checked.jsonl   everything it ever checked (used to resume)

Note: "possibly new" means "these free searches found no close match".
It is a strong hint, not proof. Always double-check your favourites by hand.
"""

import argparse
import base64
import csv
import html
import json
import os
import random
import re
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
MATCH_TEXT_CHARS = 300   # only read the title + start of each result (long texts match everything)
HEAD_CHARS = 130         # the main problem must appear this early (title or first sentence)

OLLAMA_URL = "http://localhost:11434"
PREFERRED_MODELS = ["llama3.2", "llama3.1", "qwen2.5", "gemma3", "gemma2", "mistral", "phi3"]

# ---------------------------------------------------------------------------
# Building blocks for ideas (used when Ollama is not available)
#
#   AUDIENCES: (text, [match words])
#   PROBLEMS:  (text, [match words], {kinds})
#   METHODS:   (text, [match words], {kinds})
#
# Match words are specific phrases on purpose: a result only counts as
# matching a part if it uses one of these. A method is only paired with a
# problem when they share a "kind", so ideas make sense:
#   S = social/shared   P = personal   L = learning   H = home/physical   W = computer
# ---------------------------------------------------------------------------

AUDIENCES = [
    ("students", ["student", "college", "university"]),
    ("nurses", ["nurse", "nursing"]),
    ("truck drivers", ["truck driver", "trucker", "trucking"]),
    ("new parents", ["new parent", "parent", "baby", "newborn"]),
    ("dog owners", ["dog", "puppy", "pet owner"]),
    ("gamers", ["gamer", "gaming"]),
    ("beginner programmers", ["programmer", "coder", "developer", "coding"]),
    ("small restaurant owners", ["restaurant", "cafe owner"]),
    ("elderly people living alone", ["elderly", "senior citizen", "seniors", "older adult", "aging"]),
    ("musicians", ["musician", "band member"]),
    ("home gardeners", ["garden", "gardener", "plant care"]),
    ("roommates", ["roommate", "flatmate", "housemate"]),
    ("teachers", ["teacher", "classroom"]),
    ("freelancers", ["freelancer", "freelance"]),
    ("runners", ["runner", "running"]),
    ("cyclists", ["cyclist", "cycling", "bike"]),
    ("language learners", ["language learn", "learn a language", "language learner"]),
    ("researchers", ["researcher", "research lab", "phd", "scientist"]),
    ("international students", ["international student", "study abroad", "foreign student"]),
    ("night-shift workers", ["night shift", "shift worker"]),
    ("chess players", ["chess"]),
    ("home cooks", ["home cook", "cooking", "recipe"]),
    ("volunteers", ["volunteer"]),
    ("people who just moved to a new city", ["new city", "newcomer", "relocat", "expat", "moved to"]),
    ("small online sellers", ["online seller", "etsy", "shop owner"]),
    ("hikers", ["hiker", "hiking", "trail"]),
    ("people caring for a sick family member", ["caregiver", "caring for", "family caregiver"]),
    ("club and team captains", ["team captain", "club organizer", "club leader", "sports team"]),
]

PROBLEMS = [
    ("remember what they promised other people", ["promise", "commitment"], {"P", "S"}),
    ("split shared costs fairly", ["split bill", "split expense", "split cost", "shared expense",
                                   "bill splitting", "expense shar", "splitwise"], {"S"}),
    ("practice a skill for 5 minutes a day", ["practice", "microlearning", "micro learning"], {"L", "P"}),
    ("swap things they no longer need", ["swap", "barter", "item exchange", "trade item"], {"S"}),
    ("rehearse a difficult conversation", ["rehears", "conversation practice", "practice conversation",
                                           "role play", "roleplay"], {"L", "P"}),
    ("keep track of what they lend and borrow", ["lend", "borrow"], {"S", "H"}),
    ("plan meals from what is already in the fridge", ["fridge", "leftover", "pantry", "what to cook"], {"H", "P"}),
    ("stay focused during long tasks", ["focus", "concentrat", "distraction"], {"P", "W"}),
    ("learn from their past mistakes", ["mistake", "error log", "lessons learned"], {"L", "P"}),
    ("find a quiet place to work nearby", ["quiet place", "quiet spot", "study spot", "work spot",
                                           "noise level"], {"S"}),
    ("hand over their routine to someone covering for them", ["handover", "hand over", "handoff",
                                                              "sitter instructions"], {"H", "S"}),
    ("make decisions faster", ["decision", "decide"], {"P"}),
    ("keep a habit going without burning out", ["habit", "streak"], {"P"}),
    ("get honest feedback anonymously", ["anonymous feedback", "anonymous"], {"S", "W"}),
    ("organize old photos and memories", ["photo organiz", "organize photos", "memories", "photo album"], {"P", "H"}),
    ("prepare for emergencies", ["emergency"], {"H", "S"}),
    ("stop wasting money on forgotten subscriptions", ["subscription"], {"P", "W"}),
    ("find others with the same niche hobby", ["hobby", "hobbies"], {"S"}),
    ("compare their progress with their past self", ["track progress", "progress track", "past self",
                                                     "progress photo"], {"P", "L"}),
    ("never miss paperwork deadlines", ["deadline", "paperwork"], {"P"}),
    ("calm their nerves before a performance or exam", ["nerves", "warm up", "warmup", "pre-exam",
                                                        "performance anxiety", "test anxiety"], {"L", "P"}),
    ("notice when they are about to give up", ["give up", "giving up", "quit", "motivation"], {"P", "S"}),
    ("share skills with neighbors", ["skill shar", "skill swap", "neighbor", "neighbour"], {"S"}),
    ("reduce food waste", ["food waste"], {"H", "S"}),
    ("remember details about the people they meet", ["personal crm", "contact notes", "remember names",
                                                     "people notes", "networking"], {"P", "S"}),
]

METHODS = [
    ("using only photos", ["photo", "picture", "camera", "snap"], {"P", "H"}),
    ("with a 1-minute weekly check-in", ["weekly check", "check-in", "checkin"], {"P", "S"}),
    ("by turning it into a game", ["gamif", "game"], {"L", "P", "S"}),
    ("with a shared QR code", ["qr"], {"S", "H"}),
    ("by pairing them with a buddy", ["buddy", "accountability partner", "pair"], {"S", "L", "P"}),
    ("with an app that works fully offline", ["offline"], {"P"}),
    ("by voice only, with no typing", ["voice", "speak"], {"P"}),
    ("with a browser extension", ["browser extension", "chrome extension", "extension"], {"W"}),
    ("with a Discord bot", ["discord"], {"S", "W"}),
    ("with a tappable NFC sticker", ["nfc"], {"H"}),
    ("with a printable paper template", ["printable", "worksheet", "template"], {"P", "H"}),
    ("over plain text messages (SMS)", ["sms", "text message", "texting"], {"S", "P"}),
    ("with a smartwatch", ["smartwatch", "apple watch", "wear os", "wearable"], {"P"}),
    ("with spaced repetition", ["spaced repetition", "flashcard"], {"L"}),
    ("on a shared map", ["map"], {"S"}),
    ("with a group leaderboard", ["leaderboard"], {"S", "L"}),
    ("with an e-ink display at home", ["e-ink", "eink", "e-paper", "epaper"], {"H"}),
    ("with a daily one-question prompt", ["daily question", "daily prompt", "one question"], {"P", "L"}),
]

SITUATIONS = [
    "waiting at a laundromat", "the night before a group project is due", "a long airport layover",
    "moving into a new apartment", "the first week at a new job", "splitting a restaurant bill",
    "a power outage at night", "planning a surprise party", "returning a library book late",
    "a delayed train", "a kid's birthday party", "a rainy weekend with nothing to do",
    "a broken washing machine", "learning a new song", "a long road trip with friends",
    "a club meeting where nobody shows up", "a noisy upstairs neighbor", "a lost package",
    "a job interview tomorrow", "a crowded gym", "lending a book to a friend",
    "a sick day at home", "the end of a semester", "hosting family for the holidays",
    "a parking ticket", "an exam week", "a dead phone battery while out", "a garage sale",
    "a recipe that went wrong", "a forgotten password", "a pet that won't eat",
    "a shared car between siblings", "volunteering at a food bank", "a hackathon weekend",
    "a hiking trip with no signal", "a first apartment budget", "a group chat that's too busy",
    "practicing for a driving test", "a team practice that runs late", "a power bill that doubled",
]

FIELDS = ["health", "money", "school", "work", "travel", "food", "pets", "sports", "music",
          "gaming", "home", "family", "friendship", "hobbies", "environment", "safety",
          "learning", "fashion", "cars", "local community", "science", "art", "events"]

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
# Ollama (free local AI) helpers
# ---------------------------------------------------------------------------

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


def ask_ollama_json(model, prompt, temperature):
    req = urllib.request.Request(
        OLLAMA_URL + "/api/generate",
        data=json.dumps({"model": model, "prompt": prompt, "stream": False,
                         "format": "json", "options": {"temperature": temperature}}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        raw = json.loads(resp.read())["response"]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        raise ValueError("model's reply wasn't in the expected format")

# ---------------------------------------------------------------------------
# Idea generators
# ---------------------------------------------------------------------------

def template_idea(rng):
    a = rng.randrange(len(AUDIENCES))
    p = rng.randrange(len(PROBLEMS))
    fitting = [i for i, m in enumerate(METHODS) if m[2] & PROBLEMS[p][2]]
    m = rng.choice(fitting)
    text = f"Help {AUDIENCES[a][0]} {PROBLEMS[p][0]} {METHODS[m][0]}."
    return {
        "key": f"t-{a}-{p}-{m}",
        "idea": text,
        "groups": [AUDIENCES[a][1], PROBLEMS[p][1], METHODS[m][1]],
        "core": 1,   # the problem is the part that matters most
        "short_query": f"{AUDIENCES[a][1][0]} {PROBLEMS[p][1][0]} {METHODS[m][1][0]}",
        "app_query": f"{AUDIENCES[a][1][0]} {PROBLEMS[p][1][0]} app",
        "core_query": f"{PROBLEMS[p][1][0]}",
        "by": "mixer",
    }


BANNED_WORDS = ["ai-powered", "ai powered", "ai-driven", "personalized", "personalised", "platform",
                "automat", "smart ", "seamless", "all-in-one", "one place", "streamline",
                "optimiz", "tailored", "leverag", "revolution", "chatbot", "assistant", "tailor-made",
                "lost & found", "lost and found", "social network", "marketplace for"]


def ollama_idea(model, rng, min_score=7):
    """Ask a local Ollama model for one idea plus the keywords to search for it.
    The model also rates its own idea; weak or buzzwordy ideas are thrown away."""
    who = rng.choice(AUDIENCES)[0]
    situation = rng.choice(SITUATIONS)
    prompt = f"""You invent small, specific SOFTWARE ideas that a student could build:
an app, website, browser extension, chat bot, or small online tool. Not a physical product.
Target users: {who}. Situation: {situation}.

A good idea names ONE concrete annoyance and ONE concrete way to fix it.
Examples of the style (do NOT reuse them):
- A QR sticker on the shared fridge: roommates scan it when they finish something, and it goes on a shared shopping list.
- A Discord bot that pings a study group when someone hasn't checked in by 9pm, so nobody silently drops out.
- A printable card for hikers showing the bail-out points of a trail, generated from a GPX file.

Rules: no buzzwords (AI-powered, personalized, platform, automated, smart, all-in-one).
No generic apps (to-do list, expense tracker, meal planner, scheduler, calendar, fitness tracker,
lost-and-found, social network, marketplace, chatbot).

Think of 3 different frustrating moments these users have in this situation, with a
software fix for each. Then pick the ONE fix that is most unusual and least likely to exist already.
Describe only that one.

Reply with JSON only:
{{"annoyance": "the frustrating moment, one sentence",
  "idea": "the software that fixes it, one sentence, under 25 words",
  "who": ["users, 1-3 words", "synonym"],
  "problem": ["core job, 2-3 words", "synonym phrase", "synonym phrase"],
  "how": ["mechanism, 1-2 words", "synonym"],
  "search": "4-6 word query someone would type to find an existing product like this",
  "usefulness": 1-10}}"""
    data = ask_ollama_json(model, prompt, temperature=1.0)
    text = str(data.get("idea", "")).strip()
    if len(text.split()) < 7:
        raise LowQuality(f"too vague: {text[:60]}")
    low = text.lower() + " "
    bad = [w.strip() for w in BANNED_WORDS if w in low]
    if bad:
        raise LowQuality(f"buzzword '{bad[0]}' in: {text[:60]}")
    try:
        score = float(data.get("usefulness", 10))
    except (TypeError, ValueError):
        score = 10
    if score < min_score:
        raise LowQuality(f"model rated its own idea {score:g}/10")

    def part(name):
        v = data.get(name, [])
        if isinstance(v, str):
            v = [v]
        return [str(w).lower().strip() for w in v if str(w).strip()]

    groups = [g for g in (part("who"), part("problem"), part("how")) if g]
    core = 1 if len(groups) == 3 else None
    if len(groups) < 2:
        groups, core = keywords_from_text(text, limit=5), None
    search = str(data.get("search", "")).strip() or " ".join(g[0] for g in groups)
    problem = groups[core][0] if core is not None else " ".join(g[0] for g in groups[:2])
    return {"key": "o-" + normalize(text).strip()[:120], "idea": text,
            "groups": groups, "core": core, "short_query": search,
            "app_query": search + " app", "core_query": problem, "by": "ollama"}


class LowQuality(Exception):
    pass


def free_text_idea(text):
    groups = keywords_from_text(text)
    return {"key": "u-" + normalize(text).strip()[:120], "idea": text,
            "groups": groups, "core": None,
            "short_query": " ".join(g[0] for g in groups[:6]),
            "app_query": " ".join(g[0] for g in groups[:5]) + " app",
            "core_query": " ".join(g[0] for g in groups[:3]), "by": "you"}

# ---------------------------------------------------------------------------
# Search sources. Each returns a list of {source, title, text, url}
# ---------------------------------------------------------------------------

def _bing_url(href):
    """Bing sometimes wraps links as bing.com/ck/a?...&u=a1<base64>; unwrap them."""
    href = html.unescape(href)
    if "bing.com/ck/a" in href:
        u = urllib.parse.parse_qs(urllib.parse.urlparse(href).query).get("u", [""])[0]
        if u.startswith("a1"):
            b = u[2:]
            try:
                return base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)).decode("utf-8", "replace")
            except Exception:
                pass
    return href


def search_bing(query):
    page = fetch("https://www.bing.com/search?" +
                 urllib.parse.urlencode({"q": query, "setlang": "en", "cc": "US", "count": 20}))
    if "captcha" in page.lower()[:5000] and "b_algo" not in page:
        raise RuntimeError("Bing asked for a captcha")
    results = []
    for block in page.split('<li class="b_algo"')[1:16]:
        m = re.search(r'<h2[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not m:
            continue
        s = re.search(r'<p[^>]*>(.*?)</p>', block, re.S)
        results.append({"source": "Web", "title": clean(m.group(2)),
                        "text": clean(s.group(1)) if s else "", "url": _bing_url(m.group(1))})
    return results


def search_ddg_lite(query):
    page = fetch("https://lite.duckduckgo.com/lite/", data={"q": query})
    if "anomaly" in page.lower() or "captcha" in page.lower():
        raise RuntimeError("DuckDuckGo asked for a captcha")
    links = re.findall(r"<a[^>]*class=['\"]result-link['\"][^>]*>.*?</a>", page, re.S)
    snippets = re.findall(r"<td[^>]*class=['\"]result-snippet['\"][^>]*>(.*?)</td>", page, re.S)
    results = []
    for i, a in enumerate(links[:20]):
        href = re.search(r"href=['\"]([^'\"]+)['\"]", a)
        url = html.unescape(href.group(1)) if href else ""
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        if "uddg" in q:
            url = q["uddg"][0]
        if "duckduckgo.com" in url or not url:   # ads and help links
            continue
        results.append({"source": "Web", "title": clean(a),
                        "text": clean(snippets[i]) if i < len(snippets) else "", "url": url})
    return results[:12]


def search_mojeek(query):
    page = fetch("https://www.mojeek.com/search?" + urllib.parse.urlencode({"q": query}))
    results = []
    for block in re.split(r"<li[^>]*>", page):
        t = re.search(r'<a[^>]*class="title"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S) or \
            re.search(r'<h2>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not t or "mojeek.com" in t.group(1):
            continue
        sn = re.search(r'<p class="s">(.*?)</p>', block, re.S)
        results.append({"source": "Web", "title": clean(t.group(2)),
                        "text": clean(sn.group(1)) if sn else "", "url": html.unescape(t.group(1))})
        if len(results) >= 12:
            break
    return results


def search_web(query):
    """Web search through DuckDuckGo Lite. (Bing and others serve junk results to
    scripts, which made fake "possibly new" verdicts, so they are not used.)
    If DuckDuckGo is busy, wait 20 seconds and try once more."""
    last_err = None
    for attempt in range(2):
        try:
            res = search_ddg_lite(query)
            if res:
                last_web_engine[0] = "DuckDuckGo"
                return res
            last_err = "no results (DuckDuckGo may be throttling)"
        except Exception as e:
            last_err = str(e)[:80]
        if attempt == 0:
            time.sleep(20)
    raise RuntimeError(last_err)


web_engine_rest = {}
last_web_engine = [""]


def search_appstore(query):
    url = ("https://itunes.apple.com/search?" +
           urllib.parse.urlencode({"term": query, "entity": "software", "limit": 25}))
    data = json.loads(fetch(url))
    return [{"source": "App Store", "title": r.get("trackName", ""),
             "text": (r.get("description") or ""),
             "url": r.get("trackViewUrl", "")} for r in data.get("results", [])]


def search_github(query):
    url = ("https://api.github.com/search/repositories?" +
           urllib.parse.urlencode({"q": query, "per_page": 20}))
    headers = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    data = json.loads(fetch(url, headers=headers))
    return [{"source": "GitHub", "title": r.get("full_name", "").replace("/", " / ").replace("-", " "),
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


# name -> (function, which queries to run)
SOURCES = {
    "Web":         (search_web,        ["app_query"]),
    "App Store":   (search_appstore,   ["core_query"]),
    "GitHub":      (search_github,     ["core_query"]),
    "Hacker News": (search_hackernews, ["short_query"]),
}

# If a source keeps failing (rate limit), rest it for a while.
cooldown_until = {name: 0.0 for name in SOURCES}

# ---------------------------------------------------------------------------
# Checking one idea
# ---------------------------------------------------------------------------

def matched_word(group, text_norm):
    for w in group:
        wn = normalize(w).strip()
        if wn and (" " + wn) in text_norm:
            return w
    return None


def score_result(idea, r):
    """Which parts of the idea does this result mention?
    Users/method: title + start of text. The main problem must be in the title
    or the first sentence, because that's where a product says what it does."""
    text = normalize(r["title"] + " " + r["text"][:MATCH_TEXT_CHARS])
    head = normalize(r["title"] + " " + r["text"][:HEAD_CHARS])
    core = idea.get("core")
    words = [matched_word(g, head if i == core else text) for i, g in enumerate(idea["groups"])]
    r["matched"] = [w for w in words if w]
    return [w is not None for w in words]


def keyword_verdict(idea, hits):
    n = len(hits) or 1
    k = sum(hits)
    core = idea.get("core")
    if core is not None:
        if k == n:
            return "EXISTS"
        if hits[core] and hits[0]:      # same problem AND same kind of users
            return "SIMILAR EXISTS"
        return "POSSIBLY NEW"
    if k == n:
        return "EXISTS"
    if k / n >= 0.6:
        return "SIMILAR EXISTS"
    return "POSSIBLY NEW"


VERDICT_RANK = {"EXISTS": 2, "SIMILAR EXISTS": 1, "POSSIBLY NEW": 0}


NOT_PRODUCT_SITES = ("wikipedia.org", "merriam-webster.com", "dictionary.com", "cambridge.org",
                     "britannica.com", "thesaurus.com", "collinsdictionary.com", "vocabulary.com",
                     "youtube.com", "reddit.com", "quora.com", "amazon.", "ebay.", "walmart.com",
                     "homedepot.com", "target.com", "imdb.com", "pinterest.", "facebook.com",
                     "instagram.com", "tiktok.com", "x.com", "twitter.com", "linkedin.com")
NOT_PRODUCT_WORDS = ("definition", "dictionary", "encyclopedia", "synonym", "article", "news",
                     "store selling", "shop selling", "sells ", "selling ", "retailer", "video",
                     "forum", "discussion", "blog post", "guide to", "tips", "information about",
                     "wiki", "job board", "job listings", "lesson plans", "nothing", "unrelated")


LISTICLE = re.compile(r"^(the )?(\d+ )?(best|top)\b|\bbest .* (apps|tools|software)\b|compared|alternatives|\bvs\.? ", re.I)


def is_product_site(r):
    url = (r.get("url") or "").lower()
    return not any(d in url for d in NOT_PRODUCT_SITES)


def ollama_judge_one(model, idea, r):
    """Ask the local AI about ONE search result. It first says what the result
    actually is (this stops small models from saying "yes" to everything),
    then whether it does the idea's job. Returns (answer, short reason)."""
    if not is_product_site(r):
        return "no", "not a product page (dictionary, encyclopedia, shop, video or forum)"
    prompt = f"""You compare a software IDEA with ONE search result.

IDEA: {idea['idea']}

SEARCH RESULT: {r['title']} — {r['text'][:300]}

Step 1: In under 10 words, what does the search result actually offer?
  Examples: "a dictionary definition", "a store selling closets", "a news article",
  "an app that splits bills between friends", "a list of internships".
Step 2: Is the search result itself a software product (app, website tool, extension, bot)
  that does the SAME MAIN JOB as the idea?
  "yes" = clearly the same job. "partly" = same core job but clearly different users or method.
  "no" = anything else. Most search results are "no".

Reply with JSON only: {{"result_offers": "...", "same_job": "yes" or "partly" or "no"}}"""
    data = ask_ollama_json(model, prompt, temperature=0)
    ans = str(data.get("same_job", "")).lower().strip()
    offers = str(data.get("result_offers", "")).strip()[:150]
    if ans not in ("yes", "partly", "no"):
        raise ValueError("judge gave no clear answer")
    low = " " + offers.lower() + " "
    if ans != "no" and any(w in low for w in NOT_PRODUCT_WORDS):
        ans = "no"          # the judge's own description says it isn't a matching product
    return ans, offers


def loose_match(group, r):
    """True if, for some phrase in the group, every important word of it appears
    somewhere in the result (any order). 'shared shopping list' matches
    'shared fridge QR shopping list'."""
    text = normalize(r["title"] + " " + r["text"][:MATCH_TEXT_CHARS])
    for phrase in group:
        words = [w for w in normalize(phrase).split() if w not in STOPWORDS and len(w) > 2]
        if words and all((" " + (w[:-1] if w.endswith("s") and len(w) > 4 else w)) in text for w in words):
            return True
    return False


def pick_candidates(idea, results, n=8):
    """Results worth showing the judge: the search engines' own top picks
    plus the results that mention the idea's main problem."""
    picks = []
    for src in ("Web", "App Store", "GitHub", "Hacker News"):
        picks += [r for r in results if r["source"] == src][:2]
    ranked = sorted(results, key=lambda r: (r["hits"][idea["core"]] if idea.get("core") is not None
                                            else False, sum(r["hits"])), reverse=True)
    for r in ranked:
        if len(picks) >= n:
            break
        if r not in picks and sum(r["hits"]) > 0:
            picks.append(r)
    return picks[:n]


def check_idea(idea, model=None):
    all_results, ok_sources, failed = [], [], []
    for name, (func, query_keys) in SOURCES.items():
        if time.time() < cooldown_until[name]:
            failed.append(f"{name} (resting)")
            continue
        got_any = False
        for qk in dict.fromkeys(query_keys):
            try:
                all_results.extend(func(idea[qk]))
                got_any = True
            except Exception as e:  # network error, rate limit, site change...
                log(f"   ! {name} failed: {str(e)[:100]}")
                cooldown_until[name] = time.time() + 10 * 60  # rest 10 minutes
                break
            time.sleep(2)  # be polite between requests
        if got_any and name == "Web":
            name = f"Web ({last_web_engine[0]})"
        (ok_sources if got_any else failed).append(name)

    # remove duplicate links, score keywords
    seen, results = set(), []
    for r in all_results:
        if r["url"] and r["url"] not in seen:
            seen.add(r["url"])
            r["hits"] = score_result(idea, r)
            r["kw"] = keyword_verdict(idea, r["hits"])
            results.append(r)

    judged_by, reason = "keywords", ""
    web_ok = any(s.startswith("Web") for s in ok_sources)
    if len(ok_sources) < 2 or not web_ok:
        verdict = "NOT CHECKED"   # web search (the most important source) failed; retry later
        ordered = results
    elif model and results:
        judged_by = "ollama"
        for r in pick_candidates(idea, results):
            try:
                r["judge"], r["why"] = ollama_judge_one(model, idea, r)
            except Exception as e:
                log(f"   ! Ollama judge failed ({str(e)[:60]})")
                continue
            # Proof check: a "yes" must actually mention the idea's main job.
            core = idea.get("core")
            has_proof = (loose_match(idea["groups"][core], r) if core is not None
                         else sum(r["hits"]) >= 2)
            if r["judge"] == "yes" and not has_proof:
                r["judge"] = "partly"
                r["why"] += " (but doesn't mention the idea's main job)"
            # "Best X apps" / "Top 10 ..." lists show similar tools exist, but aren't the product.
            if r["judge"] == "yes" and LISTICLE.search(r["title"]):
                r["judge"] = "partly"
                r["why"] = "a list of similar tools: " + r["why"]
            if r["judge"] == "yes":
                break               # found a clear match; no need to check more
        rank = {"yes": 0, "partly": 1, "no": 2}
        ordered = sorted(results, key=lambda r: rank.get(r.get("judge"), 3))
        top = ordered[0].get("judge") if ordered else None
        verdict = {"yes": "EXISTS", "partly": "SIMILAR EXISTS"}.get(top, "POSSIBLY NEW")
        if top in ("yes", "partly"):
            reason = f'{ordered[0]["title"][:60]}: {ordered[0].get("why", "")}'
        if not any("judge" in r for r in results):
            judged_by, model = "keywords", None   # every judge call failed
    if judged_by == "keywords" and len(ok_sources) >= 2 and web_ok:
        order = {"EXISTS": 0, "SIMILAR EXISTS": 1, "POSSIBLY NEW": 2}
        ordered = sorted(results, key=lambda r: (order[r["kw"]], -sum(r["hits"])))
        verdict = ordered[0]["kw"] if ordered else "POSSIBLY NEW"

    best = (sum(ordered[0]["hits"]) / (len(ordered[0]["hits"]) or 1)) if ordered else 0.0
    return {
        "time": datetime.now().isoformat(timespec="seconds"),
        "key": idea["key"],
        "idea": idea["idea"],
        "made_by": idea.get("by", ""),
        "queries": {k: idea[k] for k in ("short_query", "app_query", "core_query") if k in idea},
        "verdict": verdict,
        "judged_by": judged_by,
        "reason": reason,
        "best_score": round(best, 2),
        "sources_ok": ok_sources,
        "sources_failed": failed,
        "top_matches": [{"score": round(sum(r["hits"]) / (len(r["hits"]) or 1), 2),
                         "matched": r.get("matched", []), "judge": r.get("judge", ""),
                         "why": r.get("why", ""),
                         **{k: r[k] for k in ("source", "title", "url")}}
                        for r in ordered[:5]],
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
                w.writerow(["time", "idea", "judged_by", "sources_checked"])
            w.writerow([rec["time"], rec["idea"], rec.get("judged_by", ""),
                        ", ".join(rec["sources_ok"])])


VERDICT_ORDER = {"POSSIBLY NEW": 0, "SIMILAR EXISTS": 1, "EXISTS": 2, "NOT CHECKED": 3}
VERDICT_COLOR = {"POSSIBLY NEW": "#1a7f37", "SIMILAR EXISTS": "#b35900",
                 "EXISTS": "#8a8a8a", "NOT CHECKED": "#6b6bd6"}


def write_report(records):
    latest = {}
    for r in records:            # keep the newest result per idea
        latest[r["key"]] = r
    rows = sorted(latest.values(),
                  key=lambda r: (VERDICT_ORDER.get(r["verdict"], 9), r.get("best_score", 0)))
    counts = {v: sum(1 for r in rows if r["verdict"] == v) for v in VERDICT_ORDER}

    out = []
    for r in rows:
        matches = "".join(
            f'<li><span class="src">{html.escape(m["source"])}</span> '
            f'<a href="{html.escape(m["url"])}" target="_blank">{html.escape(m["title"][:90]) or "(link)"}</a>'
            + (f' <span class="mw">matched: {html.escape(", ".join(m["matched"]))}</span>' if m.get("matched") else "")
            + '</li>'
            for m in r["top_matches"][:3])
        why = (f'<div class="why">AI judge: {html.escape(r["reason"])}</div>'
               if r.get("reason") else "")
        out.append(
            f'<tr data-v="{r["verdict"]}"><td><span class="badge" style="background:{VERDICT_COLOR.get(r["verdict"], "#999")}">'
            f'{r["verdict"]}</span></td><td class="idea">{html.escape(r["idea"])}{why}</td>'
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
.idea{{font-weight:600;max-width:440px}} .why{{font-weight:400;color:#666;font-size:12px;margin-top:4px}}
ul{{margin:0;padding-left:16px;font-size:13px}}
.src{{color:#555;font-size:11px;text-transform:uppercase}} .mw{{color:#999;font-size:11px}}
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
    how = "AI judge" if rec.get("judged_by") == "ollama" else "keywords"
    log(f"   => {rec['verdict']}  (decided by {how}; sources: {', '.join(rec['sources_ok']) or 'none'})")
    if rec.get("reason"):
        log(f"      why: {rec['reason']}")
    for m in rec["top_matches"][:2]:
        tag = (f"   [AI: {m['judge']}]" if m.get("judge") else
               f"   [matched: {', '.join(m.get('matched', []))}]" if m.get("matched") else "")
        log(f"      {m['source']}: {m['title'][:65]}{tag}")


def main():
    ap = argparse.ArgumentParser(description="Invent ideas and check if they already exist.")
    ap.add_argument("--max", type=int, default=0, help="stop after N ideas (0 = run forever)")
    ap.add_argument("--delay", type=float, default=30, help="seconds to wait between ideas (default 30)")
    ap.add_argument("--check", type=str, help="check one idea you type, then stop")
    ap.add_argument("--ollama", type=str, default="auto",
                    help="Ollama model to use (default: auto-detect; e.g. llama3.2)")
    ap.add_argument("--no-ollama", action="store_true",
                    help="don't use Ollama; only the built-in idea mixer and keyword check")
    ap.add_argument("--mix", type=float, default=1.0,
                    help="share of ideas invented by Ollama when it's available (0 to 1, default 1)")
    ap.add_argument("--seed", type=int, default=None, help="random seed (optional)")
    ap.add_argument("--data", type=str, default=None, help="folder for results (default idea_miner_data)")
    args = ap.parse_args()

    if args.data:
        global DATA_DIR, CHECKED_FILE, PROMISING_FILE, REPORT_FILE
        DATA_DIR = Path(args.data)
        CHECKED_FILE = DATA_DIR / "checked.jsonl"
        PROMISING_FILE = DATA_DIR / "promising.csv"
        REPORT_FILE = DATA_DIR / "report.html"

    DATA_DIR.mkdir(exist_ok=True)
    records = load_checked()
    done_keys = {r["key"] for r in records if r["verdict"] != "NOT CHECKED"}
    rng = random.Random(args.seed)

    model = None if args.no_ollama else find_ollama_model(args.ollama)
    if model:
        log(f"Using Ollama model '{model}' to invent ideas and judge results (free, on your computer).")
    elif not args.no_ollama:
        log("Ollama not found: using the built-in idea mixer and keyword checks. "
            "For much better ideas and judging, install Ollama (https://ollama.com) "
            "and run: ollama pull llama3.2")

    if args.check:
        idea = free_text_idea(args.check)
        log(f"Checking: {idea['idea']}")
        rec = check_idea(idea, model)
        print_result(rec)
        save_record(rec)
        records.append(rec)
        write_report(records)
        log(f"Report: {REPORT_FILE.resolve()}")
        return

    log(f"Idea Miner started. {len(done_keys)} ideas already checked.")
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
                except LowQuality as e:
                    log(f"   (skipped a weak idea: {e})")
                    continue
                except Exception as e:
                    ollama_fails += 1
                    if ollama_fails >= 5:
                        log("Ollama keeps failing, so switching to built-in ideas only. "
                            "Restart the miner once Ollama works again.")
                        model = None
                    else:
                        log(f"Ollama had a problem ({str(e)[:60]}); trying again in 15 seconds.")
                        time.sleep(15)
                    continue
                if cand["key"] not in done_keys:
                    idea = cand
                    break
            if idea is None:
                log("Couldn't come up with a new idea. Add more building blocks at the top of the file.")
                break

            # 2. search for it
            count += 1
            log(f"#{count}  {idea['idea']}")
            rec = check_idea(idea, model)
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
