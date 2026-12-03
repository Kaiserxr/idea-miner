# Idea Miner — how to run it

## 1. Install Python (once)
- Windows: get Python 3 from https://www.python.org/downloads/ and tick **"Add Python to PATH"** during install.
- Mac: Python 3 is usually there already. Check by typing `python3 --version` in Terminal.

No other installs are needed.

## 2. Start mining
**Easiest:** double-click `start_miner.bat` in the folder. A window opens and shows each idea as it's checked.

Or from a terminal:
Put `idea_miner.py` in a folder, open a terminal in that folder, and run:

- Windows: `python idea_miner.py`
- Mac/Linux: `python3 idea_miner.py`

Leave the window open (you can minimize it) and keep using your computer as usual.
It checks one idea about every 30 seconds and mostly just waits, so it barely uses any CPU.

## 3. See the results
(If you ran an older version, delete the `idea_miner_data` folder first so old results don't mix in.)

Open `idea_miner_data/report.html` in your browser. Refresh it whenever you like.
- **POSSIBLY NEW** (green): no close match found. These are the interesting ones.
- **SIMILAR EXISTS** (orange): something covers most of the idea.
- **EXISTS** (grey): something already does all of it.

`promising.csv` lists only the green ideas and opens in Excel or Google Sheets.

## 4. Stop and continue
Press **Ctrl+C** to stop. Run it again later and it continues, skipping ideas it already checked.

## Useful options
| Command | What it does |
|---|---|
| `python idea_miner.py --check "your idea here"` | Check one idea of your own |
| `python idea_miner.py --max 50` | Stop after 50 ideas |
| `python idea_miner.py --delay 60` | Wait longer between ideas (fewer blocks from search sites) |
| `python idea_miner.py --no-ollama` | Don't use Ollama, only the building-block ideas (see below) |

## Smarter ideas with Ollama (free AI that runs on your computer)
Without Ollama, ideas come from mixing building blocks (who it's for + problem + method), about 12,600 combinations.
With Ollama, a free AI on your own computer does two jobs:
- **Inventor:** makes sensible ideas, rates them, and throws away weak ones.
- **Judge:** reads the actual search results and decides whether any of them really does the same thing.
  This is much more accurate than keyword matching, and the report shows the judge's reason.
Nothing is sent to Claude or any paid service.

**Setup (once):**
1. Download and install Ollama from https://ollama.com (Windows, Mac, or Linux).
2. Open a terminal and run: `ollama pull llama3.2`
   This downloads the model (about 2 GB). Wait until it finishes.
3. Start the miner as usual: `python idea_miner.py`

The miner finds Ollama automatically. You'll see a line like
`Using Ollama model 'llama3.2:latest' to invent ideas and judge results`.

**Options:**
- `--mix 0.5` lets Ollama invent half the ideas and the building blocks the other half.
- `--ollama qwen2.5` uses a different model you've pulled.
- `--no-ollama` turns it off.

**If your computer is slow or has little memory (under 8 GB RAM):** try the smaller model
`ollama pull llama3.2:1b`, then run `python idea_miner.py --ollama llama3.2:1b`.

If Ollama stops working while mining, the miner just switches back to building-block ideas and keeps going.

## How it decides
1. **Invent:** Ollama gets a random user group and a real-life situation, brainstorms 3 fixes, and keeps the most unusual one. Ideas with buzzwords ("AI-powered", "platform", "automated") or vague wording are thrown away.
2. **Search:** the idea is searched on DuckDuckGo, the App Store, GitHub and Hacker News.
3. **Judge:** Ollama looks at the best results one by one: "Does this product do the same main job?"
   Dictionary, encyclopedia, shop, video and forum pages never count. A "yes" also needs proof:
   the result has to mention the idea's main job. "Best 10 apps for X" list articles count as "similar".
4. If web search fails, the idea is marked NOT CHECKED and tried again later, so you never get a fake "possibly new".

**Check the judge yourself:** double-click `run_judge_test.bat`, then open `judge_log.txt`.
It runs 12 cases with known answers (last score: 11/12).

## Tips
- Add your own building blocks: edit the `AUDIENCES`, `PROBLEMS`, and `METHODS` lists near the top of `idea_miner.py`.
- If you have a GitHub account, a free token makes GitHub searches more reliable:
  Windows `set GITHUB_TOKEN=your_token`, Mac `export GITHUB_TOKEN=your_token`, then start the miner in that same window.
- If a search site starts blocking requests, the miner rests that source for 10 minutes and keeps going with the others.
- "Possibly new" means these searches found nothing close. It's a strong hint, not proof, so double-check your favourites by hand.
