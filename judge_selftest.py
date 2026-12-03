"""Scores the Ollama judge on cases with known answers. Run: python judge_selftest.py"""
import importlib.util, sys, time
spec = importlib.util.spec_from_file_location("m", "idea_miner.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

CASES = [  # (idea, result title, result text, url, acceptable answers)
 ("An app that splits shared bills between roommates.", "Splitwise", "Split bills and shared expenses with roommates and friends. Track balances and settle up.", "https://www.splitwise.com/", {"yes"}),
 ("Fixing torn pages in a hiking map app.", "FIXING Definition & Meaning", "The meaning of FIXING is the act of one that fixes.", "https://www.merriam-webster.com/dictionary/fixing", {"no"}),
 ("A dog feeding reminder app for families.", "Pet - Wikipedia", "A pet is an animal kept primarily for a person's company.", "https://en.wikipedia.org/wiki/Pet", {"no"}),
 ("An app that helps you organize your closet by photographing clothes.", "Closet Organizers & Storage Systems", "Shop closet organizers, shelving and hanging rods. Free shipping on orders over $45.", "https://www.closetstore.com/", {"no"}),
 ("A shared grocery list for roommates, updated by scanning a QR sticker on the fridge.", "OurGroceries - Shared Grocery List", "Shared grocery list app that syncs instantly between family members' phones.", "https://www.ourgroceries.com/", {"partly", "yes"}),
 ("Real-time trail closure alerts for hikers.", "AllTrails: Trail Guides & Maps", "Find trails, read reviews, and get alerts about trail conditions and closures.", "https://www.alltrails.com/", {"yes", "partly"}),
 ("An app for students to track homework deadlines.", "Egenda - Homework Manager", "Keep track of your homework, tests and projects. Get reminders before deadlines.", "https://apps.apple.com/app/egenda", {"yes"}),
 ("A tool that fills internship applications for students automatically.", "Find Paid Internships | Handshake", "Handshake is the #1 way college students find internships and jobs.", "https://joinhandshake.com/", {"no"}),
 ("A teacher's app that tidies grading papers with digital tabs.", "Teaching Resources & Lesson Plans | TPT", "Find lesson plans and teaching resources made by teachers.", "https://www.teacherspayteachers.com/", {"no"}),
 ("A practice tool that injects a bug into your old LeetCode solution for you to find.", "LeetCode - The World's Leading Online Programming Learning Platform", "Level up your coding skills and quickly land a job.", "https://leetcode.com/", {"no"}),
 ("Discord bot that reminds a study group when someone hasn't checked in.", "StudyBot - Discord accountability bot", "A Discord bot for study servers: daily check-ins, streaks and reminders for members who miss a check-in.", "https://top.gg/bot/studybot", {"yes", "partly"}),
 ("A browser extension that hides LeetCode difficulty until you attempt the problem.", "How to get better at LeetCode - tips", "In this blog post I share tips on improving at LeetCode problems.", "https://medium.com/@someone/leetcode-tips", {"no"}),
]

model = m.find_ollama_model("auto")
if not model:
    print("Ollama not found."); sys.exit(1)
print("Model:", model)
right = 0
t0 = time.time()
for idea_text, title, text, url, ok in CASES:
    idea = {"idea": idea_text}
    r = {"title": title, "text": text, "url": url}
    try:
        ans, why = m.ollama_judge_one(model, idea, r)
    except Exception as e:
        ans, why = "ERROR", str(e)
    good = ans in ok
    right += good
    print(f"{'OK  ' if good else 'BAD '} answer={ans:7} expected={'/'.join(sorted(ok)):10} | {title[:40]:40} | {why}")
print(f"\nScore: {right}/{len(CASES)}  ({time.time()-t0:.0f}s)")
