"""Generates data/questions.json (500+ questions, each with its correct answer)."""
import json, random
random.seed(60)
Q = []

def add(subject, category, text, answer, distractors):
    opts = list(dict.fromkeys([str(answer)] + [str(d) for d in distractors if str(d) != str(answer)]))[:4]
    Q.append({"subject": subject, "category": category, "text": text, "answer": str(answer), "options": opts})

# ---------------- MATH (320) ----------------
def nums(ans, spread=10):
    s = set()
    while len(s) < 3:
        d = random.choice([-1, 1]) * random.randint(1, spread)
        if ans + d != ans and ans + d >= 0: s.add(ans + d)
    return list(s)

seen = set()
def math(cat, text, ans, spread=10):
    if text in seen: return
    seen.add(text); add("math", cat, text, ans, nums(ans, spread))

while len(seen) < 60:
    a, b = random.randint(11, 99), random.randint(11, 99); math("addition", f"{a} + {b} = ?", a + b)
while len(seen) < 120:
    a, b = random.randint(30, 150), random.randint(5, 29); math("subtraction", f"{a} - {b} = ?", a - b)
while len(seen) < 190:
    a, b = random.randint(3, 15), random.randint(3, 15); math("multiplication", f"{a} × {b} = ?", a * b)
while len(seen) < 240:
    b, c = random.randint(2, 12), random.randint(2, 15); math("division", f"{b*c} ÷ {b} = ?", c, 5)
while len(seen) < 275:
    p, n = random.choice([10, 20, 25, 50, 5]), random.choice([40, 60, 80, 100, 120, 160, 200, 240, 300, 400]); math("percent", f"What is {p}% of {n}?", p * n // 100, 8)
while len(seen) < 300:
    a = random.randint(2, 40); math("squares", f"{a}² = ?", a * a, 12)
while len(seen) < 320:
    a, x = random.randint(2, 30), random.randint(2, 30); math("algebra", f"x + {a} = {x + a}. What is x?", x, 6)

# ---------------- ENGLISH ----------------
syn = dict(x.split("-") for x in """happy-joyful big-large small-tiny fast-quick smart-intelligent begin-start end-finish angry-furious sad-unhappy brave-courageous tired-exhausted beautiful-pretty difficult-hard easy-simple rich-wealthy strange-odd quiet-silent loud-noisy clean-spotless cold-chilly old-ancient funny-amusing scared-frightened calm-peaceful kind-generous lazy-idle honest-truthful rude-impolite strong-powerful weak-feeble shout-yell walk-stroll look-gaze talk-converse help-assist buy-purchase choose-select show-display hide-conceal fix-repair stop-halt jump-leap throw-toss wet-damp huge-enormous tidy-neat brief-short enough-sufficient error-mistake danger-peril journey-trip gift-present ask-inquire answer-reply delay-postpone famous-renowned hungry-starving important-vital enemy-foe friend-companion glad-pleased correct-accurate""".split())
sv = list(syn.values())
for w, s in syn.items():
    add("english", "synonym", f"Choose the word closest in meaning to “{w}”.", s, random.sample([x for x in sv if x != s], 3))

ant = dict(x.split("-") for x in """hot-cold up-down early-late light-dark full-empty open-closed win-lose love-hate accept-reject increase-decrease ancient-modern expand-contract victory-defeat generous-selfish brave-cowardly arrive-depart always-never success-failure strong-weak thick-thin rough-smooth wide-narrow shallow-deep buy-sell remember-forget push-pull borrow-lend public-private safe-dangerous innocent-guilty give-take young-old fast-slow wet-dry rich-poor happy-sad begin-end near-far heavy-light inside-outside above-below noisy-quiet clean-dirty sharp-blunt build-destroy question-answer polite-rude""".split())
av = list(ant.values())
for w, a in ant.items():
    add("english", "antonym", f"Choose the word opposite in meaning to “{w}”.", a, random.sample([x for x in av if x != a], 3))

def misspell(w):
    out = set()
    while len(out) < 2:
        i, t = random.randint(1, len(w) - 2), random.choice("dup swap drop".split())
        if t == "dup": m = w[:i] + w[i] + w[i:]
        elif t == "swap": m = w[:i] + w[i + 1] + w[i] + w[i + 2:] if i + 2 <= len(w) else w
        else: m = w[:i] + w[i + 1:]
        if m != w: out.add(m)
    return list(out)
for w in """necessary receive separate definitely occasion embarrass accommodate calendar conscience environment government immediately knowledge library millennium noticeable parallel privilege pronunciation recommend rhythm schedule tomorrow vacuum weird achieve believe beginning business committee comfortable congratulate curiosity desperate disappear exaggerate February fascinate foreign guarantee harass humorous independent intelligence jewelry license maintenance neighbor official particular possession probably restaurant sacrifice successful surprise temperature unnecessary Wednesday""".split():
    add("english", "spelling", "Which word is spelled correctly?", w, misspell(w))

grammar = """She ___ to school every day.|goes|go|going
They ___ playing football now.|are|is|am
I have ___ apple in my bag.|an|a|the
He ___ his homework yesterday.|did|do|does
We ___ to the park last Sunday.|went|go|goes
___ going to the market. (they are)|They're|Their|There
The dog wagged ___ tail.|its|it's|its'
Is this ___ book? (belonging to you)|your|you're|yours'
I want to go ___. (also)|too|to|two
Put the books over ___.|there|their|they're
She is taller ___ her sister.|than|then|that
Neither of the boys ___ here.|is|are|were
Each student ___ a pen.|has|have|having
The children ___ in the garden.|are playing|is playing|plays
He runs ___ than me.|faster|more fast|fastest
She is the ___ girl in class.|smartest|smarter|most smart
I ___ my keys. I can't find them.|have lost|lose|losing
If it rains, we ___ at home.|will stay|stayed|staying
He asked me ___ I was going.|where|were|wear
She sings very ___.|well|good|goodly
There ___ many people at the party.|were|was|is
Please sit ___ me.|beside|besides|beside of
I haven't ___ him today.|seen|saw|see
The book is ___ the table.|on|in|at
We arrived ___ the airport early.|at|in|to
He is afraid ___ spiders.|of|from|with
She has lived here ___ 2015.|since|for|from
I have lived here ___ ten years.|for|since|during
A group of lions is called a ___.|pride|flock|herd
Choose the correct plural of “child”.|children|childs|childrens
Choose the correct plural of “mouse”.|mice|mouses|mices
Choose the past tense of “swim”.|swam|swimmed|swum
Choose the past tense of “buy”.|bought|buyed|boughten
Choose the past participle of “write”.|written|wrote|writed
Which sentence is correct?|I don't have any money.|I don't have no money.|I doesn't have any money.
Which is a complete sentence?|The cat sat on the mat.|Sat on the mat.|On the mat the.
Which word is a noun?|happiness|quickly|beautiful
Which word is a verb?|dance|table|green
Which word is an adjective?|colorful|slowly|run
Which word is an adverb?|carefully|careful|care
Which punctuation ends a question?|?|.|,
You should ___ more water.|drink|drank|drinks
She didn't ___ the answer.|know|knew|known
He is ___ honest man.|an|a|the
I ___ breakfast at 7 every day.|eat|eats|eating
My brother and I ___ twins.|are|is|am
The sun ___ in the east.|rises|rise|rising
The teacher gave ___ a gift. (me)|me|I|my
___ is your name?|What|Whose|Which
Please ___ the door quietly.|close|closing|closes""".split("\n")
for g in grammar:
    t, c, *w = g.split("|"); add("english", "grammar", t, c, w)

for q in Q: pass
json.dump(Q, open("data/questions.json", "w"), ensure_ascii=False, indent=1)
print(len(Q), "questions;", sum(q["subject"] == "math" for q in Q), "math,", sum(q["subject"] == "english" for q in Q), "english")
