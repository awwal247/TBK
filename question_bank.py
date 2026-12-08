"""Grade-based question bank for 60 Seconds of Fame (Grades 1-5).

One function per grade and subject:

    get_grade1_math() ... get_grade5_math()
    get_grade1_english() ... get_grade5_english()

`get_questions(grade, subject)` calls the right one with f"get_grade{grade}_{subject}".

Each function is seeded, so it returns the same list every time, never repeats a question,
and gives dicts shaped {"subject", "grade", "category", "text", "answer", "options"}.
The answer is always one of the options. Spelling is British, as used in Nigerian schools.

The levels follow the Nigerian primary curriculum (NERDC / Basic 1-5) and the usual
elementary ladder: Grade 1 counts and adds within 20, Grade 5 handles decimals, fractions,
percentages and tenses. The multiplication tables in Math match GRADE_TABLES in app.py.

To change a grade, edit its function (or the data tables above it) and re-seed that grade.
"""
import math
import random
from fractions import Fraction

GRADES = (1, 2, 3, 4, 5)
SUBJECTS = ("english", "math", "science")

# Same tables the Multiplication test uses for each grade (app.py GRADE_TABLES, without the x1 table).
TABLES = {1: [], 2: [2, 3, 4, 5, 10, 11], 3: [2, 3, 4, 5, 6, 10, 11],
          4: [2, 3, 4, 5, 6, 7, 10, 11, 12], 5: list(range(2, 13))}

NAMES = ["Ade", "Amina", "Chidi", "Bola", "Emeka", "Fatima", "Tunde", "Ngozi", "Musa", "Zainab", "Kemi", "Ibrahim", "Sade", "Uche"]
THINGS = ["mangoes", "oranges", "pencils", "books", "balls", "sweets", "bananas", "stickers", "marbles", "biscuits"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


# ---------------------------------------------------------------- helpers
class _Bank:
    """Collects questions for one grade and subject."""

    def __init__(self, grade, subject):
        self.grade, self.subject = grade, subject
        self.rnd = random.Random(f"{subject}-{grade}")   # string seeds are stable between runs
        self.items, self.seen = [], set()

    def add(self, category, text, answer, wrong, unique=True):
        """Add one question: the answer plus up to 3 wrong options. `unique` = no other question with the same text."""
        answer = str(answer)
        wrong = [w for w in dict.fromkeys(str(w) for w in wrong) if w != answer][:3]
        key = text if unique else (text, answer)
        if key in self.seen or len(wrong) < 2:
            return False
        self.seen.add(key)
        self.items.append({"subject": self.subject, "grade": self.grade, "category": category,
                           "text": text, "answer": answer, "options": [answer] + wrong})
        return True

    def num(self, category, text, answer, **kw):
        return self.add(category, text, answer, _near(self.rnd, answer, **kw))

    def dec(self, category, text, scaled, dp, **kw):
        """Decimal answer: `scaled` is the integer answer x 10**dp."""
        wrong = _near(self.rnd, scaled, **kw)
        fmt = lambda v: f"{v / 10 ** dp:.{dp}f}"
        return self.add(category, text, fmt(scaled), [fmt(w) for w in wrong])

    def fill(self, n, make):
        """Call make() until it has added n questions (it returns True when it added one)."""
        got = tries = 0
        while got < n and tries < n * 40:
            tries += 1
            got += bool(make())

    def rows(self, category, block, unique=True):
        """Rows of 'question|answer|wrong|wrong|wrong'."""
        for row in block.strip().split("\n"):
            text, answer, *wrong = [x.strip() for x in row.split("|")]
            self.add(category, text, answer, wrong, unique)

    def done(self):
        self.rnd.shuffle(self.items)
        return self.items


def _near(rnd, ans, spans=(1, 2, 3, 10), lo=0, hi=None, extra=()):
    """Wrong numbers that look believable. `extra` are likely slips (tried first)."""
    ok = lambda v: v != ans and v >= lo and (hi is None or v <= hi)
    first = [v for v in dict.fromkeys(extra) if ok(v)]
    rnd.shuffle(first)
    pool = []
    for s in spans:
        for v in (ans + s, ans - s):
            if ok(v) and v not in first and v not in pool:
                pool.append(v)
    rnd.shuffle(pool)
    out = first[:2] + pool
    out = list(dict.fromkeys(out))
    k = max(spans) + 1
    while len(out) < 3 and k < 500:
        for v in (ans + k, ans - k):
            if ok(v) and v not in out:
                out.append(v)
        k += 1
    return out


def _pick(rnd, pool, n, avoid=()):
    pool = [p for p in dict.fromkeys(pool) if p not in avoid]
    return rnd.sample(pool, min(n, len(pool)))


def _ed(w):
    """Naive regular past tense, used for believable wrong answers ('goed')."""
    if w.endswith("e"):
        return w + "d"
    if len(w) > 1 and w[-1] == "y" and w[-2] not in "aeiou":
        return w[:-1] + "ied"
    return w + "ed"


def _s(w):
    return w + ("es" if w.endswith(("s", "x", "ch", "sh", "o")) else "s")


def _story(b, kind, x, y):
    n, m = b.rnd.sample(NAMES, 2)
    it = b.rnd.choice(THINGS)
    if kind == "add":
        return b.num("word problem", f"{n} has {x} {it}. {m} gives {n} {y} more. How many now?", x + y, extra=(x + y + 10, x + y - 10))
    if kind == "sub":
        return b.num("word problem", f"{n} has {x} {it} and gives away {y}. How many are left?", x - y, extra=(x - y + 10, x + y))
    if kind == "mul":
        return b.num("word problem", f"There are {x} bags with {y} {it} in each bag. How many {it} in all?", x * y, extra=(x + y, x * y + x, x * y - y))
    return b.num("word problem", f"{x * y} {it} are shared equally among {x} children. How many does each get?", y, extra=(x, y + 1, y - 1))


def _addition(b, n, lo, hi, cap, spans=(1, 2, 10)):
    def one():
        x, y = b.rnd.randint(lo, hi), b.rnd.randint(lo, hi)
        if x + y > cap:
            return False
        return b.num("addition", f"{x} + {y} = ?", x + y, spans=spans, extra=(x + y + 10, x + y - 10))
    b.fill(n, one)


def _subtraction(b, n, lo, hi, spans=(1, 2, 10)):
    def one():
        x, y = b.rnd.randint(lo, hi), b.rnd.randint(lo, hi)
        if y >= x:
            return False
        return b.num("subtraction", f"{x} - {y} = ?", x - y, spans=spans, extra=(x - y + 10, x - y - 10))
    b.fill(n, one)


def _times_tables(b, grade, top=12):
    for t in TABLES[grade]:
        for k in range(2, top + 1):
            b.num("multiplication", f"{t} × {k} = ?", t * k, extra=(t * k + t, t * k - t, t * k + k, t * k - k))


def _division_facts(b, grade, top=12, cap=None):
    for t in TABLES[grade]:
        for k in range(2, top + 1):
            if cap and t * k > cap:
                continue
            b.num("division", f"{t * k} ÷ {t} = ?", k, spans=(1, 2, 3), extra=(k + 1, k - 1, t))


def _missing(b, grade, n):
    tabs = TABLES[grade]

    def one():
        t, k = b.rnd.choice(tabs), b.rnd.randint(2, 10)
        if b.rnd.random() < 0.5:
            return b.num("missing number", f"__ × {t} = {t * k}", k, spans=(1, 2, 3), extra=(t,))
        return b.num("missing number", f"{t * k} ÷ __ = {k}", t, spans=(1, 2, 3), extra=(k,))
    b.fill(n, one)


def _rounding(b, n, step, lo, hi):
    def one():
        v = b.rnd.randint(lo, hi)
        if v % step == step // 2 or v % step == 0:
            return False
        down = v // step * step
        ans = down + step if v - down > step // 2 else down
        other = down if ans != down else down + step
        return b.num("rounding", f"Round {v} to the nearest {step}.", ans, spans=(step,), extra=(other, ans + 2 * step))
    b.fill(n, one)


def _odd_even(b, n, hi):
    def one():
        even = b.rnd.random() < 0.5
        right = b.rnd.choice([v for v in range(1, hi + 1) if (v % 2 == 0) == even])
        others = _pick(b.rnd, [v for v in range(1, hi + 1) if (v % 2 == 0) != even], 3)
        opts = [right] + others
        b.rnd.shuffle(opts)
        word = "even" if even else "odd"
        return b.add("odd and even", f"Which number is {word}: {', '.join(map(str, opts[:-1]))} or {opts[-1]}?", right, others)
    b.fill(n, one)


def _compare(b, n, lo, hi):
    def one():
        v = b.rnd.sample(range(lo, hi + 1), 3)
        big = b.rnd.random() < 0.5
        right = max(v) if big else min(v)
        return b.add("comparing", f"Which number is the {'biggest' if big else 'smallest'}: {v[0]}, {v[1]} or {v[2]}?",
                     right, [x for x in v if x != right])
    b.fill(n, one)


def _perimeter_area(b, n, lo, hi):
    def one():
        l, w = b.rnd.randint(lo, hi), b.rnd.randint(lo, hi)
        if l == w:
            return False
        if b.rnd.random() < 0.5:
            return b.num("perimeter", f"A rectangle is {l} cm long and {w} cm wide. What is its perimeter in cm?",
                         2 * (l + w), extra=(l * w, l + w, 2 * l + w))
        return b.num("area", f"A rectangle is {l} cm long and {w} cm wide. What is its area in square cm?",
                     l * w, extra=(2 * (l + w), l + w, l * w + l))
    b.fill(n, one)


def _fraction_of(b, n, fracs, lo, hi):
    def one():
        p, q = b.rnd.choice(fracs)
        total = q * b.rnd.randint(max(lo // q, 1), max(hi // q, 2))
        ans = total // q * p
        return b.num("fractions", f"What is {p}/{q} of {total}?", ans, spans=(1, 2, 5), extra=(total // q, total - ans, total // q * (p + 1)))
    b.fill(n, one)


def _place_value(b, n, digits):
    names = ["ones", "tens", "hundreds", "thousands", "ten thousands"]

    def one():
        v = b.rnd.randint(10 ** (digits - 1), 10 ** digits - 1)
        s = str(v)
        i = b.rnd.randint(0, digits - 1)
        place = names[digits - 1 - i]
        ans = s[i]
        wrong = [d for d in dict.fromkeys(s) if d != ans] + [str((int(ans) + 1) % 10), str((int(ans) + 2) % 10)]
        return b.add("place value", f"In {v}, which digit is in the {place} place?", ans, wrong)
    b.fill(n, one)


# ---------------------------------------------------------------- MATH
def get_grade1_math():
    """Grade 1: counting, adding and subtracting within 20, missing numbers, tens and ones, halves, shapes."""
    b = _Bank(1, "math")
    r = b.rnd
    for n in r.sample(range(1, 99), 35):
        b.num("counting", f"What number comes after {n}?", n + 1, spans=(1, 2, 10), extra=(n, n + 2))
    for n in r.sample(range(2, 101), 25):
        b.num("counting", f"What number comes before {n}?", n - 1, spans=(1, 2, 10), extra=(n, n - 2))
    for s in (2, 5, 10):
        for k in range(1, 7):
            a = s * k
            b.num("counting", f"Count on by {s}s: {a}, {a + s}, {a + 2 * s}, __", a + 3 * s, spans=(1, 2, s))
    for x in range(1, 10):                                   # sums to 10
        for y in range(1, 10):
            if x + y <= 10:
                b.num("addition", f"{x} + {y} = ?", x + y, spans=(1, 2, 3), hi=12)
    pairs = [(x, y) for x in range(2, 13) for y in range(2, 13) if 11 <= x + y <= 20]
    for x, y in r.sample(pairs, 50):                         # sums 11 to 20
        b.num("addition", f"{x} + {y} = ?", x + y, spans=(1, 2, 3), hi=23)
    for x in range(2, 11):                                   # take away within 10
        for y in range(1, x):
            b.num("subtraction", f"{x} - {y} = ?", x - y, spans=(1, 2, 3), hi=10)
    pairs = [(x, y) for x in range(11, 21) for y in range(2, 10) if x - y >= 2]
    for x, y in r.sample(pairs, 40):
        b.num("subtraction", f"{x} - {y} = ?", x - y, spans=(1, 2, 3), hi=20)
    pairs = [(a, c) for c in range(3, 21) for a in range(1, c)]
    for a, c in r.sample(pairs, 30):
        b.num("missing number", f"{a} + __ = {c}", c - a, spans=(1, 2, 3))
    for a, c in r.sample(pairs, 15):
        b.num("missing number", f"__ + {a} = {c}", c - a, spans=(1, 2, 3))
    for a, c in r.sample(pairs, 20):
        b.num("missing number", f"{c} - __ = {a}", c - a, spans=(1, 2, 3))
    _compare(b, 40, 1, 50)
    for n in range(1, 11):
        b.num("doubles", f"Double {n} = ?", 2 * n, spans=(1, 2), extra=(n, 2 * n + 1))
        b.num("halves", f"Half of {2 * n} = ?", n, spans=(1, 2), extra=(2 * n, n + 1))
    for t in range(1, 10):
        b.num("tens and ones", f"How many tens are in {10 * t}?", t, spans=(1, 2), extra=(10 * t,))
        for o in r.sample(range(0, 10), 3):
            b.num("tens and ones", f"{t} tens and {o} ones = ?", 10 * t + o, spans=(1, 10), extra=(10 * o + t, t + o))
    _odd_even(b, 24, 30)
    b.rows("shapes", """
How many sides does a triangle have?|3|2|4|5
How many sides does a square have?|4|3|5|6
How many sides does a rectangle have?|4|3|2|5
How many corners does a triangle have?|3|2|4|1
How many corners does a square have?|4|3|5|2
Which shape has 3 sides?|triangle|square|circle|rectangle
Which shape has 4 equal sides?|square|triangle|circle|oval
Which shape is round like a ball?|circle|square|triangle|rectangle
Which solid shape looks like a ball?|sphere|cube|cone|cylinder
Which solid shape looks like a dice?|cube|sphere|cone|cylinder
""")
    b.rows("everyday", """
How many days are in a week?|7|5|6|8
How many fingers are on two hands?|10|5|8|12
How many legs does a dog have?|4|2|3|6
How many wheels does a bicycle have?|2|1|3|4
How many eyes do you have?|2|1|3|4
How many days are there from Monday to Friday?|5|4|6|7
""")
    for i, d in enumerate(DAYS):
        b.add("days", f"What day comes after {d}?", DAYS[(i + 1) % 7], _pick(r, DAYS, 3, avoid=(DAYS[(i + 1) % 7], d)))
    return b.done()


def get_grade2_math():
    """Grade 2: add and subtract within 100, skip counting, tables 2,3,4,5,10,11, place value, halves, simple stories."""
    b = _Bank(2, "math")
    r = b.rnd
    _addition(b, 70, 11, 89, 99)
    _subtraction(b, 60, 10, 99)
    for _ in range(30):
        c = r.randint(20, 100)
        a = r.randint(5, c - 5)
        b.num("missing number", f"{a} + __ = {c}", c - a, extra=(c - a + 10, c - a - 10))
    for _ in range(20):
        c = r.randint(10, 60)
        a = r.randint(5, 40)
        b.num("missing number", f"__ - {a} = {c}", c + a, extra=(c + a + 10, c + a - 10))
    for s in (2, 3, 4, 5, 10):
        for k in range(1, 6):
            a = s * k
            b.num("counting", f"Count on by {s}s: {a}, {a + s}, {a + 2 * s}, __", a + 3 * s, spans=(1, 2, s))
    _times_tables(b, 2, 10)
    for t in (2, 5, 10):
        for k in range(2, 11):
            b.num("division", f"{t * k} ÷ {t} = ?", k, spans=(1, 2, 3), extra=(k + 1, k - 1, t))
    _place_value(b, 20, 2)
    for _ in range(25):
        t, o = r.randint(1, 9), r.randint(0, 9)
        b.num("place value", f"{t} tens and {o} ones = ?", 10 * t + o, spans=(1, 10), extra=(10 * o + t, t + o))
    for _ in range(25):
        n = r.randint(10, 90)
        b.num("10 more, 10 less", f"What is 10 more than {n}?", n + 10, spans=(1, 2, 10), extra=(n + 1, n + 100))
        b.num("10 more, 10 less", f"What is 10 less than {n + 10}?", n, spans=(1, 2, 10), extra=(n + 1, n + 20))
    _compare(b, 30, 10, 99)

    def sign():
        x, y = r.sample(range(10, 100), 2)
        return b.add("comparing", f"Which sign fits: {x} __ {y}?", ">" if x > y else "<", ["<" if x > y else ">", "="])
    b.fill(25, sign)
    _odd_even(b, 20, 60)
    for n in range(2, 41, 2):
        b.num("halves", f"Half of {n} = ?", n // 2, spans=(1, 2), extra=(n, n // 2 + 1))
    for q in (4, 8, 12, 16, 20, 40):
        b.num("fractions", f"What is 1/4 of {q}?", q // 4, spans=(1, 2), extra=(q // 2, q))
    for _ in range(40):
        x, y = r.randint(20, 60), r.randint(5, 19)
        _story(b, r.choice(["add", "sub"]), x, y)
    for _ in range(12):
        _story(b, "mul", r.choice([2, 3, 4, 5]), r.randint(2, 6))
    b.rows("shapes and time", """
How many sides does a pentagon have?|5|4|6|8
How many sides does a hexagon have?|6|5|7|8
How many minutes are in one hour?|60|30|100|24
How many hours are in one day?|24|12|60|48
How many months are in a year?|12|10|11|7
How many days are in a week?|7|5|6|8
How many centimetres are in 1 metre?|100|10|1000|50
""")
    for i, m in enumerate(MONTHS):
        b.add("months", f"Which month comes after {m}?", MONTHS[(i + 1) % 12], _pick(r, MONTHS, 3, avoid=(m, MONTHS[(i + 1) % 12])))
    return b.done()


def get_grade3_math():
    """Grade 3: 3-digit add/subtract, tables 2-6, 10, 11, division facts, rounding, fractions of amounts, perimeter."""
    b = _Bank(3, "math")
    r = b.rnd
    _addition(b, 60, 100, 899, 999, spans=(1, 10, 100))
    _subtraction(b, 60, 100, 999, spans=(1, 10, 100))
    _addition(b, 25, 20, 99, 199)
    _times_tables(b, 3)
    _division_facts(b, 3)
    _missing(b, 3, 30)
    _place_value(b, 30, 3)
    _rounding(b, 30, 10, 11, 999)
    _rounding(b, 15, 100, 101, 999)
    _fraction_of(b, 30, [(1, 2), (1, 4), (1, 3), (3, 4), (1, 5), (1, 10)], 8, 60)
    b.rows("fractions", """
Which is the biggest: 1/2, 1/4 or 1/8?|1/2|1/4|1/8
Which is the smallest: 1/2, 1/3 or 1/5?|1/5|1/2|1/3
Which is the biggest: 1/3, 1/4 or 1/10?|1/3|1/4|1/10
Which is the smallest: 1/2, 1/4 or 1/6?|1/6|1/2|1/4
How many quarters make one whole?|4|2|3|8
How many halves make one whole?|2|1|3|4
""")
    for s in range(2, 16):
        b.num("perimeter", f"A square has sides of {s} cm. What is its perimeter in cm?", 4 * s, extra=(s * s, 2 * s, s + 4))
    _perimeter_area(b, 25, 3, 15)
    for s in range(2, 11):
        b.num("area", f"A square has sides of {s} cm. What is its area in square cm?", s * s, extra=(4 * s, 2 * s, s * s + s))
    for _ in range(25):
        _story(b, r.choice(["add", "sub"]), r.randint(100, 500), r.randint(20, 99))
    for _ in range(20):
        _story(b, "mul", r.choice(TABLES[3]), r.randint(2, 10))
    for _ in range(18):
        _story(b, "div", r.choice([2, 3, 4, 5, 6]), r.randint(2, 10))
    for s in (3, 4, 6, 7, 8, 9):
        for k in range(1, 5):
            a = s * k
            b.num("counting", f"Count on by {s}s: {a}, {a + s}, {a + 2 * s}, __", a + 3 * s, spans=(1, 2, s))
    _odd_even(b, 20, 200)
    b.rows("measures", """
How many minutes are in 2 hours?|120|60|100|200
How many days are in 2 weeks?|14|7|12|20
How many centimetres are in 3 metres?|300|30|3000|13
How many grams are in 1 kilogram?|1000|100|10|500
How many millilitres are in 1 litre?|1000|100|10|500
How many months are in half a year?|6|3|12|4
""")
    return b.done()


def get_grade4_math():
    """Grade 4: 4-digit add/subtract, tables 2-7 and 10-12, 2-digit x 1-digit, fractions, tenths, area, factors."""
    b = _Bank(4, "math")
    r = b.rnd
    _addition(b, 35, 1000, 6000, 9999, spans=(1, 10, 100, 1000))
    _subtraction(b, 35, 1000, 9999, spans=(1, 10, 100, 1000))
    _times_tables(b, 4)
    _division_facts(b, 4)

    def two_by_one():
        x, y = r.randint(12, 49), r.randint(2, 9)
        return b.num("multiplication", f"{x} × {y} = ?", x * y, extra=(x * y + 10, x * y - 10, x * y + y))
    b.fill(40, two_by_one)

    def divide():
        d, q = r.randint(2, 9), r.randint(11, 40)
        return b.num("division", f"{d * q} ÷ {d} = ?", q, spans=(1, 2, 10), extra=(q + 10, q - 10))
    b.fill(30, divide)
    _missing(b, 4, 30)
    _place_value(b, 25, 4)
    _rounding(b, 20, 10, 101, 9999)
    _rounding(b, 20, 100, 101, 9999)
    _fraction_of(b, 40, [(1, 2), (1, 4), (3, 4), (1, 5), (2, 3), (1, 3), (2, 5), (3, 10)], 12, 100)
    eq = [((1, 2), (2, 4)), ((1, 2), (3, 6)), ((1, 2), (4, 8)), ((1, 2), (5, 10)), ((1, 3), (2, 6)), ((1, 3), (3, 9)),
          ((1, 3), (4, 12)), ((2, 3), (4, 6)), ((2, 3), (6, 9)), ((3, 4), (6, 8)), ((3, 4), (9, 12)), ((1, 4), (2, 8)),
          ((1, 4), (3, 12)), ((1, 5), (2, 10)), ((2, 5), (4, 10))]
    for (p, q), (c, d) in eq:
        b.num("fractions", f"{p}/{q} = __/{d}", c, spans=(1, 2, 3), extra=(p, d - q))
        wrong = [f"{x}/{y}" for x, y in [(p, d), (c, q), (c + 1, d), (p + 1, d - 1), (c, d + 1)] if x * q != y * p]
        b.add("fractions", f"Which fraction is equal to {p}/{q}?", f"{c}/{d}", wrong)
    for d in (5, 6, 7, 8, 9, 10, 12):
        for _ in range(2):
            x = r.randint(1, d - 2)
            y = r.randint(1, d - 1 - x)
            ans = x + y
            b.add("fractions", f"{x}/{d} + {y}/{d} = ?", f"{ans}/{d}", [f"{ans}/{2 * d}", f"{ans + 1}/{d}", f"{ans - 1}/{d}", f"{x * y}/{d}"])
    for k in range(1, 10):
        b.add("decimals", f"Write {k}/10 as a decimal.", f"0.{k}", [f"{k}.0", f"0.0{k}", f"0.{(k % 9) + 1}"])
        b.add("decimals", f"Write 0.{k} as a fraction.", f"{k}/10", [f"{k}/100", f"1/{k}" if k > 1 else "1/100", f"{k + 1}/10"])
    for _ in range(25):
        x, y = r.randint(1, 9), r.randint(1, 9)
        b.dec("decimals", f"0.{x} + 0.{y} = ?", x + y, 1, spans=(1, 2, 10))
    _perimeter_area(b, 40, 4, 25)
    for n in range(2, 13):
        mult = [m for m in range(n * 2, n * 12 + 1, n)]
        right = r.choice(mult)
        wrong = _pick(r, [v for v in range(n * 2, n * 12 + 1) if v % n], 3)
        opts = [right] + wrong
        r.shuffle(opts)
        b.add("multiples", f"Which of these is a multiple of {n}: {', '.join(map(str, opts[:-1]))} or {opts[-1]}?", right, wrong)
    for n in (12, 16, 18, 20, 24, 28, 30, 32, 36, 40, 42, 45, 48, 60):
        facs = [f for f in range(2, n) if n % f == 0]
        non = [v for v in range(2, n) if n % v]
        right = r.choice(facs)
        wrong = _pick(r, non, 3)
        opts = [right] + wrong
        r.shuffle(opts)
        b.add("factors", f"Which of these is a factor of {n}: {', '.join(map(str, opts[:-1]))} or {opts[-1]}?", right, wrong)
    roman = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII", 9: "IX", 10: "X", 11: "XI", 12: "XII",
             13: "XIII", 14: "XIV", 15: "XV", 16: "XVI", 17: "XVII", 18: "XVIII", 19: "XIX", 20: "XX"}
    for n in range(4, 21):
        b.add("roman numerals", f"What is {roman[n]} in numbers?", n, [n + 1, n - 1, n + 5] if n > 5 else [n + 1, n + 2, n + 5])
    for _ in range(30):
        _story(b, r.choice(["add", "sub"]), r.randint(300, 900), r.randint(40, 299))
    for _ in range(20):
        _story(b, "mul", r.randint(3, 12), r.randint(3, 12))
    for _ in range(18):
        _story(b, "div", r.randint(3, 9), r.randint(4, 12))
    b.rows("measures", """
How many metres are in 2 kilometres?|2000|200|20|20000
How many centimetres are in 5 metres?|500|50|5000|55
How many grams are in 3 kilograms?|3000|300|30|3100
How many minutes are in 3 hours?|180|130|300|360
How many hours are in 2 days?|48|24|12|72
How many months are in 3 years?|36|30|24|12
""")
    return b.done()


def get_grade5_math():
    """Grade 5: big numbers, all tables, long multiplication and division, decimals, fractions, percentages, primes, HCF/LCM."""
    b = _Bank(5, "math")
    r = b.rnd
    _addition(b, 25, 10000, 60000, 99999, spans=(1, 10, 100, 1000))
    _subtraction(b, 25, 10000, 99999, spans=(1, 10, 100, 1000))
    _times_tables(b, 5)
    _missing(b, 5, 25)

    def long_mul():
        x, y = r.randint(12, 35), r.randint(11, 25)
        return b.num("multiplication", f"{x} × {y} = ?", x * y, spans=(10, 20, 100), extra=(x * y + 10, x * y - 10, x * y + x))
    b.fill(35, long_mul)

    def big_mul():
        x, y = r.randint(101, 499), r.randint(2, 9)
        return b.num("multiplication", f"{x} × {y} = ?", x * y, spans=(10, 100), extra=(x * y + 10, x * y - 10, x * y + 100))
    b.fill(20, big_mul)

    def divide():
        d, q = r.randint(2, 9), r.randint(21, 150)
        return b.num("division", f"{d * q} ÷ {d} = ?", q, spans=(1, 2, 10), extra=(q + 10, q - 10))
    b.fill(35, divide)

    def divide2():
        d, q = r.randint(11, 25), r.randint(5, 20)
        return b.num("division", f"{d * q} ÷ {d} = ?", q, spans=(1, 2, 10), extra=(q + 1, q - 1, q + 10))
    b.fill(30, divide2)
    for _ in range(40):
        x, y = r.randint(105, 999), r.randint(105, 999)
        b.dec("decimals", f"{x / 100:.2f} + {y / 100:.2f} = ?", x + y, 2, spans=(1, 10, 100))
        if x > y:
            b.dec("decimals", f"{x / 100:.2f} - {y / 100:.2f} = ?", x - y, 2, spans=(1, 10, 100))
    for _ in range(25):
        w, k = r.randint(2, 9), r.randint(2, 9)
        b.dec("decimals", f"{w / 10:.1f} × {k} = ?", w * k, 1, spans=(1, 2, 10), extra=(w * k * 10,))
    for x in r.sample([v for v in range(11, 100) if v % 10], 25):
        b.num("decimals", f"{x / 10:.1f} × 10 = ?", x, spans=(1, 10, 100), extra=(x * 10, x + 1))
    pairs = [(Fraction(1, 2), Fraction(1, 4)), (Fraction(1, 3), Fraction(1, 6)), (Fraction(1, 2), Fraction(1, 3)),
             (Fraction(1, 4), Fraction(1, 8)), (Fraction(2, 5), Fraction(1, 10)), (Fraction(1, 5), Fraction(1, 2)),
             (Fraction(1, 6), Fraction(1, 4)), (Fraction(3, 8), Fraction(1, 4)), (Fraction(1, 3), Fraction(1, 4)),
             (Fraction(2, 3), Fraction(1, 6)), (Fraction(3, 10), Fraction(1, 5)), (Fraction(1, 2), Fraction(1, 6)),
             (Fraction(1, 4), Fraction(1, 3)), (Fraction(1, 5), Fraction(1, 4)), (Fraction(3, 4), Fraction(1, 8))]
    for p, q in pairs:
        s, d = p + q, p - q
        if s < 1 and s.denominator != 1:
            wrong = [f"{p.numerator + q.numerator}/{p.denominator + q.denominator}", f"{s.numerator + 1}/{s.denominator}",
                     f"{s.numerator}/{s.denominator + 1}"]
            b.add("fractions", f"{p} + {q} = ?", str(s), wrong)
        if d > 0 and d.denominator != 1:
            wrong = [f"{d.numerator + 1}/{d.denominator}", f"{d.numerator}/{d.denominator + 1}", f"{d.numerator}/{d.denominator * 2}"]
            b.add("fractions", f"{p} - {q} = ?", str(d), wrong)
    _fraction_of(b, 30, [(3, 4), (2, 3), (3, 5), (5, 6), (7, 10), (4, 5), (3, 8), (5, 8)], 24, 200)
    for n, d in [(1, 2), (1, 4), (3, 4), (1, 5), (2, 5), (3, 5), (4, 5), (1, 10), (3, 10), (7, 10), (9, 10), (1, 20)]:
        pc = n * 100 // d
        b.add("percentages", f"Write {n}/{d} as a percentage.", f"{pc}%", [f"{pc + 5}%", f"{pc - 5 if pc > 5 else pc + 15}%", f"{n * 10}%" if n * 10 != pc else f"{pc + 25}%"])
    for pc in (10, 20, 25, 50, 75):
        for n in r.sample([20, 40, 60, 80, 100, 120, 160, 200, 240, 300, 400, 500], 5):
            ans = pc * n // 100
            b.num("percentages", f"What is {pc}% of {n}?", ans, spans=(1, 2, 5, 10), extra=(n // 10, n - ans, ans * 2))
    for a, c in [(6, 8), (4, 6), (10, 15), (9, 12), (12, 16), (6, 9), (8, 12), (15, 20), (14, 21), (10, 25), (18, 24), (20, 30),
                 (16, 24), (12, 18), (9, 15), (14, 28), (30, 45), (36, 48), (21, 28), (24, 32)]:
        g = math.gcd(a, c)
        s = Fraction(a, c)
        b.add("fractions", f"Write {a}/{c} in its simplest form.", str(s),
              [f"{a}/{c}", f"{s.numerator + 1}/{s.denominator}", f"{s.numerator}/{s.denominator + 1}", f"{a // g + 1}/{c // g + 1}"])
    for n in range(11, 21):
        b.num("squares", f"{n}² = ?", n * n, spans=(1, 2, 10, 20), extra=(n * 2, n * n + n, n * n - n))
    for n in range(2, 16):
        b.num("square roots", f"What is the square root of {n * n}?", n, spans=(1, 2, 3), extra=(n * 2, n * n // 4 or 1))
    primes = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97]
    comps = [9, 15, 21, 25, 27, 33, 35, 39, 45, 49, 51, 55, 57, 63, 65, 69, 77, 85, 87, 91, 93, 95]
    for p in r.sample(primes, 20):
        wrong = _pick(r, comps, 3)
        opts = [p] + wrong
        r.shuffle(opts)
        b.add("prime numbers", f"Which of these is a prime number: {', '.join(map(str, opts[:-1]))} or {opts[-1]}?", p, wrong)
    for a, c in [(4, 6), (6, 8), (3, 5), (4, 10), (6, 9), (8, 12), (5, 10), (6, 10), (9, 12), (10, 15), (12, 18), (8, 20), (15, 20),
                 (12, 16), (14, 21), (18, 24), (6, 15), (16, 24), (20, 30), (9, 15)]:
        g, l = math.gcd(a, c), a * c // math.gcd(a, c)
        b.num("HCF and LCM", f"What is the HCF of {a} and {c}?", g, spans=(1, 2, 3), extra=(l, a * c, 1))
        b.num("HCF and LCM", f"What is the LCM of {a} and {c}?", l, spans=(1, 2, 6), extra=(a * c, g, a + c))

    def average():
        k = r.choice([3, 4, 5])
        m = r.randint(5, 30)
        nums = [r.randint(max(1, m - 8), m + 8) for _ in range(k - 1)]
        last = m * k - sum(nums)
        if last < 1:
            return False
        nums.append(last)
        r.shuffle(nums)
        return b.num("average", f"What is the average of {', '.join(map(str, nums[:-1]))} and {nums[-1]}?", m, spans=(1, 2, 3), extra=(sum(nums), max(nums)))
    b.fill(20, average)

    def order():
        x, y, z = r.randint(2, 9), r.randint(2, 9), r.randint(2, 9)
        kind = r.randint(0, 2)
        if kind == 0:
            return b.num("order of operations", f"{x} + {y} × {z} = ?", x + y * z, extra=((x + y) * z, x * y + z))
        if kind == 1:
            return b.num("order of operations", f"({x} + {y}) × {z} = ?", (x + y) * z, extra=(x + y * z, x * y + z))
        a = y * z + r.randint(1, 9)
        return b.num("order of operations", f"{a} - {y} × {z} = ?", a - y * z, extra=((a - y) * z,))
    b.fill(20, order)

    def negatives():
        x, y = r.randint(1, 15), r.randint(1, 15)
        if x == y:
            return False
        if r.random() < 0.5:
            return b.num("negative numbers", f"{min(x, y)} - {max(x, y)} = ?", min(x, y) - max(x, y), lo=-40,
                         spans=(1, 2, 10), extra=(abs(x - y), -(x + y)))
        return b.num("negative numbers", f"-{x} + {y} = ?", y - x, lo=-40, spans=(1, 2, 10), extra=(-(x + y), x + y))
    b.fill(20, negatives)
    _perimeter_area(b, 30, 5, 30)
    for _ in range(10):
        base, h = r.choice([4, 6, 8, 10, 12, 14]), r.choice([3, 4, 5, 6, 8, 10])
        b.num("area", f"A triangle has a base of {base} cm and a height of {h} cm. What is its area in square cm?",
              base * h // 2, extra=(base * h, base + h))
    for sp in range(20, 100, 10):
        t = r.choice([2, 3, 4, 5])
        b.num("speed", f"A car travels {sp * t} km in {t} hours. What is its average speed in km/h?", sp, spans=(5, 10), extra=(sp * t, sp + t))
    for _ in range(12):
        a, c = r.choice([(1, 2), (1, 3), (2, 3), (3, 2), (2, 5), (3, 4), (4, 5)]), r.randint(2, 6)
        total = (a[0] + a[1]) * c
        b.num("ratio", f"Boys and girls are in the ratio {a[0]}:{a[1]}. There are {a[0] * c} boys. How many girls are there?", a[1] * c,
              spans=(1, 2, c), extra=(total, a[0] * c))
    for n in range(2, 10):
        b.num("units", f"{n} km = __ m", n * 1000, spans=(100, 1000), extra=(n * 100, n * 10000))
        b.num("units", f"{n} kg = __ g", n * 1000, spans=(100, 1000), extra=(n * 100, n * 10000))
        b.num("units", f"{n} hours = __ minutes", n * 60, spans=(10, 60), extra=(n * 100, n * 30))
        b.num("units", f"{n} m = __ cm", n * 100, spans=(10, 100), extra=(n * 10, n * 1000))
        b.num("units", f"{n} litres = __ ml", n * 1000, spans=(100, 1000), extra=(n * 100, n * 10000))
    for _ in range(25):
        _story(b, r.choice(["add", "sub"]), r.randint(1200, 8000), r.randint(150, 999))
    for _ in range(18):
        _story(b, "mul", r.randint(6, 25), r.randint(6, 25))
    for _ in range(18):
        _story(b, "div", r.randint(4, 12), r.randint(6, 30))
    return b.done()


# ---------------------------------------------------------------- ENGLISH word lists
# Words that mean the same are written in one line (a group). Groups are grouped by the grade they first appear in.
SYN = {
    2: ["big large huge", "small little tiny", "happy glad", "fast quick", "sad unhappy", "begin start", "finish end",
        "pretty beautiful", "clever smart", "sleepy tired", "shut close", "jump leap", "shout yell", "sick ill",
        "angry mad", "wet damp", "talk speak", "kind nice", "rock stone"],
    3: ["brave courageous", "scared afraid frightened", "quiet silent", "noisy loud", "clean spotless", "cold chilly",
        "funny amusing", "strong powerful", "weak feeble", "rich wealthy", "choose select", "buy purchase",
        "hide conceal", "fix repair mend", "stop halt", "throw toss", "gift present", "journey trip", "mistake error",
        "enough sufficient", "tidy neat", "difficult hard tough", "easy simple", "honest truthful", "lazy idle",
        "rude impolite", "polite courteous", "walk stroll", "look gaze stare", "help assist aid", "ask inquire",
        "answer reply respond", "delay postpone"],
    4: ["huge enormous gigantic", "angry furious", "tired exhausted", "famous renowned", "hungry starving", "important vital",
        "enemy foe", "friend companion", "glad pleased", "correct accurate right", "danger peril", "brief concise",
        "begin commence", "keep retain", "wish desire", "calm peaceful", "amazing wonderful", "annoy irritate",
        "attempt try", "grab seize", "terrible awful dreadful", "tasty delicious", "shine glow"],
    5: ["abundant plentiful", "generous charitable", "reluctant unwilling", "essential necessary", "obvious clear evident",
        "rare scarce", "ordinary common usual", "vanish disappear", "hesitate pause", "diligent hardworking",
        "fragile delicate", "genuine real authentic", "humble modest", "cautious careful", "swift rapid",
        "ancient old", "conclude finish", "ignore overlook", "strange odd peculiar", "furious livid"],
}
# Opposites: "word opposite".
ANT = {
    1: ["hot cold", "up down", "big small", "in out", "day night", "happy sad", "fast slow", "long short", "wet dry",
        "old new", "hard soft", "full empty", "yes no", "open close", "stop go", "boy girl", "tall short", "light dark",
        "fat thin", "good bad", "high low", "near far", "clean dirty"],
    2: ["early late", "heavy light", "strong weak", "brave afraid", "rich poor", "easy hard", "sweet sour", "polite rude",
        "buy sell", "push pull", "give take", "laugh cry", "sleep wake", "start finish", "left right", "inside outside",
        "above below", "front back", "first last", "always never"],
    3: ["arrive depart", "accept refuse", "increase decrease", "win lose", "love hate", "safe dangerous", "public private",
        "remember forget", "borrow lend", "victory defeat", "innocent guilty", "rough smooth", "wide narrow",
        "shallow deep", "success failure", "build destroy", "true false", "loud quiet", "enemy friend"],
    4: ["brave cowardly", "truth lie", "include exclude", "maximum minimum", "permanent temporary", "visible invisible",
        "possible impossible", "natural artificial", "approve disapprove", "ancient modern", "generous selfish",
        "expand contract", "ascend descend", "arrival departure", "senior junior", "attack defend"],
    5: ["vague precise", "abundant scarce", "cautious reckless", "humble arrogant", "fragile sturdy", "optimistic pessimistic",
        "transparent opaque", "voluntary compulsory", "hostile friendly", "diligent lazy", "mature immature",
        "praise criticise", "rapid slow", "reluctant eager", "ordinary extraordinary", "temporary permanent", "conceal reveal",
        "scarce plentiful", "complicated simple", "ignorant knowledgeable"],
}


class _Lexicon:
    """Knows which words are really synonyms or opposites, so a wrong option is never secretly right."""

    def __init__(self):
        self.parent = {}
        for groups in SYN.values():
            for g in groups:
                words = g.split()
                for w in words[1:]:
                    self._union(words[0], w)
        self.opp = {}
        for pairs in ANT.values():
            for p in pairs:
                a, c = p.split()
                self.opp.setdefault(self._find(a), set()).add(self._find(c))
                self.opp.setdefault(self._find(c), set()).add(self._find(a))
        self.members = {}
        for w in list(self.parent):
            self.members.setdefault(self._find(w), set()).add(w)
        for pairs in ANT.values():
            for p in pairs:
                for w in p.split():
                    self.members.setdefault(self._find(w), set()).add(w)

    def _find(self, w):
        self.parent.setdefault(w, w)
        while self.parent[w] != w:
            self.parent[w] = self.parent[self.parent[w]]
            w = self.parent[w]
        return w

    def _union(self, a, c):
        self.parent[self._find(a)] = self._find(c)

    def same(self, w):
        """Every word that means the same as w (including w)."""
        return set(self.members.get(self._find(w), {w}))

    def opposite(self, w):
        """Every word that is an opposite of w or of its synonyms."""
        out = set()
        for root in self.opp.get(self._find(w), ()):
            out |= self.members.get(root, {root})
        return out

    def known(self, grade):
        words = set()
        for g in range(1, grade + 1):
            for line in SYN.get(g, []) + ANT.get(g, []):
                words |= set(line.split())
        return sorted(words)


LEX = _Lexicon()


def _synonyms(b, grade):
    pool = LEX.known(grade)
    for line in SYN.get(grade, []):
        words = line.split()
        for w in words:
            for a in b.rnd.sample([x for x in words if x != w], min(2, len(words) - 1)):
                b.add("synonyms", f"Which word means the same as “{w}”?", a, _pick(b.rnd, pool, 3, avoid=LEX.same(w) | LEX.same(a)))


def _antonyms(b, grade):
    pool = LEX.known(grade)
    for line in ANT.get(grade, []):
        w1, w2 = line.split()
        for w, a in ((w1, w2), (w2, w1)):
            nope = LEX.same(w) | LEX.opposite(w) | LEX.same(a)
            b.add("opposites", f"Which word is opposite in meaning to “{w}”?", a, _pick(b.rnd, pool, 3, avoid=nope))


def _plurals(b, block):
    for row in block.strip().split("\n"):
        s, p, *wrong = row.split("|")
        b.add("plurals", f"What is the plural of “{s}”?", p, wrong)


def _spelling(b, block):
    for row in block.strip().split("\n"):
        w, *wrong = row.split("|")
        b.add("spelling", "Which word is spelled correctly?", w, wrong, unique=False)


def _alphabet_order(b, n, pool):
    def one():
        w = b.rnd.sample(pool, 3)
        if len({x[0] for x in w}) < 3:
            return False
        first = b.rnd.random() < 0.5
        right = min(w) if first else max(w)
        return b.add("alphabet order", f"Which word comes {'first' if first else 'last'} in ABC order: {w[0]}, {w[1]} or {w[2]}?",
                     right, [x for x in w if x != right])
    b.fill(n, one)


def _syllables(b, block):
    for row in block.strip().split("\n"):
        w, n = row.split("|")
        b.num("syllables", f"How many syllables (beats) are in “{w}”?", int(n), spans=(1, 2), lo=1, hi=5)


def _day_month(b):
    for i, d in enumerate(DAYS):
        b.add("days", f"What day comes after {d}?", DAYS[(i + 1) % 7], _pick(b.rnd, DAYS, 3, avoid=(d, DAYS[(i + 1) % 7])))
        b.add("days", f"What day comes before {d}?", DAYS[i - 1], _pick(b.rnd, DAYS, 3, avoid=(d, DAYS[i - 1])))
    for i, m in enumerate(MONTHS):
        b.add("months", f"Which month comes after {m}?", MONTHS[(i + 1) % 12], _pick(b.rnd, MONTHS, 3, avoid=(m, MONTHS[(i + 1) % 12])))


def _word_class(b, block, kinds=("noun", "verb", "adjective", "adverb")):
    """Rows 'sentence|word|class'."""
    for row in block.strip().split("\n"):
        sent, word, kind = row.split("|")
        b.add("word classes", f"In “{sent}”, what kind of word is “{word}”?", kind, _pick(b.rnd, list(kinds), 3, avoid=(kind,)))


# ---------------------------------------------------------------- ENGLISH
FIRST_LETTER = {
    "a": "apple ant arm", "b": "ball bag bed", "c": "cat cup cow", "d": "dog doll duck", "e": "egg ear elephant",
    "f": "fish fan frog", "g": "goat girl gate", "h": "hen hat house", "i": "ink igloo insect", "j": "jug jam jet",
    "k": "kite king key", "l": "lion leg lamp", "m": "mango milk mat", "n": "net nose nut", "o": "orange owl ox",
    "p": "pen pig pot", "q": "queen quilt quiz", "r": "rat rice ring", "s": "sun sock star", "t": "tap tree toy",
    "u": "umbrella uncle up", "v": "van vase vest", "w": "water web wind", "y": "yam yellow yawn", "z": "zebra zip zoo",
}
RHYMES = ["cat hat bat mat rat sat fat", "dog log fog hog", "pen hen ten men den", "sun run fun bun", "bed red head",
          "big pig dig wig", "hop top mop pop", "cake lake make bake", "ball tall wall fall", "star car far jar",
          "bee tree see me", "light night kite bite", "boat coat goat", "fish dish wish", "ring king sing wing",
          "book cook look hook", "bell shell well sell", "ship chip trip drip"]
GROUPS = {"animal": "goat lion cow hen dog cat fish monkey elephant frog", "fruit": "mango banana pawpaw apple pineapple guava grape coconut",
          "colour": "red blue green yellow black white brown pink", "body part": "hand leg nose ear eye head mouth arm",
          "toy": "ball doll kite robot", "clothes": "shirt shoe cap dress trousers sock skirt"}
SPELL = {
    1: """
fish|fush|fich|fsih
ship|shup|shpi|shhip
milk|malk|molk|mik
book|baok|buok|boek
tree|tre|trae|trie
frog|forg|frgo|frrog
duck|dck|dack|dcuk
bell|blel|belll|bll
hand|hannd|hnd|hadn
jump|jmp|jummp|jamp
lamp|lapm|lmp|lmap
nest|nst|nesst|nist
pink|pikn|pinnk|pnik
sing|cing|seng|siing
swim|swm|swmi|swiim
""",
    2: """
because|becuase|beciuse|beceuse
friend|frieend|friund|fraend
school|schoul|cchool|shcool
people|peope|pople|paople
water|watter|witer|woter
again|agin|agaan|agan
said|siad|saud|sadi
where|whree|whre|wheere
house|hosue|housse|huose
mother|moher|motther|mothr
father|fathor|fatheer|fathar
sister|sisster|sistur|siister
brother|brtoher|brather|brothher
thank|thakn|thaank|thenk
great|greut|gerat|gruat
little|litlte|lottle|litte
today|tday|toay|tdoay
many|mayn|muny|mnay
very|vory|vury|viry
would|wolud|wuold|woild
could|coild|cuold|culd
there|tere|thre|therre
their|thiir|ther|teir
round|roudn|roond|roound
found|fuund|foudn|fiund
family|faily|famely|fmaily
animal|animmal|anmial|animl
birthday|bithday|birthdiy|birtdhay
morning|monring|morinng|mornnig
night|nught|niight|nigght
listen|litsen|listten|lsten
laugh|lagh|luagh|lauhg
number|numbber|numbir|numbeer
always|awlays|alwuys|alays
before|bofore|beofre|befare
after|aftur|afetr|afteer
other|othur|otther|oter
every|evory|evrey|evey
please|ploase|pleaes|pleese
sleep|sleip|sleup|sleeep
happy|hapy|hpapy|hppy
climb|cilmb|cliimb|slimb
""",
    3: """
beautiful|beauitful|beaitiful|beautiiful
different|differennt|differnet|dufferent
favourite|fovourite|favoorite|favoerite
answer|answwer|ansewr|answor
believe|believve|beliuve|belivee
bicycle|bicyclle|bisycle|bucycle
build|biild|buid|buld
busy|bsy|bsuy|besy
caught|caeght|saught|caaught
certain|cetain|cerrtain|cretain
chocolate|chocolete|choocolate|cocolate
clothes|cothes|clohtes|cloothes
country|coountry|couuntry|coontry
daughter|daughtre|doughter|daugther
early|earyl|eurly|ealy
earth|earht|eaarth|erath
enough|enoough|enouh|eniugh
exercise|exercuse|exarcise|exercsie
guess|guiss|geess|guass
heard|herad|huard|haard
height|hoight|heihgt|heght
history|hitory|hisotry|histury
island|islannd|ilsand|islad
library|labrary|librarry|librrary
minute|mintue|minote|minete
mountain|mountin|mountan|muntain
notice|notuce|notie|nitice
often|ofton|oftne|ofteen
perhaps|purhaps|perhasp|perhups
popular|populaar|popuar|pepular
promise|proise|promose|promies
purpose|puprose|purpse|purpoose
quarter|quartr|qoarter|quartar
remember|romember|remembir|remomber
shoulder|shulder|shiulder|shhoulder
sometimes|sometames|sometimees|somatimes
straight|staright|straaight|straighht
strength|strangth|strenght|strengh
suppose|suppase|sappose|soppose
though|tohugh|thoguh|thuugh
thought|thooght|thoought|thougt
through|thrugh|thrrough|threugh
tomorrow|tmoorrow|tomrrow|tamorrow
usually|usulaly|usally|useally
weight|weihgt|weighht|wieght
woman|waman|womon|wman
young|yaung|yuung|yonug
""",
    4: """
accident|accdient|acident|accidnet
actually|actualy|actuually|acutally
address|addross|addresss|addrss
appear|appeir|appar|appeor
arrive|arive|arriev|arrrive
breathe|breathhe|braathe|broathe
calendar|salendar|calednar|colendar
centre|cintre|cntre|cente
century|cetnury|cuntury|ceentury
circle|carcle|cirle|sircle
complete|compltee|complote|coplete
consider|consoder|cansider|sonsider
describe|descrbe|desccribe|descrabe
disappear|disappuar|disapepar|disappeur
discover|discovver|dissover|disover
eighth|eughth|eeghth|eighh
experience|experrience|experiene|experince
February|Feburary|Februiry|Febuary
forward|ferward|farward|firward
fruit|fruat|fruiit|fruti
grammar|gammar|grummar|grammur
guard|guird|gaard|goard
imagine|imagien|imugine|imaagine
important|importat|improtant|importannt
interest|intereest|innterest|interrest
knowledge|knnowledge|knowwledge|knowlede
material|maturial|miterial|muterial
medicine|midicine|medacine|medocine
mention|muntion|menton|mentiion
natural|natiral|naturral|naturol
neighbour|neighboor|neigbhour|neighour
ordinary|odrinary|ordinray|ordinnary
particular|particuular|partiicular|particelar
possible|possbile|possiible|posseble
potatoes|pootatoes|pottatoes|potatees
prefer|prefr|prufer|preefr
probably|probaby|pribably|prabably
question|questin|quesion|quistion
recent|rceent|receent|reent
regular|rugular|reguular|regulr
reason|reacon|reison|resaon
sentence|centence|sntence|sentonce
separate|sepirate|separrate|seaprate
special|speceal|sppecial|specoal
strange|strenge|stragne|straange
surprise|surprse|sarprise|sorprise
therefore|therefare|therefre|thereofre
treasure|trasure|treasore|treassure
various|variois|variuos|vraious
""",
    5: """
necessary|neceessary|neessary|necessury
definitely|defintiely|deifnitely|defonitely
occasion|occaion|occaison|occasiun
embarrass|ebarrass|embarrrass|embarruss
accommodate|accommodae|accommodute|accmomodate
conscience|consceence|consciience|connscience
environment|envirinment|environmunt|envoronment
government|governmeent|gevernment|goernment
immediately|immediatoly|immediaely|immedoately
millennium|mollennium|mellennium|millennim
noticeable|notticeable|noticable|nticeable
parallel|parellel|parallal|parallul
privilege|privilage|prviilege|privileeg
pronunciation|pronunsiation|pronuncoation|pronunication
recommend|rcommend|recoommend|recommedn
rhythm|rhthm|rhytmh|rhtyhm
schedule|schadule|scheudle|scchedule
vacuum|vacuem|vasuum|vaceum
weird|weard|weirrd|weurd
achieve|achive|achivee|ashieve
business|businses|businesss|besiness
committee|commiittee|committoe|cimmittee
comfortable|comfortabe|comfotrable|comfrtable
congratulate|congraulate|congretulate|cingratulate
curiosity|curiusity|curiossity|curaosity
desperate|dessperate|despurate|desperete
exaggerate|exaggreate|exaggearte|exaggerae
fascinate|fascinte|fascinite|fascinatte
foreign|foreugn|foreagn|fireign
guarantee|guarntee|guaranete|gearantee
harass|hirass|haass|haross
humorous|huumorous|humroous|huorous
independent|independdent|indepandent|indepondent
intelligence|intelliigence|intalligence|intlligence
jewellery|jewellerry|jewellry|jeellery
licence|lecence|licnece|licene
maintenance|meintenance|maitnenance|maintanance
official|offficial|officcial|offucial
possession|possesion|pessession|possesison
restaurant|retaurant|rectaurant|restaorant
sacrifice|secrifice|sacifice|scrifice
successful|successfol|successul|successfful
temperature|tmeperature|temmperature|temperatrue
unnecessary|unnecessarry|unneecessary|unnecassary
Wednesday|Wedneesday|Wedensday|Wednecday
cemetery|cemeterry|cemteery|cematery
column|colimn|colmun|colemn
twelfth|twlfth|tweelfth|twilfth
""",
}

SENTENCES_1 = ["The cat is black.", "My name is Ade.", "I like rice.", "We go to school.", "Mother is at home.", "The sun is hot.",
               "I have a red bag.", "She can sing.", "Birds can fly.", "He is my brother.", "The boy ran home.", "Amina has a doll.",
               "We play in the park.", "It is a big tree.", "I see a goat."]


def get_grade1_english():
    """Grade 1: letters and sounds, rhymes, a/an, simple plurals, naming/doing words, easy opposites, sentence order."""
    b = _Bank(1, "english")
    r = b.rnd
    letters = list("abcdefghijklmnopqrstuvwxyz")
    for L, words in FIRST_LETTER.items():
        for w in words.split():
            b.add("first letter", f"Which letter does “{w}” start with?", L, _pick(r, letters, 3, avoid=(L,)))
        right = r.choice(words.split())
        others = [w for k, v in FIRST_LETTER.items() if k != L for w in v.split()]
        b.add("first letter", f"Which word starts with the letter {L.upper()}?", right, _pick(r, others, 3))
    up = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    for i in range(25):
        b.add("alphabet", f"Which letter comes after {up[i]}?", up[i + 1], _pick(r, list(up), 3, avoid=(up[i], up[i + 1])))
        b.add("alphabet", f"Which letter comes before {up[i + 1]}?", up[i], _pick(r, list(up), 3, avoid=(up[i], up[i + 1])))
    vowels, cons = list("aeiou"), list("bcdfghjklmnpqrstvwyz")
    for _ in range(12):
        v, c = r.choice(vowels), _pick(r, cons, 3)
        opts = [v] + c
        r.shuffle(opts)
        b.add("vowels", f"Which of these letters is a vowel: {', '.join(opts[:-1])} or {opts[-1]}?", v, c)
    for _ in range(8):
        c, v = r.choice(cons), _pick(r, vowels, 3)
        opts = [c] + v
        r.shuffle(opts)
        b.add("vowels", f"Which of these letters is NOT a vowel: {', '.join(opts[:-1])} or {opts[-1]}?", c, v)
    b.rows("missing letter", """
c_t — a pet that says “meow”|a|e|i|o
d_g — a pet that barks|o|a|i|u
p_n — you write with it|e|a|o|u
s_n — it shines in the sky|u|a|e|i
h_t — the opposite of cold|o|a|e|u
b_d — you sleep on it|e|a|i|o
p_g — a farm animal that says “oink”|i|a|e|o
h_n — a bird that lays eggs|e|a|i|u
b_g — you carry your books in it|a|e|i|o
c_p — you drink tea from it|u|a|e|i
m_p — you clean the floor with it|o|a|e|u
b_s — you ride it to school|u|a|e|i
r_d — the colour of blood|e|a|i|o
l_g — you walk with it|e|a|i|o
j_g — you pour water from it|u|a|e|i
w_t — not dry|e|a|i|o
f_n — it cools a hot room|a|e|i|o
n_t — a squirrel eats it|u|a|e|i
t_p — water comes out of it|a|e|i|o
b_x — you keep things in it|o|a|e|u
f_x — a wild animal with a bushy tail|o|a|e|i
c_b — a baby lion|u|a|e|i
s_x — the number after five|i|a|e|o
t_n — the number after nine|e|a|i|o
l_d — the cover of a pot|i|a|e|o
b_t — you hit a ball with it|a|e|i|o
m_g — you drink from it|u|a|e|i
r_g — it covers a floor|u|a|e|i
w_b — a spider makes it|e|a|i|o
k_d — a young child|i|a|e|o
""")
    for group in RHYMES:
        ws = group.split()
        for w in ws:
            right = r.choice([x for x in ws if x != w])
            others = [x for g in RHYMES if g != group for x in g.split()]
            b.add("rhymes", f"Which word rhymes with “{w}”?", right, _pick(r, others, 3))
    b.rows("sight words", """
I ___ a boy.|am|is|are
She ___ my sister.|is|am|are
They ___ happy.|are|is|am
We ___ at school.|are|is|am
He ___ a big dog.|has|have|are
I ___ a red ball.|have|has|is
The sun ___ hot.|is|are|am
My mother ___ kind.|is|are|am
You ___ my friend.|are|is|am
It ___ a pen.|is|are|am
The boys ___ playing.|are|is|am
Ade ___ a teacher.|is|are|am
I can ___ fast.|run|runs|running
She can ___ well.|swim|swims|swimming
Can I ___ some water?|have|has|having
___ is your name?|What|Who|Where
How ___ you?|are|is|am
I ___ to school every day.|go|goes|going
He ___ to school every day.|goes|go|going
She ___ water.|drinks|drink|drinking
We ___ rice.|eat|eats|eating
The bird can ___.|fly|flies|flying
My name ___ Ade.|is|are|am
There ___ three books on the desk.|are|is|am
There ___ a cat under the bed.|is|are|am
""")
    for w in "apple egg orange ant owl umbrella elephant onion ear ink".split():
        b.add("a or an", f"I see ___ {w}.", "an", ["a", "two"])
    for w in "ball cat dog pen book hen mango bag goat cup".split():
        b.add("a or an", f"I see ___ {w}.", "a", ["an", "two"])
    for w in "cat dog book bag pen hat cup ball bed egg goat tree car bird boy girl".split():
        b.add("plurals", f"More than one {w} is ___.", w + "s", [w, w + "es"])
    for cat, words in GROUPS.items():
        for w in words.split():
            b.add("word groups", f"What group does “{w}” belong to?", cat, _pick(r, list(GROUPS), 3, avoid=(cat,)))
    _antonyms(b, 1)
    b.rows("colours", """
What colour is grass?|green|red|black|blue
What colour is milk?|white|green|black|red
What colour is a ripe banana?|yellow|blue|black|green
What colour is a clear sky?|blue|red|black|brown
What colour is coal?|black|white|yellow|pink
What colour is a ripe tomato?|red|blue|white|black
""")
    num_words = "one two three four five six seven eight nine ten".split()
    for i, w in enumerate(num_words, 1):
        b.add("number words", f"Which word is the number {i}?", w, _pick(r, num_words, 3, avoid=(w,)))
        b.add("number words", f"How do we write “{w}” in numbers?", i, [x for x in (i + 1, i - 1, i + 2) if x > 0])
    for s in SENTENCES_1:
        w = s.rstrip(".").split()
        for _ in range(8):
            scr = w[:]
            r.shuffle(scr)
            if scr != w:
                break
        wrong = []
        for _ in range(30):
            p = w[:]
            r.shuffle(p)
            cand = " ".join(p) + "."
            if p != w and cand != s and cand not in wrong:
                wrong.append(cand)
            if len(wrong) == 3:
                break
        b.add("sentences", f"Put the words in order: {' / '.join(scr)}", s, wrong)
    nouns = "boy girl table book pen dog school mango mother chair bag river teacher goat bed".split()
    verbs = "run jump eat sing drink sit clap read write swim dance walk".split()
    adjs = "big red tall small happy".split()
    for w in nouns:
        b.add("word types", f"“{w}” is a ___ word.", "naming", ["doing", "describing"])
    for w in verbs:
        b.add("word types", f"“{w}” is a ___ word.", "doing", ["naming", "describing"])
    for w in adjs:
        b.add("word types", f"“{w}” is a ___ word.", "describing", ["naming", "doing"])
    _spelling(b, SPELL[1])
    return b.done()


def get_grade2_english():
    """Grade 2: plurals, is/are/was/were, tenses, pronouns, contractions, compound words, easy synonyms and opposites."""
    b = _Bank(2, "english")
    r = b.rnd
    _plurals(b, """
box|boxes|boxs|boxies
bus|buses|buss|busen
dish|dishes|dishs|dishies
watch|watches|watchs|watchies
fox|foxes|foxs|foxen
glass|glasses|glasss|glassies
class|classes|classs|classies
church|churches|churchs|churchies
baby|babies|babys|babyes
city|cities|citys|cityes
lady|ladies|ladys|ladyes
story|stories|storys|storyes
puppy|puppies|puppys|puppyes
fly|flies|flys|flyes
party|parties|partys|partyes
child|children|childs|childes|childrens
man|men|mans|manes|mens
woman|women|womans|womens|womanes
foot|feet|foots|feets|footes
tooth|teeth|tooths|toothes|teeths
mouse|mice|mouses|mices
goose|geese|gooses|geeses
sheep|sheep|sheeps|sheepes
fish|fish|fishs|fishies
""")
    b.rows("is or are", """
The books ___ on the table.|are|is|am
My brother ___ ten years old.|is|are|am
Yesterday I ___ at home.|was|were|is
They ___ at school yesterday.|were|was|are
She ___ a new bag.|has|have|having
The children ___ a ball.|have|has|having
We ___ playing outside now.|are|is|was
The bird ___ in the tree.|is|are|am
There ___ two goats on the farm.|are|is|am
There ___ a pen on the desk.|is|are|were
Where ___ you yesterday?|were|was|are
Where ___ my shoes?|are|is|am
My friends and I ___ happy.|are|is|am
He ___ not at home last night.|was|were|is
I ___ a headache yesterday.|had|have|has
The girls ___ singing.|are|is|am
The sun ___ shining.|is|are|am
My sister and brother ___ twins.|are|is|am
The dog ___ a bone.|has|have|having
Tola ___ eating rice now.|is|are|am
___ you ready?|Are|Is|Am
___ he your brother?|Is|Are|Am
I ___ not like beans.|do|does|is
She ___ not like beans.|does|do|is
___ you like rice?|Do|Does|Is
___ she like rice?|Does|Do|Is
""")
    for p in "old man|angry lion|easy test|empty box|orange ball|ugly duck|open door|ant|eagle|uncle|arm|island".split("|"):
        b.add("a or an", f"I saw ___ {p}.", "an", ["a", "two"])
    for p in "happy boy|big dog|tall tree|red car|funny clown|long road|small bird|hot day|new shoe|green frog".split("|"):
        b.add("a or an", f"I saw ___ {p}.", "a", ["an", "two"])
    _synonyms(b, 2)
    _antonyms(b, 2)
    b.rows("contractions", """
What is the short form of “do not”?|don't|dont|do'nt|d'ont
What is the short form of “I am”?|I'm|Im|I'am|Ia'm
What is the short form of “she is”?|she's|shes|she'is|sh'es
What is the short form of “they are”?|they're|theyre|they'are|the'yre
What is the short form of “can not”?|can't|cant|ca'nt|can'nt
What is the short form of “will not”?|won't|wont|willn't|wo'nt
What is the short form of “it is”?|it's|its|i't's|it'is
What is the short form of “we are”?|we're|were|we'are|w'ere
What is the short form of “is not”?|isn't|isnt|is'nt|isn'nt
What is the short form of “did not”?|didn't|didnt|did'nt|didn't't
What is the short form of “I will”?|I'll|Ill|I'wll|I'ill
What is the short form of “he is”?|he's|hes|he'is|h'es
What is the short form of “you are”?|you're|youre|you'are|yo'ure
What is the short form of “does not”?|doesn't|doesnt|does'nt|doesn'nt
What is the short form of “let us”?|let's|lets|let'us|le'ts
What is the short form of “are not”?|aren't|arent|are'nt|aren'nt
What is the short form of “was not”?|wasn't|wasnt|was'nt|wasn'nt
""")
    for a, c in [("sun", "flower"), ("foot", "ball"), ("rain", "bow"), ("bed", "room"), ("class", "room"), ("book", "shelf"),
                 ("tooth", "brush"), ("water", "melon"), ("butter", "fly"), ("door", "bell"), ("sea", "shell"), ("tea", "spoon"),
                 ("cup", "board"), ("hair", "cut"), ("pan", "cake"), ("snow", "man"), ("star", "fish"), ("bath", "room"),
                 ("news", "paper"), ("moon", "light"), ("play", "ground"), ("home", "work")]:
        b.add("compound words", f"Join the two words: {a} + {c}", a + c, [c + a, a + c[:-1], a[:-1] + c])
    _spelling(b, SPELL[2])
    b.rows("punctuation", """
Which mark ends this sentence? “Where is my pen__”|?|.|!
Which mark ends this sentence? “I like mangoes__”|.|?|!
Which mark ends this sentence? “Hurray, we won__”|!|.|?
Which mark ends this sentence? “What is your name__”|?|.|,
Which mark ends this sentence? “She is my friend__”|.|?|!
Which mark ends this sentence? “Ouch, that hurt__”|!|.|?
Which mark ends this sentence? “How are you today__”|?|.|!
Which mark ends this sentence? “My name is Ade__”|.|?|!
Which mark ends this sentence? “Can you swim__”|?|.|!
Which mark ends this sentence? “Birds can fly__”|.|?|!
Which mark ends this sentence? “Who is at the door__”|?|.|!
Which mark ends this sentence? “We play football on Saturday__”|.|?|!
Which mark ends this sentence? “Hooray, it is my birthday__”|!|.|?
Which mark ends this sentence? “Why is the sky blue__”|?|.|!
""")
    nouns = "teacher school mango river table goat market book friend house sister bird road shoe".split()
    verbs = "run jump eat sing drink sit clap read write swim dance walk climb kick".split()
    adjs = "big red tall small happy hot soft fast sweet new".split()
    for w in nouns:
        b.add("word types", f"“{w}” is a ___ word.", "naming", ["doing", "describing"])
    for w in verbs:
        b.add("word types", f"“{w}” is a ___ word.", "doing", ["naming", "describing"])
    for w in adjs:
        b.add("word types", f"“{w}” is a ___ word.", "describing", ["naming", "doing"])
    b.rows("tenses", """
Yesterday, she ___ to the market.|went|go|goes
Every morning, he ___ his teeth.|brushes|brushed|brushing
Last week, we ___ a film.|watched|watch|watches
Tomorrow, I ___ visit my aunt.|will|did|was
Right now, they ___ football.|are playing|played|plays
Last night, it ___ heavily.|rained|rain|rains
Yesterday, I ___ my homework.|did|do|does
Last Sunday, we ___ to the park.|went|go|goes
She ___ a story last night.|read|reads|reading
He ___ a cake yesterday.|baked|bakes|bake
Last year, I ___ eight years old.|was|am|is
My uncle ___ here next week.|will come|came|has come
The bird ___ away yesterday.|flew|flies|fly
We ___ rice for lunch yesterday.|ate|eat|eats
I ___ my friend at school yesterday.|saw|see|seen
They ___ a song last Friday.|sang|sing|sung
He ___ the ball very far yesterday.|kicked|kicks|kick
Next week, we ___ a test.|will write|wrote|writes
""")
    b.rows("pronouns", """
Ade is a boy. ___ is tall.|He|She|It
Amina is a girl. ___ is kind.|She|He|It
The dogs are barking. ___ are loud.|They|He|It
My friends and I like football. ___ play every day.|We|They|You
The book is new. ___ is on the table.|It|He|They
Tunde and Chidi are friends. ___ are in class 2.|They|We|He
I have a sister. ___ name is Bola.|Her|His|Their
Ade has a bag. ___ bag is blue.|His|Her|Their
Give the book to ___. (me)|me|I|my
She gave ___ a gift. (me)|me|I|my
This bag is ___. (it belongs to me)|mine|me|I
The ball is ___. (it belongs to you)|yours|you|yourself
Mum and Dad love ___ children.|their|them|they
Ngozi is my friend. I like ___.|her|she|hers
___ am happy today.|I|Me|My
Look at the cat. ___ is sleeping.|It|They|We
""")
    _alphabet_order(b, 25, "ant bat cow dog egg fish goat hen ink jug kite lion mango net owl pen queen rat sun tap van web yam zip".split())
    _day_month(b)
    return b.done()


def get_grade3_english():
    """Grade 3: irregular past tense, plural rules, homophones, prefixes and suffixes, comparing words, agreement."""
    b = _Bank(3, "english")
    r = b.rnd
    _plurals(b, """
leaf|leaves|leafs|leafes|leavs
knife|knives|knifs|knivs|knifees
wolf|wolves|wolfs|wolfes|wolvs
half|halves|halfs|halfes|halvs
life|lives|lifes|lifs|livs
shelf|shelves|shelfs|shelfes|shelvs
potato|potatoes|potatos|potatoies
tomato|tomatoes|tomatos|tomatoies
hero|heroes|heros|heroies
person|people|persones|peoples|persen
ox|oxen|oxes|oxs
deer|deer|deers|deeres
key|keys|keies|keyes
toy|toys|toies|toyes
day|days|daies|dayes
monkey|monkeys|monkies|monkeyes
country|countries|countrys|countryes
berry|berries|berrys|berryes
wish|wishes|wishs|wishies
bench|benches|benchs|benchies
brush|brushes|brushs|brushies
sandwich|sandwiches|sandwichs|sandwichies
""")
    for base, past, part in IRREGULAR:
        wrong = [_ed(base), part, base, _s(base)]
        b.add("past tense", f"What is the past tense of “{base}”?", past, [w for w in wrong if w != past])
    b.rows("homophones", """
I can ___ the moon tonight.|see|sea|seen
We swam in the ___.|sea|see|seas
She has ___ new books.|two|too|to
Please come ___ my house.|to|too|two
I want to go ___.|too|to|two
That is ___ house over there.|their|there|they're
Put the bag over ___.|there|their|they're
Turn ___ at the corner.|right|write|rite
I will ___ a letter.|write|right|wright
I ___ the answer.|know|no|now
She said ___ to the sweet.|no|know|now
Can you ___ the bell?|hear|here|heer
Come ___ now!|here|hear|heir
The ___ is shining today.|sun|son|sin
Her ___ is a doctor.|son|sun|sin
We ate ___ and rice.|meat|meet|mete
Nice to ___ you.|meet|meat|mete
I have a ___ of shoes.|pair|pear|pare
I ate a juicy ___.|pear|pair|pare
A ___ lives in the sea.|whale|wail|wale
The baby began to ___.|wail|whale|wale
I will ___ for you outside.|wait|weight|wate
The ___ of the bag is 5 kg.|weight|wait|wate
The ___ flew away.|bee|be|by
I want to ___ a doctor.|be|bee|by
""")
    b.rows("prefixes and suffixes", """
Add “un-” to “happy”.|unhappy|inhappy|dishappy|nonhappy
Add “un-” to “kind”.|unkind|inkind|diskind|nonkind
Add “un-” to “tidy”.|untidy|intidy|distidy|nontidy
Add “un-” to “safe”.|unsafe|insafe|dissafe|nonsafe
Add “un-” to “fair”.|unfair|infair|disfair|nonfair
Add “un-” to “well”.|unwell|inwell|diswell|nonwell
Add “un-” to “true”.|untrue|intrue|distrue|nontrue
Add “dis-” to “agree”.|disagree|unagree|inagree|misagree
Add “dis-” to “like”.|dislike|unlike|inlike|nonlike
Add “dis-” to “appear”.|disappear|unappear|inappear|nonappear
Add “dis-” to “honest”.|dishonest|unhonest|inhonest|nonhonest
Add “dis-” to “obey”.|disobey|unobey|inobey|nonobey
Add “re-” to “write”.|rewrite|unwrite|diswrite|inwrite
Add “re-” to “do”.|redo|undo|dido|ando
Add “re-” to “play”.|replay|unplay|display|inplay
Add “re-” to “fill”.|refill|unfill|disfill|infill
Add “re-” to “build”.|rebuild|unbuild|disbuild|inbuild
Add “-ful” to “help”.|helpful|helpness|helpless|helply
Add “-ful” to “care”.|careful|careness|careless|carely
Add “-ful” to “thank”.|thankful|thankness|thankless|thankly
Add “-ful” to “colour”.|colourful|colourness|colourless|colourly
Add “-ful” to “hope”.|hopeful|hopeness|hopely|hopeer
Add “-ful” to “use”.|useful|useness|usely|useer
Add “-less” to “care”.|careless|careful|careness|carely
Add “-less” to “help”.|helpless|helpful|helpness|helply
Add “-less” to “home”.|homeless|homeful|homeness|homely
Add “-less” to “fear”.|fearless|fearful|fearness|fearly
Add “-ness” to “kind”.|kindness|kindful|kindless|kindly
Add “-ness” to “dark”.|darkness|darkful|darkless|darkly
Add “-ness” to “sad”.|sadness|sadful|sadless|sadly
Add “-ness” to “soft”.|softness|softful|softless|softly
Add “-er” to “teach”.|teacher|teachness|teachful|teachly
Add “-er” to “sing”.|singer|singness|singful|singly
Add “-er” to “farm”.|farmer|farmness|farmful|farmly
Add “-ly” to “slow”.|slowly|slowness|slowful|slowless
Add “-ly” to “quick”.|quickly|quickness|quickful|quickless
Add “-ly” to “loud”.|loudly|loudness|loudful|loudless
""")
    for adj, comp, sup in ADJECTIVES:
        n1, n2 = r.sample(NAMES, 2)
        b.add("comparing", f"{n1} is ___ than {n2}. ({adj})", comp, [sup, adj, "more " + comp])
        n1, n2 = r.sample(NAMES, 2)
        b.add("comparing", f"{n1} is the ___ child in the class. ({adj})", sup, [comp, adj, "most " + sup])
    b.rows("agreement", """
My father ___ a driver.|is|are|am
The cows ___ eating grass.|are|is|am
Everyone ___ here.|is|are|were
Tola and Ade ___ friends.|are|is|am
The list ___ long.|is|are|were
She ___ to school by bus.|goes|go|going
They ___ to school by bus.|go|goes|going
The baby ___ every night.|cries|cry|crying
The babies ___ every night.|cry|cries|crying
My mother ___ delicious food.|cooks|cook|cooking
My parents ___ in Lagos.|live|lives|living
Ade ___ football every day.|plays|play|playing
The teacher ___ us a story.|tells|tell|telling
The birds ___ in the morning.|sing|sings|singing
Our dog ___ loudly.|barks|bark|barking
These books ___ new.|are|is|am
This book ___ new.|is|are|am
The bag and the shoes ___ on the bed.|are|is|was
I ___ a student.|am|is|are
The children ___ in the garden.|play|plays|playing
He ___ not like cold water.|does|do|is
They ___ not like cold water.|do|does|is
A cat ___ four legs.|has|have|having
Cats ___ four legs.|have|has|having
""")
    b.rows("prepositions", """
We have school ___ Monday.|on|in|at
The meeting is ___ 8 o'clock.|at|in|on
He was born ___ 2016.|in|on|at
School closes ___ July.|in|on|at
We sleep ___ night.|at|in|on
I was born ___ Lagos.|in|on|at
The cat hid ___ the bed.|under|between|among
The bird sat ___ the branch.|on|in|at
The book is ___ my bag.|in|on|at
She lives ___ a small house.|in|on|at
The shop opens ___ Saturday.|on|in|at
We go to church ___ Sunday.|on|in|at
The sun rises ___ the morning.|in|on|at
I will see you ___ five minutes.|in|on|at
The ball rolled ___ the hill.|down|between|among
""")
    b.rows("adverbs", """
She sings ___.|beautifully|beautiful|beauty
He ran ___.|quickly|quick|quicken
The tortoise walks ___.|slowly|slow|slowness
Please speak ___.|clearly|clear|clearness
The baby slept ___.|quietly|quiet|quietness
Walk ___ on the road.|carefully|careful|care
He answered ___.|politely|polite|politeness
""")
    b.rows("collective nouns", """
a ___ of birds|flock|pride|swarm|team
a ___ of lions|pride|flock|swarm|bunch
a ___ of bees|swarm|herd|flock|pride
a ___ of cows|herd|swarm|pride|bunch
a ___ of fish|school|herd|pride|swarm
a ___ of puppies|litter|flock|pride|swarm
a ___ of bananas|bunch|herd|flock|pride
a ___ of players|team|herd|flock|swarm
""")
    for w in ["Nigeria", "Lagos", "Abuja", "Kano", "Monday", "January", "Africa", "Friday", "Ibadan", "December", "Sunday", "Ramadan"]:
        b.add("capital letters", "Which name is written correctly?", w, [w.lower(), w[0] + w[1].upper() + w[2:]], unique=False)
    b.rows("question words", """
___ is your name?|What|Who|When
___ do you live?|Where|Who|Whose
___ is your birthday?|When|Where|Who
___ is that man?|Who|Where|When
___ old are you?|How|What|Where
___ book is this? (it belongs to someone)|Whose|Who|Where
___ is the bus coming? (the time)|When|Where|Whose
___ many sweets do you have?|How|What|Who
""")
    _syllables(b, """
dog|1
cat|1
book|1
water|2
happy|2
teacher|2
pencil|2
mother|2
banana|3
elephant|3
umbrella|3
computer|3
hospital|3
yesterday|3
beautiful|3
caterpillar|4
alligator|4
television|4
""")
    _synonyms(b, 3)
    _antonyms(b, 3)
    _spelling(b, SPELL[3])
    _reading(b, 3)
    return b.done()


def get_grade4_english():
    """Grade 4: past participles, conjunctions, prepositions, homophones, word classes, similes, possessives."""
    b = _Bank(4, "english")
    r = b.rnd
    for base, past, part in IRREGULAR:
        wrong = [past, _ed(base), base, base + "ing"]
        b.add("past participle", f"Choose the past participle of “{base}”. (She has ___.)", part, [w for w in wrong if w != part])
    for adj, comp in [("beautiful", "more beautiful"), ("careful", "more careful"), ("interesting", "more interesting"),
                      ("expensive", "more expensive"), ("difficult", "more difficult"), ("important", "more important"),
                      ("dangerous", "more dangerous"), ("comfortable", "more comfortable"), ("famous", "more famous"),
                      ("popular", "more popular")]:
        sup = "most " + adj
        b.add("comparing", f"This book is ___ than that one. ({adj})", comp, [adj + "er", sup, adj])
        b.add("comparing", f"It is the ___ story in the book. ({adj})", sup, [comp, adj + "est", adj])
    for adj, comp, sup in [("good", "better", "best"), ("bad", "worse", "worst"), ("far", "farther", "farthest")]:
        b.add("comparing", f"Ade is a ___ player than Bola. ({adj})" if adj != "far" else "Lagos is ___ than Ibadan from here. (far)",
              comp, [adj + "er", sup, "more " + adj])
        b.add("comparing", f"Chidi is the ___ player in the team. ({adj})" if adj != "far" else "Kano is the ___ town from here. (far)",
              sup, [adj + "est", comp, "most " + adj])
    b.rows("conjunctions", """
I was tired, ___ I went to bed early.|so|but|or
She is clever ___ lazy.|but|so|because
We stayed inside ___ it was raining.|because|but|so
Do you want tea ___ coffee?|or|and|but
He ran fast ___ he missed the bus.|but|so|because
I will go to the market ___ it rains.|if|and|but
Brush your teeth ___ you sleep.|before|because|but
He is poor ___ he is happy.|but|so|because
We were late ___ the bus broke down.|because|so|but
The bus broke down, ___ we were late.|so|because|but
Stay here ___ I come back.|until|because|but
Neither Ade ___ Bola came.|nor|or|and
Either you go ___ I go.|or|nor|but
___ it was raining, we played outside.|Although|Because|So
""")
    b.rows("prepositions", """
The ball rolled ___ the table.|under|between|among
She divided the sweets ___ the three girls.|among|between|beside
The shop is ___ the bank and the school.|between|among|under
He walked ___ the door and left.|through|between|against
We travel ___ bus.|by|on|with
She is good ___ maths.|at|in|on
I am interested ___ football.|in|at|on
He is afraid ___ dogs.|of|from|with
The book belongs ___ me.|to|for|at
We have lived here ___ 2018.|since|for|from
We have lived here ___ five years.|for|since|from
The film starts ___ 7 pm.|at|in|on
My birthday is ___ March.|in|on|at
The test is ___ Friday.|on|in|at
She apologised ___ being late.|for|to|at
Wait ___ me!|for|to|at
He was born ___ Kano.|in|on|at
""")
    b.rows("homophones", """
Come ___ and sit down.|here|hear|hare
Do you ___ that sound?|hear|here|hair
I ate the ___ cake.|whole|hole|hoal
There is a ___ in my sock.|hole|whole|hoal
We all want ___ in the world.|peace|piece|pease
Give me a ___ of cake.|piece|peace|pease
The ___ is sunny today.|weather|whether|wether
I don't know ___ he will come.|whether|weather|wether
A ___ lion has a mane.|male|mail|mele
I sent him a ___.|mail|male|mael
The ___ landed at the airport.|plane|plain|plan
The cloth is ___ white.|plain|plane|plan
Please do not ___ the money.|steal|steel|stele
The bridge is made of ___.|steel|steal|stele
What is your ___? (how heavy you are)|weight|wait|whate
___ for the bus here.|Wait|Weight|Whate
Which dress will you ___?|wear|where|ware
___ do you live?|Where|Wear|Ware
I ___ the answer yesterday.|knew|new|gnew
I got a ___ bag.|new|knew|gnu
I feel ___ today. (not strong)|weak|week|wik
There are seven days in a ___.|week|weak|wick
Mum bought ___ and sugar.|flour|flower|floor
She picked a red ___.|flower|flour|floor
The dog's ___ is long.|tail|tale|tell
Grandpa told us a ___.|tale|tail|tell
He ___ the race.|won|one|wan
I have ___ pen.|one|won|wan
I ___ like some water.|would|wood|wold
The table is made of ___.|wood|would|woad
I ___ some bread with my pocket money.|bought|brought|bout
Sit ___ the window.|by|buy|bye
Say ___ to your friend.|bye|buy|by
""")
    b.rows("prefixes and suffixes", """
Which prefix makes the opposite of “appear”?|dis-|un-|re-|mis-
Which prefix makes the opposite of “happy”?|un-|dis-|re-|mis-
Which prefix makes the opposite of “agree”?|dis-|un-|re-|in-
Which prefix means “again”, as in “redo”?|re-|un-|dis-|mis-
Which prefix means “wrongly”, as in “misspell”?|mis-|re-|un-|dis-
What does the suffix “-less” mean, as in “careless”?|without|full of|again|not
What does the suffix “-ful” mean, as in “helpful”?|full of|without|again|not
Add “-less” to “end”.|endless|endful|endness|endly
Add “-ful” to “pain”.|painful|painless|painness|painly
Add “-ness” to “ill”.|illness|illful|illless|illly
Add “mis-” to “spell”.|misspell|unspell|dispell|respell
Add “mis-” to “behave”.|misbehave|unbehave|disbehave|rebehave
Add “re-” to “turn”.|return|unturn|disturn|inturn
Add “un-” to “lock”.|unlock|inlock|dislock|nonlock
Add “un-” to “able”.|unable|inable|disable|nonable
Add “dis-” to “cover”.|discover|uncover|incover|nocover
""")
    _synonyms(b, 4)
    _antonyms(b, 4)
    b.rows("agreement", """
Each of the boys ___ a bag.|has|have|having
Everybody ___ happy today.|is|are|were
The news ___ good.|is|are|were
Mathematics ___ my favourite subject.|is|are|were
My friend and my teacher ___ here.|are|is|was
One of my books ___ missing.|is|are|were
Some of the rice ___ burnt.|is|are|were
Many students ___ absent.|are|is|was
There ___ some oranges in the basket.|are|is|was
Neither of the girls ___ ready.|is|are|were
A lot of children ___ playing.|are|is|was
The scissors ___ on the desk.|are|is|was
Either Ade or Bola ___ coming.|is|are|were
""")
    for name in ["Ade", "Bola", "Chidi", "Musa", "Amina", "Tunde", "Ngozi", "Kemi"]:
        b.add("apostrophes", f"This book belongs to {name}. It is ___ book.", f"{name}'s", [f"{name}s'", f"{name}s", f"{name}'"])
    for who in ["the teacher", "the boy", "my mother", "the dog", "the girl"]:
        b.add("apostrophes", f"The bag belongs to {who}. It is ___ bag.", f"{who}'s", [f"{who}s'", f"{who}s", f"{who}'"])
    _word_class(b, """
The tall boy ran quickly.|tall|adjective
The tall boy ran quickly.|boy|noun
The tall boy ran quickly.|ran|verb
The tall boy ran quickly.|quickly|adverb
My mother cooks delicious rice.|mother|noun
My mother cooks delicious rice.|cooks|verb
My mother cooks delicious rice.|delicious|adjective
The small bird sings sweetly.|small|adjective
The small bird sings sweetly.|bird|noun
The small bird sings sweetly.|sings|verb
The small bird sings sweetly.|sweetly|adverb
She quietly closed the door.|quietly|adverb
She quietly closed the door.|closed|verb
She quietly closed the door.|door|noun
The brave soldier fought bravely.|brave|adjective
The brave soldier fought bravely.|soldier|noun
The brave soldier fought bravely.|fought|verb
The brave soldier fought bravely.|bravely|adverb
They ate fresh fruit.|ate|verb
They ate fresh fruit.|fresh|adjective
They ate fresh fruit.|fruit|noun
The old man walked slowly.|old|adjective
The old man walked slowly.|man|noun
The old man walked slowly.|walked|verb
The old man walked slowly.|slowly|adverb
""")
    b.rows("sentence types", """
Which kind of sentence is “The sun is hot.”?|statement|question|command|exclamation
Which kind of sentence is “Where is the school?”?|question|statement|command|exclamation
Which kind of sentence is “Close the window.”?|command|statement|question|exclamation
Which kind of sentence is “What a lovely day!”?|exclamation|statement|question|command
Which kind of sentence is “Sit down.”?|command|statement|question|exclamation
Which kind of sentence is “Is it raining?”?|question|statement|command|exclamation
Which kind of sentence is “I love my school.”?|statement|question|command|exclamation
Which kind of sentence is “How fast he runs!”?|exclamation|statement|question|command
Which kind of sentence is “Please open your books.”?|command|statement|question|exclamation
Which kind of sentence is “Who is your teacher?”?|question|statement|command|exclamation
Which kind of sentence is “Birds can fly.”?|statement|question|command|exclamation
Which kind of sentence is “Wow, that was amazing!”?|exclamation|statement|question|command
Which kind of sentence is “Bring me my bag.”?|command|statement|question|exclamation
Which kind of sentence is “Do you like rice?”?|question|statement|command|exclamation
""")
    b.rows("similes", """
as cold as ___|ice|honey|feather|coal
as light as a ___|feather|stone|elephant|lion
as quiet as a ___|mouse|lion|drum|bell
as busy as a ___|bee|snail|stone|rock
as brave as a ___|lion|mouse|rabbit|sheep
as black as ___|coal|snow|milk|sugar
as white as ___|snow|coal|mud|ink
as sweet as ___|honey|lemon|salt|pepper
as strong as an ___|ox|ant|egg|mouse
as slow as a ___|snail|cheetah|rocket|bird
as fast as ___|lightning|a snail|a stone|a tortoise
as flat as a ___|pancake|ball|mountain|balloon
as hard as ___|rock|feather|cotton|honey
""")
    _spelling(b, SPELL[4])
    _reading(b, 4)
    return b.done()


def get_grade5_english():
    """Grade 5: perfect and passive tenses, concord, confusing words, proverbs, idioms, figures of speech, clauses."""
    b = _Bank(5, "english")
    r = b.rnd
    b.rows("tenses", """
By the time we arrived, the film ___ already started.|had|has|have
I ___ my homework before dinner yesterday.|had finished|have finished|finish
She ___ here since 2020.|has lived|lived|is living
While I ___, the phone rang.|was cooking|cooked|have cooked
I ___ him since Monday.|haven't seen|didn't see|don't see
He ___ to Lagos three times.|has been|is|was being
If it rains tomorrow, we ___ at home.|will stay|would stay|stayed
If I ___ rich, I would buy a car.|were|am|will be
She said she ___ tired.|was|will be|has been
By next year, she ___ school.|will have finished|has finished|finished
I am looking forward ___ you.|to seeing|to see|for seeing
She enjoys ___ to music.|listening|to listen|listen
He decided ___ early.|to leave|leaving|leave
I suggest ___ home now.|going|to go|goes
I wish I ___ how to swim.|knew|know|will know
The letter ___ by the teacher.|was written|wrote|has wrote
The cake ___ by my mother yesterday.|was baked|baked|bake
English ___ spoken in many countries.|is|are|were
The thief ___ by the police last night.|was caught|caught|catch
The windows ___ every Saturday.|are cleaned|clean|cleaning
""")
    b.rows("agreement", """
Every student ___ a book.|has|have|having
The number of students ___ increasing.|is|are|were
A number of students ___ absent.|are|is|was
The furniture ___ new.|is|are|were
The police ___ looking for him.|are|is|was
People ___ waiting outside.|are|is|was
Physics ___ difficult for some pupils.|is|are|were
Ten kilometres ___ a long way to walk.|is|are|were
Neither of the boys ___ my brother.|is|are|were
Both of my parents ___ teachers.|are|is|was
""")
    b.rows("confusing words", """
I need your ___ on this problem.|advice|advise|advices
Please ___ me what to do.|advise|advice|advices
Everyone ___ Ade came to the party.|except|accept|expect
Please ___ this gift.|accept|except|expect
The medicine had a good ___ on him.|effect|affect|affet
Noise can ___ your health.|affect|effect|affet
Don't ___ your keys.|lose|loose|loss
This shirt is too ___.|loose|lose|loss
The ___ of our school is very strict.|principal|principle|principel
Honesty is a good ___.|principle|principal|principel
I bought paper and pens at the ___ shop.|stationery|stationary|stationry
The bus was ___ at the bus stop.|stationary|stationery|stationry
The thief ran ___ the window.|through|threw|though
He ___ the ball to me.|threw|through|though
It is ___ cold today.|quite|quiet|quit
Please be ___ in the library.|quiet|quite|quit
Ade is taller ___ Tunde.|than|then|that
First we eat, ___ we play.|then|than|that
Can I ___ your pen?|borrow|lend|rent
Please ___ me your pen.|lend|borrow|rent
There are ___ pupils today than yesterday.|fewer|less|least
There is ___ water in the jug than before.|less|fewer|few
She sings ___.|well|good|goodly
He is a ___ singer.|good|well|goodly
___ going to be late.|We're|Were|Where
We ___ at home yesterday.|were|where|we're
The dog hurt ___ paw.|its|it's|its'
___ raining outside.|It's|Its|Its'
Is this ___ bag?|your|you're|yore
___ my best friend.|You're|Your|Yore
""")
    b.rows("proverbs", """
A stitch in time saves ___.|nine|ten|two|five
Actions speak louder than ___.|words|noise|songs|shouts
Too many cooks spoil the ___.|broth|rice|party|pot
Where there is a will, there is a ___.|way|door|road|wall
Honesty is the best ___.|policy|friend|gift|reward
Look before you ___.|leap|jump|run|sleep
Practice makes ___.|perfect|money|noise|trouble
All that glitters is not ___.|gold|silver|bright|real
Birds of a feather flock ___.|together|alone|away|home
Do not count your chickens before they ___.|hatch|grow|fly|run
Rome was not built in a ___.|day|week|year|night
Better late than ___.|never|early|sorry|ever
The early bird catches the ___.|worm|fish|rat|seed
Every cloud has a silver ___.|lining|edge|coat|road
Slow and steady wins the ___.|race|game|prize|day
Do not judge a book by its ___.|cover|title|price|size
Two heads are better than ___.|one|none|ten|zero
A rolling stone gathers no ___.|moss|dust|speed|water
Out of sight, out of ___.|mind|time|way|touch
When in Rome, do as the ___ do.|Romans|French|English|Greeks
The pen is mightier than the ___.|sword|gun|knife|stick
A friend in need is a friend ___.|indeed|always|alone|ahead
Easy come, easy ___.|go|stay|win|take
Haste makes ___.|waste|speed|time|money
""")
    b.rows("idioms", """
What does “a piece of cake” mean?|very easy|very sweet|very small|very hard
What does “under the weather” mean?|feeling ill|standing outside|very happy|lost
What does “spill the beans” mean?|tell a secret|waste food|make a mess|cook beans
What does “break the ice” mean?|start a friendly chat|crack a frozen lake|feel very cold|stop a fight
What does “hit the books” mean?|study hard|throw books|buy books|fight
What does “cost an arm and a leg” mean?|be very expensive|hurt badly|be cheap|be free
What does “once in a blue moon” mean?|very rarely|every night|very often|at midnight
What does “raining cats and dogs” mean?|raining very heavily|pets are outside|a light drizzle|it is windy
What does “let the cat out of the bag” mean?|reveal a secret|free a pet|lose a bag|tell a lie
What does “bite your tongue” mean?|stop yourself speaking|hurt your mouth|eat quickly|tell the truth
What does “hold your horses” mean?|wait and be patient|ride a horse|run fast|stop a horse
What does “the ball is in your court” mean?|it is your turn to act|play tennis|you lost|you must go
What does “burn the midnight oil” mean?|work late at night|waste oil|light a fire|sleep early
What does “cry over spilt milk” mean?|be upset about the past|spill milk|drink milk|be hungry
""")
    b.rows("figures of speech", """
Which figure of speech is “She is as brave as a lion.”?|simile|metaphor|personification
Which figure of speech is “Time is money.”?|metaphor|simile|personification
Which figure of speech is “The wind whispered through the trees.”?|personification|simile|metaphor
Which figure of speech is “He runs like the wind.”?|simile|metaphor|personification
Which figure of speech is “The classroom was a zoo.”?|metaphor|simile|personification
Which figure of speech is “The sun smiled down on us.”?|personification|metaphor|simile
Which figure of speech is “Her smile is as bright as the sun.”?|simile|metaphor|personification
Which figure of speech is “My brother is a night owl.”?|metaphor|simile|personification
Which figure of speech is “The flowers danced in the breeze.”?|personification|simile|metaphor
Which figure of speech is “The baby is like an angel.”?|simile|metaphor|personification
Which figure of speech is “The moon is a silver coin.”?|metaphor|simile|personification
Which figure of speech is “The old car coughed and died.”?|personification|metaphor|simile
""")
    b.rows("one word for many", """
a person who flies an aeroplane|pilot|driver|sailor|farmer
a doctor who treats teeth|dentist|surgeon|nurse|pharmacist
a place where books are kept|library|bakery|museum|stadium
a person who writes books|author|editor|reader|printer
a person who repairs cars|mechanic|plumber|tailor|carpenter
a person who makes bread|baker|butcher|farmer|barber
a person who cuts hair|barber|tailor|butcher|baker
a person who sews clothes|tailor|carpenter|barber|mason
a person who fixes water pipes|plumber|electrician|tailor|painter
a place where sick people are treated|hospital|market|stadium|airport
a place where aeroplanes land|airport|station|harbour|garage
a place where ships stop|harbour|airport|station|garage
a person who looks after sick people|nurse|pilot|baker|judge
a person who studies the stars|astronomer|biologist|chemist|geologist
a person who does not eat meat|vegetarian|carnivore|herbivore|pilot
an animal that eats only plants|herbivore|carnivore|omnivore|insect
an animal that eats meat|carnivore|herbivore|vegetarian|omnivore
the study of living things|biology|geography|history|chemistry
the study of the past|history|geography|biology|music
a book of words and their meanings|dictionary|atlas|diary|novel
a book of maps|atlas|dictionary|diary|novel
""")
    b.rows("clauses", """
She stayed at home ___ it was raining heavily.|because|although|unless
___ he was tired, he finished the work.|Although|Because|Unless
You will fail ___ you study.|unless|although|because
Ade is tall, ___ Bola is short.|whereas|because|unless
I will wait ___ you come.|until|unless|although
He worked hard ___ he could pass.|so that|because|although
She is not only clever ___ also kind.|but|and|or
Both Ade ___ Bola passed.|and|or|nor
Whether you like it ___ not, you must go.|or|nor|and
The boy ___ won the race is my cousin.|who|which|whom
The book ___ I read was interesting.|which|who|whom
The girl ___ bag was stolen is crying.|whose|who|which
This is the school ___ I studied.|where|which|who
""")
    b.rows("quantities", """
How ___ water is in the jug?|much|many|few
How ___ books do you have?|many|much|little
There is ___ sugar left.|little|few|many
There are ___ chairs left.|few|little|much
I have ___ money.|no|none|any
I don't have ___ brothers.|any|some|a
She gave me ___ advice.|some|a|many
We need ___ information.|more|many|a
___ of the pupils were absent. (almost all)|Most|Much|Every
He has ___ friends. (enough)|a few|a little|much
""")
    b.rows("punctuation", """
Which sentence is punctuated correctly?|Where are you going?|Where are you going.|Where are you going,
Which sentence is punctuated correctly?|What a beautiful day!|What a beautiful day?|What a beautiful day,
Which sentence is punctuated correctly?|I bought rice, beans, yam and oil.|I bought, rice beans yam and oil.|I bought rice beans, yam, and, oil.
Which sentence is punctuated correctly?|My mother's car is blue.|My mothers car is blue.|My mothers' car is blue.
Which sentence is punctuated correctly?|It's time to go.|Its time to go.|Its' time to go.
Which sentence is punctuated correctly?|Chidi, my best friend, is here.|Chidi my best friend, is here.|Chidi, my best friend is here.
Which sentence is punctuated correctly?|Yes, I can come.|Yes I, can come.|Yes, I can, come.
Which sentence is punctuated correctly?|Lagos is in Nigeria.|lagos is in nigeria.|Lagos is in nigeria.
Which sentence is punctuated correctly?|We visited Abuja, Kano and Ibadan.|We visited abuja, kano and ibadan.|We visited, Abuja Kano and Ibadan.
""", unique=False)
    _word_class(b, """
The cat sat under the table.|under|preposition
The cat sat under the table.|table|noun
The cat sat under the table.|sat|verb
Ade and Bola are friends.|and|conjunction
Ade and Bola are friends.|friends|noun
Ade and Bola are friends.|are|verb
She sings beautifully.|beautifully|adverb
She sings beautifully.|She|pronoun
She sings beautifully.|sings|verb
We waited patiently for the bus.|patiently|adverb
We waited patiently for the bus.|for|preposition
We waited patiently for the bus.|waited|verb
We waited patiently for the bus.|We|pronoun
The enormous elephant drank water.|enormous|adjective
The enormous elephant drank water.|drank|verb
The enormous elephant drank water.|elephant|noun
He was happy but tired.|but|conjunction
He was happy but tired.|happy|adjective
Honesty is important.|Honesty|noun
Honesty is important.|important|adjective
Wow! That was amazing.|Wow|interjection
Wow! That was amazing.|amazing|adjective
""", kinds=("noun", "verb", "adjective", "adverb", "pronoun", "preposition", "conjunction", "interjection"))
    _synonyms(b, 5)
    _antonyms(b, 5)
    _spelling(b, SPELL[5])
    _reading(b, 5)
    return b.done()


# Irregular verbs: base, past, past participle (used by Grade 3 past tense and Grade 4 past participle).
IRREGULAR = [tuple(x.split()) for x in """go went gone|eat ate eaten|see saw seen|run ran run|swim swam swum|write wrote written|buy bought bought|give gave given|take took taken|sing sang sung|drink drank drunk|begin began begun|draw drew drawn|fly flew flown|grow grew grown|know knew known|come came come|bring brought brought|catch caught caught|teach taught taught|sleep slept slept|speak spoke spoken|break broke broken|ride rode ridden|sit sat sat|stand stood stood|think thought thought|tell told told|win won won|make made made|do did done|have had had|get got got|keep kept kept|leave left left|lose lost lost|meet met met|pay paid paid|say said said|sell sold sold|send sent sent|wear wore worn|choose chose chosen|forget forgot forgotten|hide hid hidden|fall fell fallen|steal stole stolen|throw threw thrown|ring rang rung|blow blew blown|drive drove driven|wake woke woken|shake shook shaken|bite bit bitten|freeze froze frozen|hold held held|build built built|feel felt felt|hear heard heard|find found found""".split("|")]
# Adjective, comparative, superlative (Grade 3).
ADJECTIVES = [tuple(x.split()) for x in """tall taller tallest|short shorter shortest|big bigger biggest|small smaller smallest|fast faster fastest|slow slower slowest|long longer longest|old older oldest|young younger youngest|strong stronger strongest|hot hotter hottest|cold colder coldest|happy happier happiest|heavy heavier heaviest|easy easier easiest|funny funnier funniest|pretty prettier prettiest|thin thinner thinnest|fat fatter fattest|sad sadder saddest|large larger largest|nice nicer nicest|late later latest|good better best|bad worse worst""".split("|")]



# ---------------------------------------------------------------- reading comprehension (English, Grades 3-5)
READING = {
    3: [
        ("Tunde has a small red kite. On Saturday he took it to the field. The wind was strong, so the kite flew high above the trees.",
         [("Who owns the kite?", "Tunde", "Ade", "Mama", "The teacher"), ("What colour is the kite?", "red", "blue", "green", "yellow"),
          ("Why did the kite fly high?", "The wind was strong", "It was raining", "It was heavy", "It was night")]),
        ("Amina feeds her hens every morning. She gives them corn and clean water. In the evening the hens go into their house.",
         [("When does Amina feed the hens?", "every morning", "every night", "every week", "once a year"), ("What does she give the hens?", "corn and water", "bread and tea", "rice and meat", "sand and stones"),
          ("Where do the hens go in the evening?", "into their house", "to school", "to the river", "to the market")]),
        ("The sun was hot, so Chidi and his sister sat under a mango tree. They drank cold water and ate oranges until it was cooler.",
         [("Where did the children sit?", "under a mango tree", "in the car", "by the river", "on the roof"), ("Why did they sit there?", "The sun was hot", "It was raining", "They were lost", "They were sleepy"),
          ("What did they eat?", "oranges", "mangoes", "bread", "rice")]),
        ("Our school has a library. It has many books about animals, plants and space. Every Friday our class borrows two books to read at home.",
         [("What day does the class borrow books?", "Friday", "Monday", "Sunday", "Wednesday"), ("How many books does the class borrow?", "two", "one", "five", "ten"),
          ("Which of these is NOT a book topic in the library?", "cars", "animals", "plants", "space")]),
    ],
    4: [
        ("Mr Bello is a farmer. Before the rains he clears his land and plants maize, yam and beans. When the crops are ready he sells some at the market and keeps the rest for his family.",
         [("What does Mr Bello do before the rains?", "clears his land and plants", "sells his crops", "goes on holiday", "builds a house"), ("What happens to the crops when they are ready?", "some are sold and some kept", "all are thrown away", "all are given to the school", "none are used"),
          ("Which crop is mentioned?", "yam", "cocoa", "cotton", "rubber")]),
        ("Bees live in a hive. Worker bees collect nectar from flowers and turn it into honey. The queen bee lays the eggs. Without bees, many plants could not make fruit.",
         [("Who lays the eggs in a hive?", "the queen bee", "the worker bees", "the flowers", "the farmer"), ("What do worker bees turn nectar into?", "honey", "milk", "wax paper", "sugar cane"),
          ("Why are bees important to plants?", "They help plants make fruit", "They eat the leaves", "They give the plants water", "They cut the grass")]),
        ("Ngozi was nervous before the quiz. She took a deep breath, read each question twice and wrote her answers slowly. When the results came out, she was proud to see she had passed.",
         [("How did Ngozi feel before the quiz?", "nervous", "angry", "bored", "sleepy"), ("What did she do with each question?", "read it twice", "skipped it", "copied it", "ignored it"),
          ("What does 'proud' mean?", "pleased with what you did", "afraid of something", "very tired", "very hungry")]),
        ("The Niger is the longest river in West Africa. It starts in Guinea, flows through Mali, Niger and Nigeria, and ends in the Atlantic Ocean. Many people fish and farm along its banks.",
         [("Where does the Niger River end?", "in the Atlantic Ocean", "in Guinea", "in Mali", "in the Sahara"), ("What do people do along its banks?", "fish and farm", "mine gold", "build ships only", "ski"),
          ("In which country does the river start?", "Guinea", "Nigeria", "Niger", "Ghana")]),
    ],
    5: [
        ("When Kemi found a purse on the road, she opened it and saw some money and a school card. She did not keep the money. She took it to her teacher, who returned it to its owner the next day.",
         [("What did Kemi do with the purse?", "gave it to her teacher", "kept the money", "threw it away", "hid it"), ("What quality did Kemi show?", "honesty", "greed", "laziness", "fear"),
          ("How did the teacher know who owned the purse?", "from the school card", "from the money", "from the road", "by asking the police")]),
        ("Plastic bags are cheap and useful, but they take hundreds of years to break down. When they are thrown away, they block drains and can harm animals. Many families now use cloth bags instead.",
         [("Why are thrown-away plastic bags a problem?", "They block drains and harm animals", "They are too expensive", "They dissolve quickly", "They are very heavy"), ("What have many families started to use?", "cloth bags", "paper cups", "glass bags", "bigger plastic bags"),
          ("What is the main idea of the passage?", "Plastic bags harm the environment", "Plastic bags are the best bags", "Cloth is cheap", "Drains are useful")]),
        ("The village had no clean water until the people dug a well together. Each family gave some money or time to help. Now the children no longer walk far to fetch water, and fewer people fall sick.",
         [("How did the village get clean water?", "by digging a well together", "by buying bottled water", "by moving away", "by waiting for rain"), ("What is one good result of the well?", "fewer people fall sick", "the children skip school", "the village grows bigger", "farms disappear"),
          ("Which word best describes the villagers?", "cooperative", "selfish", "careless", "forgetful")]),
        ("Football needs teamwork. A striker may score the goal, but the goalkeeper, defenders and midfielders all play their part. A team that does not pass the ball well rarely wins, however good one player is.",
         [("What does the passage say football needs?", "teamwork", "money", "a big stadium", "loud fans"), ("Who may score the goal?", "the striker", "the goalkeeper only", "the referee", "the coach"),
          ("What can we infer about a team that does not pass well?", "It rarely wins", "It always wins", "It has no players", "It has no goalkeeper")]),
    ],
}


def _reading(b, grade):
    for passage, qs in READING[grade]:
        for q, ans, *wrong in qs:
            b.add("reading", f"“{passage}” {q}", ans, wrong)


# ---------------------------------------------------------------- BASIC SCIENCE
def get_grade1_science():
    """Grade 1 Basic Science: living things, senses and body, animals, plants, weather, health and safety."""
    b = _Bank(1, "science")
    r = b.rnd
    living = "dog goat tree bird fish ant boy hen flower cat cow girl".split()
    nonliving = "stone chair book car table bucket pen shoe ball spoon door bag".split()

    def pick_living():
        right = r.choice(living)
        wrong = _pick(r, nonliving, 3)
        opts = [right] + wrong
        r.shuffle(opts)
        return b.add("living things", f"Which of these is a living thing: {', '.join(opts[:-1])} or {opts[-1]}?", right, wrong)
    b.fill(12, pick_living)

    def pick_nonliving():
        right = r.choice(nonliving)
        wrong = _pick(r, living, 3)
        opts = [right] + wrong
        r.shuffle(opts)
        return b.add("living things", f"Which of these is NOT a living thing: {', '.join(opts[:-1])} or {opts[-1]}?", right, wrong)
    b.fill(12, pick_nonliving)
    b.rows("body and senses", """
We see with our ___.|eyes|ears|nose|hands
We hear with our ___.|ears|eyes|mouth|feet
We smell with our ___.|nose|ears|eyes|hands
We taste with our ___.|tongue|nose|ears|eyes
We feel things with our ___.|skin|eyes|ears|hair
How many senses do we have?|5|3|4|10
Which part of the body do we use to walk?|legs|arms|ears|eyes
We use our ___ to hold things.|hands|feet|ears|eyes
Which part of the body helps us to think?|brain|hand|foot|nose
We chew food with our ___.|teeth|eyes|ears|hands
""")
    b.rows("animals", """
Which animal gives us milk?|cow|dog|snake|lion
Which animal gives us eggs?|hen|goat|dog|cat
A baby dog is called a ___.|puppy|kitten|chick|calf
A baby cat is called a ___.|kitten|puppy|chick|calf
A baby cow is called a ___.|calf|puppy|kitten|chick
A baby hen is called a ___.|chick|calf|puppy|kitten
Which animal can fly?|bird|cow|goat|fish
Which animal lives in water?|fish|goat|hen|dog
Which of these is a pet?|dog|lion|elephant|crocodile
Which of these is a wild animal?|lion|goat|hen|cat
Which of these is a farm animal?|goat|lion|elephant|crocodile
Which animal has a long trunk?|elephant|lion|goat|dog
Which animal has a very long neck?|giraffe|dog|cat|goat
Which animal says “meow”?|cat|dog|cow|hen
Which animal says “moo”?|cow|goat|dog|cat
Which animal says “woof”?|dog|cat|cow|hen
Which insect makes honey?|bee|ant|fly|mosquito
Which animal carries its house on its back?|snail|cow|dog|bird
Which insect can spread malaria?|mosquito|bee|ant|butterfly
""")
    b.rows("plants", """
Which part of a plant is under the ground?|root|leaf|flower|fruit
Which part of a plant is usually green and flat?|leaf|root|stem|seed
Which part of a plant stands tall above the ground?|stem|root|seed|soil
Which part of a plant can grow into a new plant?|seed|soil|water|stone
Plants need water and ___ to grow.|sunlight|plastic|stones|toys
Which of these is a fruit?|mango|yam|rice|garri
""")
    b.rows("weather and sky", """
Which one gives us light and heat in the day?|sun|moon|stars|rain
When is it dark outside?|night|day|noon|morning
What falls from the clouds when it is raining?|water|sand|stones|leaves
Which thing keeps us dry in the rain?|umbrella|fan|sunglasses|scarf
Which season has a lot of rain in Nigeria?|rainy season|harmattan|summer|winter
Which season is dry, dusty and hazy in Nigeria?|harmattan|rainy season|summer|autumn
""")
    b.rows("health and safety", """
Which of these is safe to drink?|clean water|dirty water|muddy water|soapy water
We wash our hands with water and ___.|soap|sand|salt|oil
Which time is best to wash our hands?|before eating|while sleeping|while running|when it rains
How often should we brush our teeth?|twice a day|once a year|never|once a month
What do we use to brush our teeth?|toothbrush|comb|spoon|broom
What do we use to comb our hair?|comb|spoon|knife|plate
Which of these foods helps us to grow strong?|beans|sand|soap|salt
Which of these is a healthy drink?|water|petrol|kerosene|bleach
What should we do before crossing the road?|look both ways|close our eyes|run quickly|play
The traffic light colour that means stop is ___.|red|green|yellow|blue
The traffic light colour that means go is ___.|green|red|yellow|blue
Which of these should we never touch?|fire|book|pencil|ball
Who helps us when we are sick?|doctor|farmer|driver|baker
Who teaches us at school?|teacher|doctor|driver|farmer
Which of these is a good habit?|washing hands|telling lies|littering|fighting
""")
    b.rows("materials", """
Which of these floats on water?|wood|stone|coin|iron nail
Which of these sinks in water?|stone|leaf|cork|feather
Which of these is soft?|pillow|stone|iron|glass
Which of these is hard?|stone|cotton|sponge|pillow
Which of these is hot?|fire|ice|snow|cold water
Which of these is cold?|ice|fire|sun|boiling water
""")
    b.rows('energy and light', """
We get light and heat from the ___.|sun|moon|stone|tree
Which of these is a natural source of light?|sun|lamp|candle|torch
Which of these is made by people to give light?|lamp|sun|stars|lightning
A torch gives us ___.|light|water|food|air
Which one gives us heat?|fire|ice|cold water|snow
Food gives our body ___.|energy|noise|paint|metal
Plants need ___ from the sun to grow.|light|noise|plastic|sand
Which of these gives energy to cook food?|gas|ice|sand|chalk
We use a bulb to see in the ___.|dark|sun|day|rain
Which of these gives light at night?|candle|stone|chair|book
""")
    b.rows('water and air', """
Rain is a source of ___.|water|fire|sand|stone
Which of these is a source of water?|river|chair|road|shoe
Which water is safe to drink?|clean water|dirty water|muddy water|pond water
We should keep our drinking water ___.|clean|dirty|muddy|smelly
We cannot see air, but we can feel it when it ___.|moves|sleeps|melts|freezes
Moving air is called ___.|wind|rain|soil|fire
We breathe in ___.|air|soil|stones|sand
A kite flies high because of the ___.|wind|soil|stone|water
A balloon gets big when we fill it with ___.|air|sand|soil|stones
Living things need air, water and ___.|food|stones|plastic|paint
""")
    b.rows('soil', """
Plants grow in the ___.|soil|plastic|iron|glass
Which of these can we find in soil?|stones|televisions|beds|cars
Farmers plant crops in the ___.|soil|sky|river|roof
Worms and ants live in the ___.|soil|sky|clouds|wind
We use clay soil to make ___.|pots|shoes|books|glasses
Which of these is good for planting?|rich soil|hard stone|iron|plastic
""")
    b.rows('colours and road signs', """
What colour is a ripe banana?|yellow|blue|black|white
What colour is grass?|green|red|blue|white
What colour is the sky on a clear day?|blue|green|red|black
On a traffic light, red means ___.|stop|go|run|sleep
On a traffic light, green means ___.|go|stop|sit|sleep
On a traffic light, yellow means get ___.|ready|lost|wet|dirty
We cross the road at the ___ crossing.|zebra|lion|goat|dog
A zebra crossing has black and ___ stripes.|white|red|blue|green
Which colour tells us to stop?|red|green|blue|pink
Which colour tells us to go?|green|red|black|grey
""")
    b.rows('simple machines and technology', """
A machine helps us to do work more ___.|easily|badly|sadly|loudly
Which of these is a simple machine?|wheel|cloud|rain|soil
A see-saw is an example of a ___.|lever|wheel|bulb|book
A wheelbarrow helps us to ___.|carry loads|catch fish|cook food|write
Scissors are used to ___.|cut paper|wash plates|fry eggs|sweep
Technology helps to make our work ___.|easier|harder|sadder|louder
Which of these is an electrical gadget at home?|fan|spoon|broom|bucket
Which gadget keeps food cold?|fridge|iron|fan|radio
A radio helps us to ___.|listen to news|wash clothes|sweep|cook
We use an iron to ___ clothes.|press|wash|cut|sew
""")
    b.rows('transport and roads', """
A bus moves on the ___.|road|water|clouds|ice
A boat moves on ___.|water|road|sand|grass
An aeroplane moves through the ___.|air|soil|river|road
Which of these is land transport?|bicycle|ship|aeroplane|canoe
Which of these is water transport?|ship|bus|train|bicycle
Which of these is air transport?|helicopter|truck|boat|bicycle
Before we cross the road, we look ___.|both ways|at the sky|at our shoes|at the shops
It is safe to play on the ___.|playground|road|railway line|highway
Vehicles and people move on a ___.|road|bed|table|cup
Which of these is a safe place to cross the road?|zebra crossing|the middle of a bend|a busy junction|behind a bus
""")
    return b.done()


def get_grade2_science():
    """Grade 2 Basic Science: plant parts, animal homes and food, water, weather, health, materials, sun and Earth."""
    b = _Bank(2, "science")
    b.rows("plants", """
Which part of a plant takes in water from the soil?|roots|leaves|flowers|fruits
Which part of a plant makes food using sunlight?|leaves|roots|stem|seed
Which part of a plant carries water up to the leaves?|stem|flower|seed|fruit
A seed grows into a new ___.|plant|stone|animal|house
Which part of a plant becomes a fruit?|flower|root|stem|leaf
Which of these crops grows underground?|cassava|maize|banana|orange
Which of these plants gives us cloth?|cotton|rice|maize|beans
Which of these is a cereal?|maize|yam|mango|orange
Plants need sunlight, water, air and ___ to grow.|soil|oil|plastic|salt
""")
    b.rows("animals", """
Which animal eats grass?|cow|lion|crocodile|snake
Which animal eats meat?|lion|goat|cow|rabbit
Where does a fish live?|water|tree|nest|burrow
A bird's home is called a ___.|nest|burrow|den|hive
A bee's home is called a ___.|hive|nest|den|web
A lion's home is called a ___.|den|nest|hive|pond
A spider makes a ___.|web|nest|hive|burrow
Which animal is an insect?|ant|spider|snake|fish
How many legs does an insect have?|6|4|8|2
How many legs does a spider have?|8|6|4|10
Which animal has feathers?|bird|dog|fish|goat
Which animal has scales?|fish|cow|dog|bird
Which of these is a mammal?|cow|hen|snake|fish
Which of these animals hops?|frog|snail|snake|fish
Which animal gives us wool?|sheep|hen|dog|cat
Which insect spreads malaria?|mosquito|ant|bee|butterfly
""")
    b.rows("water and weather", """
Water that falls from the sky is called ___.|rain|sand|wind|dust
Which of these is a source of water?|river|rock|sand|tyre
Which of these is NOT safe to drink?|dirty pond water|boiled water|clean tap water|bottled water
Water can be made safer to drink by ___ it.|boiling|painting|shaking|cooling
Which of these is a use of water?|washing clothes|flying kites|making shadows|playing drums
What do we call water that is frozen?|ice|steam|rain|cloud
What do we call the hot gas that rises from boiling water?|steam|ice|rain|snow
The wind helps a ___ to fly.|kite|fish|stone|book
Which tool tells us how hot or cold it is?|thermometer|clock|ruler|scale
Which tool do we use to measure length?|ruler|clock|thermometer|scale
Which tool tells us the time?|clock|ruler|thermometer|compass
""")
    b.rows("health", """
Which food helps us to grow strong bones?|milk|sweets|soda|chewing gum
Which of these fruits gives us vitamin C?|orange|bread|rice|beans
Which of these foods gives us energy?|rice|salt|pepper|ice
Which of these builds our body?|fish|sugar|oil|salt
What do we need to rest our body and brain?|sleep|noise|sweets|sunshine
Too many sweets can damage our ___.|teeth|ears|eyes|hair
We should sleep under a ___ to avoid mosquito bites.|net|table|tree|rug
Which of these keeps our home clean?|sweeping|littering|burning plastic|spilling water
What should we do with rubbish?|put it in a bin|throw it on the road|throw it in the river|burn it near the house
Which of these can make us sick?|dirty water|clean water|fruit|rest
""")
    b.rows("materials", """
A spoon is usually made of ___.|metal|paper|cloth|sand
Which of these is made from wood?|table|window glass|plastic cup|metal pot
Which material can be bent easily?|rubber|stone|iron|glass
Which of these can you see through?|glass|wood|cardboard|brick
A magnet attracts ___.|iron|wood|paper|plastic
""")
    b.rows("earth and sky", """
The sun rises in the ___.|east|west|north|south
The sun sets in the ___.|west|east|north|south
The Earth goes round the ___.|sun|moon|stars|clouds
Which one is a star?|the sun|the moon|a cloud|a kite
""")
    b.rows('plants around us', """
Which part of a plant holds it in the soil?|root|leaf|flower|fruit
The part of a plant that makes food is the ___.|leaf|root|stone|petal
A big plant with a hard trunk is a ___.|tree|weed|flower|bean
Spinach leaves are the ___ part of a plant that we eat.|leaf|root|seed|fruit
Carrots are ___.|roots|leaves|seeds|flowers
Mango is a ___.|fruit|root|leaf|stem
We get wood from ___.|trees|grass|rivers|stones
We use cotton from plants to make ___.|clothes|plastic|iron|glass
Which of these is a plant that we eat?|yam|chair|cup|bucket
Plants give us fresh ___ to breathe.|air|sand|dust|smoke
""")
    b.rows('seeds and growing', """
A seed needs water, air and ___ to grow.|warmth|noise|metal|paper
A seed that begins to grow is said to ___.|germinate|melt|sink|burn
Which of these is a seed?|bean|stone|marble|button
Seeds grow into new ___.|plants|stones|animals|toys
Where do we plant seeds?|in soil|on a roof|in a fire|in a plate
A seedling is a ___ plant.|young|dead|old|plastic
A plant that is never watered will ___.|dry up and die|grow faster|sing|fly
Which of these is needed for plants to grow well?|sunlight|noise|smoke|plastic
""")
    b.rows('harmful substances and rest', """
Which of these is harmful if we drink it?|kerosene|water|milk|fruit juice
We should take medicine only when a doctor or ___ gives it to us.|a parent|a stranger|a friend|a child
Which of these is safe to do?|ask a parent before taking medicine|drink kerosene|taste strange powder|eat unknown berries
Cigarettes harm our ___.|lungs|shoes|hair|nails
Cigarettes, alcohol and hard drugs are ___ substances.|harmful|safe|healthy|sweet
Rest and sleep help our body to grow and get ___.|strong|weak|dirty|cold
Which of these helps our body to get strong?|enough sleep|fighting|staying hungry|playing all night
Keep bleach and kerosene ___ from small children.|away|close|near|next
""")
    b.rows('computers and IT devices', """
The screen of a computer is called the ___.|monitor|mouse|keyboard|printer
We use a ___ to type letters.|keyboard|monitor|speaker|screen
The small device we move to point on the screen is the ___.|mouse|printer|monitor|speaker
A computer is a machine that works with ___.|electricity|wind|stones|soil
Which of these is an IT device?|mobile phone|broom|bucket|mat
A ___ prints words on paper.|printer|monitor|mouse|speaker
We listen to sound from a computer through the ___.|speaker|monitor|mouse|keyboard
A tablet is also an ___ device.|IT|farm|kitchen|sports
Which is the safe way to use a computer?|keep drinks away from it|pour water on it|hit the keys hard|use it with wet hands
""")
    b.rows('soil, colours and sound', """
Sandy soil feels rough and ___.|loose|sticky|slippery|wet always
Soil that is sticky when wet is ___ soil.|clay|sandy|rocky|dry
Pots are made from ___ soil.|clay|sandy|rocky|dusty
Which colours mix to make green?|blue and yellow|red and white|black and white|red and blue
Red and yellow make ___.|orange|green|purple|brown
Red and blue make ___.|purple|orange|green|pink
The three main colours are red, blue and ___.|yellow|green|black|white
Sound is made when something shakes very quickly. This is called ___.|vibration|evaporation|erosion|rusting
A drum makes sound when we ___ it.|beat|paint|wash|freeze
Sound is a form of ___.|energy|water|soil|plant
""")
    b.rows('water uses and purification', """
Water from a stream may be dirty, so we should ___ it before drinking.|boil or filter|throw it|colour it|freeze it
Which of these makes dirty water clean?|filtering|painting|burying|shaking only
Boiling water kills ___.|germs|stones|fish|trees
Which of these is a source of water?|borehole|stove|bed|lamp
Packaged water comes in sachets and ___.|bottles|baskets|sacks|boxes
Which of these dissolves in water?|salt|sand|stone|oil
Which of these can float in the air?|feather|stone|coin|iron nail
Which of these floats on water?|cork|coin|stone|key
""")
    b.rows('pollution', """
Pollution means making our environment ___.|dirty|clean|bright|cool
Smoke from burning rubbish pollutes the ___.|air|water|moon|sun
Throwing rubbish into a river pollutes the ___.|water|moon|stars|sun
Dumping rubbish on the ground pollutes the ___.|land|sky|sun|moon
Very loud noise is called ___ pollution.|noise|air|water|land
Which is a way to stop pollution?|put rubbish in the bin|burn tyres|throw waste in the river|dump waste anywhere
Which of these can make a river dirty?|rubbish|clean sand|a fish|rainwater
Why should we not litter?|it makes the place dirty|it makes the place neat|it helps plants|it makes us rich
Pollution can make us ___.|sick|strong|taller|faster
""")
    b.rows('first aid', """
First aid is the help we give ___.|before a doctor arrives|after one year|only to animals|only at night
A first aid box contains plasters and ___.|bandages|hammers|books|shoes
We use a plaster to cover a small ___.|cut|book|table|ball
Which of these is found in a first aid box?|bandage|football|pencil|spoon
If you get a small cut, you should first ___.|wash it with clean water|rub dirt on it|ignore it|bite it
Who should you tell if a friend is badly hurt?|a teacher or an adult|nobody|a stranger|a bird
Cotton wool is used to ___ a wound.|clean|cook|write on|sweep
A first aid box should be kept where it is ___.|easy to reach|hidden away|in the river|under heavy stones
""")
    b.rows('games and athletics', """
In basketball we throw the ball into the ___.|hoop|river|bag|pit
Which sport is done in water?|swimming|volleyball|jumping|boxing
In the long jump we jump as ___ as we can.|far|high|slowly|backwards
In the high jump we jump over a ___.|bar|river|bench|wall
Before we exercise we should do ___.|warm-up exercises|nothing|fighting|a heavy meal
Before swimming we must obey the ___ rules.|safety|dancing|cooking|farming
We swim safely when an ___ is watching.|adult|stranger|dog|ant
Which of these is a ball game?|basketball|swimming|long jump|high jump
In the long jump we land in a ___.|sand pit|tarred road|concrete floor|drain
""")
    b.rows('clay and moulding', """
We can mould objects from ___.|clay|iron|wind|smoke
Before moulding, clay is mixed with a little ___.|water|oil|sand|stones
Clay pots are ___ to make them hard.|baked|frozen|painted only|washed
Which of these can be made from clay?|pot|rope|cloth|candle
After using clay, we should keep it ___ so that it does not dry out.|covered|in the sun|open|in the fire
""")
    return b.done()


def get_grade3_science():
    """Grade 3 Basic Science: living things, body organs, food classes, matter, magnets, light, soil, Earth, pollution."""
    b = _Bank(3, "science")
    b.rows("living things", """
All living things need ___ to stay alive.|food|toys|money|books
Living things grow, move, breathe and ___.|reproduce|melt|rust|break
Getting rid of waste from the body is called ___.|excretion|digestion|growth|sleeping
""")
    b.rows("human body", """
Which organ pumps blood around the body?|heart|lungs|stomach|brain
Which organs help us to breathe?|lungs|kidneys|stomach|heart
Where is food digested?|stomach|lungs|heart|brain
Which part of the body controls everything we do?|brain|heart|lungs|stomach
What do bones do for the body?|support it|digest food|pump blood|breathe air
Which organ do we use to taste?|tongue|nose|skin|eye
""")
    b.rows("food", """
Which food class gives us energy?|carbohydrates|proteins|vitamins|water
Which food class helps us grow and repair the body?|proteins|carbohydrates|fats|water
Which food class protects the body from disease?|vitamins|carbohydrates|fats|sugar
Which of these is rich in protein?|beans|garri|sugar|oil
Which of these is rich in carbohydrates?|yam|egg|fish|orange
Which of these is rich in vitamin C?|orange|bread|rice|yam
Which of these is a fat or oil?|palm oil|rice|beans|orange
Which meal is a balanced diet?|food from all the food classes|only sweets|only rice|only meat
""")
    b.rows("matter", """
Which of these is a solid?|stone|water|air|smoke
Which of these is a liquid?|water|stone|air|wood
Which of these is a gas?|air|water|rock|ice
Ice changing into water is called ___.|melting|freezing|boiling|condensation
Water changing into ice is called ___.|freezing|melting|boiling|condensation
Water changing into steam is called ___.|boiling|freezing|melting|condensation
A ___ takes the shape of its container and can flow.|liquid|solid|rock|wood
""")
    b.rows("magnets and light", """
The two ends of a magnet are called ___.|poles|sides|tips|corners
Like poles of magnets ___ each other.|repel|attract|join|melt
Unlike poles of magnets ___ each other.|attract|repel|break|burn
Which of these will a magnet pick up?|steel nail|plastic comb|wooden ruler|rubber band
Which of these is a source of light?|the sun|the moon|a mirror|a book
A shadow is formed when light is ___.|blocked|bent|made|turned off
Which material does NOT let light through?|wood|clear glass|clear plastic|air
Light travels in a ___ line.|straight|curved|zigzag|circular
""")
    b.rows("soil", """
Which type of soil is best for growing crops?|loamy soil|sandy soil|clay soil|gravel
Which soil has the biggest grains?|sandy soil|clay soil|loamy soil|silt
Which soil is sticky and holds water for a long time?|clay soil|sandy soil|gravel|rocky soil
""")
    b.rows("earth and space", """
The Earth moves around the ___.|sun|moon|stars|clouds
The Earth spins once on its axis every ___.|24 hours|1 hour|1 week|1 year
The moon moves around the ___.|Earth|sun|stars|Mars
Which planet do we live on?|Earth|Mars|Venus|Jupiter
The Earth takes about ___ to go round the sun.|a year|a day|a week|a month
Which one of these is a star?|the sun|the moon|Earth|Mars
""")
    b.rows("environment", """
Smoke from burning plastic causes ___ pollution.|air|water|noise|light
Throwing waste into rivers causes ___ pollution.|water|air|noise|light
Very loud music can cause ___ pollution.|noise|water|soil|air
Which of these helps to reduce pollution?|recycling|burning tyres|littering|dumping in rivers
""")
    b.rows("health", """
Which disease is spread by the female anopheles mosquito?|malaria|cough|measles|typhoid
Which of these helps to prevent diseases?|vaccination|littering|drinking dirty water|staying awake
Cholera is spread through ___.|dirty water|clean water|sunlight|exercise
What is the first thing to do for a small cut?|wash it with clean water|rub dirt on it|leave it|cover it with leaves
What should you do first for a small burn?|run it under cool water|rub pepper on it|put dirt on it|ignore it
""")
    b.rows("forces and machines", """
A push or a pull is called a ___.|force|light|heat|sound
The force that pulls things down to the ground is ___.|gravity|magnetism|friction|wind
Rubbing surfaces make ___, which slows things down.|friction|gravity|light|sound
Which of these is a simple machine?|lever|computer|radio|television
A seesaw is an example of a ___.|lever|pulley|wheel|screw
Sound is made by things that ___.|vibrate|shine|melt|freeze
""")
    b.rows('measurement', """
We measure length with a ___.|ruler|clock|kettle|thermometer
The unit for measuring length is the ___.|metre|kilogram|litre|second
We use a weighing scale to measure ___.|mass|length|time|heat
The unit of mass is the ___.|kilogram|metre|litre|hour
We use a clock to measure ___.|time|mass|length|heat
There are ___ minutes in one hour.|60|30|100|24
There are ___ hours in one day.|24|12|60|7
100 centimetres make one ___.|metre|kilometre|millimetre|kilogram
1000 grams make one ___.|kilogram|litre|metre|second
A tailor uses a tape measure to measure ___.|length|mass|time|heat
A stopwatch measures ___.|short periods of time|mass|length|volume
""")
    b.rows('energy and mirrors', """
The sun gives us light and ___ energy.|heat|sound|chemical|none
A ringing bell gives ___ energy.|sound|heat|light|none
A burning candle gives light and ___.|heat|sound|water|soil
A radio changes electrical energy into ___ energy.|sound|chemical|water|soil
Wind is moving air that can turn a ___.|windmill|stove|fridge|bulb
An electric bulb changes electricity into ___.|light|water|sand|food
We get energy from ___.|food|stone|plastic|iron
In a mirror, your right hand looks like your ___ hand.|left|right|third|hidden
A mirror forms an ___ of an object.|image|echo|odour|taste
Which of these shows a clear image of you?|mirror|wood|cardboard|brick
Mirrors reflect ___.|light|sound|soil|rain
""")
    b.rows('types of technology', """
Technology is the use of knowledge and tools to solve ___.|problems|riddles|clouds|colours
Using a hoe and cutlass to farm is an example of ___ technology.|traditional|digital|space|nuclear
A tractor is an example of ___ technology.|modern|stone-age|no|rock
Which of these is an example of modern technology?|computer|clay pot|grinding stone|hoe
Technology helps us to do work faster and ___.|easier|harder|slower|sadder
Mobile phones help us to ___.|communicate|dig|cook|sweep
Which of these is a use of technology in transport?|aeroplane|broom|mat|mortar
Which of these was made by people using technology?|bridge|river|mountain|rain
The wheel made it easy for people to ___ loads.|move|eat|paint|sing
""")
    b.rows('computer parts and software', """
The main box that holds the CPU is the ___.|system unit|monitor|keyboard|mouse
Parts of the computer that we can touch are called ___.|hardware|software|programs|apps
Programs that make a computer work are called ___.|software|hardware|cables|wires
Windows is an example of an ___ system.|operating|eating|growing|cooking
Which of these is hardware?|mouse|Microsoft Word|Windows|Paint
Which of these is software?|Microsoft Word|monitor|keyboard|printer
The CPU is the ___ of the computer.|brain|leg|eye|hand
Early computers were as big as a ___.|room|pencil|coin|shoe
First generation computers used vacuum ___.|tubes|screens|phones|keys
Printers are ___ devices.|output|input|storage|sports
Microsoft Word is used for ___.|typing documents|playing football|cooking|farming
""")
    b.rows('athletics and ball games', """
Track events are done on the running ___.|track|pool|pitch|pit
Which of these is a track event?|100 metres race|long jump|high jump|javelin
Which of these is a field event?|javelin|100 metres race|relay|hurdles
In a relay race, runners pass a ___.|baton|ball|rope|bat
A football team has ___ players on the pitch.|11|5|6|9
The player who stops goals is the ___.|goalkeeper|referee|coach|captain
The person who controls a football match is the ___.|referee|coach|goalkeeper|captain
Tennis is played with a ___.|racket|club|stick|rope
Only the goalkeeper may use the hands inside the ___ area.|penalty|kitchen|market|garden
A basketball team has ___ players on the court.|5|11|7|9
Before playing sports we should do ___.|warm-up exercises|nothing|a heavy meal|a long sleep
""")
    b.rows('air and wind', """
Moving air is called ___.|wind|rain|steam|smoke
Wind can turn a ___.|windmill|bulb|fridge|ruler
Strong winds can ___ houses and trees.|damage|build|paint|clean
A weather vane shows the ___ of the wind.|direction|colour|weight|sound
Wind helps ___ to fly.|kites|stones|fish|cars
A gentle wind is called a ___.|breeze|storm|flood|hurricane
A very strong wind with rain is a ___.|storm|breeze|drizzle|dew
Wet clothes dry faster on a ___ day.|windy and sunny|rainy|cold and cloudy|dark
We cannot see air, but we can ___ it when it moves.|feel|taste|paint|weigh
""")
    b.rows('water', """
Pure water has no colour, no taste and no ___.|smell|weight|shape|name
Water takes the shape of its ___.|container|colour|weight|taste
Drinking dirty water can cause ___.|cholera|growth|sleep|laughing
Which method removes solid dirt from water?|filtering|singing|folding|painting
Packaged water that is safe has a ___ number on the pack.|NAFDAC|football|bus|house
Water changes to steam when it is ___.|heated|frozen|painted|dried
Water becomes ice when it is ___.|frozen|boiled|heated|dried
Liquid water changes to gas by ___.|evaporation|freezing|melting|rusting
We use a measuring ___ to measure liquids.|cylinder|ruler|clock|bag
""")
    b.rows('plants and animals as living things', """
Living things grow, breathe, feed, move and ___.|reproduce|rust|melt|float
Plants make their own food by ___.|photosynthesis|digestion|erosion|evaporation
Cows give us ___.|milk|cotton|salt|metal
Goats eat grass, so they are ___ eaters.|plant|meat|stone|paper
Plants give us ___ for building houses.|timber|iron|plastic|glass
The skin of animals is used to make leather bags and ___.|shoes|paper|glass|salt
Living things need food, water and ___ to stay alive.|air|stones|metals|plastics
Which of these is a characteristic of animals?|they move from place to place|they make food from sunlight|they have roots|they stay in one place
""")
    b.rows('pollution and first aid', """
Pollution is the addition of harmful things into the ___.|environment|stomach|kitchen|bucket
Burning tyres causes ___ pollution.|air|noise|water|none
Oil spills pollute ___.|water|only the moon|only the stars|only the sun
A way to reduce pollution is to ___.|plant trees|burn waste|dump rubbish in drains|use more smoke
Blocked drains cause ___ when it rains.|flooding|dry weather|earthquakes|sunshine
Loud music in the street causes ___ pollution.|noise|air|land|water
A person who gives first aid is called a ___.|first aider|farmer|driver|pilot
Which of these is used to clean a wound?|antiseptic|petrol|ink|pepper
To stop a bleeding wound, we ___ it with a clean cloth.|press|rub|wash with oil|tie with wire
""")
    return b.done()


def get_grade4_science():
    """Grade 4 Basic Science: classifying animals, life cycles, photosynthesis, food chains, digestion, sound, heat, electricity."""
    b = _Bank(4, "science")
    b.rows("classifying animals", """
Animals with a backbone are called ___.|vertebrates|invertebrates|insects|plants
Animals without a backbone are called ___.|invertebrates|vertebrates|mammals|birds
Which of these is a vertebrate?|fish|ant|snail|earthworm
Which of these is an invertebrate?|butterfly|dog|frog|hen
Animals that feed their young with milk are ___.|mammals|reptiles|birds|insects
Which of these is a reptile?|lizard|frog|dog|hen
Which of these is an amphibian?|frog|lizard|fish|bird
Which class of animals has feathers?|birds|reptiles|mammals|fish
Which of these is a mammal that lives in water?|whale|shark|crocodile|tilapia
An animal that eats both plants and animals is an ___.|omnivore|herbivore|carnivore|insectivore
A cow is a ___.|herbivore|carnivore|omnivore|insect
A lion is a ___.|carnivore|herbivore|omnivore|insect
A human is an ___.|omnivore|herbivore|carnivore|insectivore
""")
    b.rows("life cycles", """
A frog starts life as an egg, then a ___.|tadpole|caterpillar|chick|puppy
A butterfly starts life as an egg, then a ___.|caterpillar|tadpole|chick|puppy
The stage between a caterpillar and a butterfly is the ___.|pupa|egg|tadpole|seed
""")
    b.rows("plants", """
Plants make food using sunlight in a process called ___.|photosynthesis|digestion|respiration|germination
Plants take in ___ from the air to make food.|carbon dioxide|oxygen|smoke|dust
Plants give out ___ during photosynthesis.|oxygen|carbon dioxide|smoke|steam
The green substance in leaves is called ___.|chlorophyll|protein|starch|iron
The process by which a seed starts to grow is ___.|germination|photosynthesis|pollination|digestion
A seed needs water, air and ___ to germinate.|warmth|noise|salt|sand
Pollen can be carried from flower to flower by insects or ___.|wind|stones|moonlight|mud
""")
    b.rows("food chains", """
In a food chain, plants are called ___.|producers|consumers|decomposers|predators
Animals that eat plants or other animals are ___.|consumers|producers|decomposers|plants
Which of these break down dead plants and animals?|decomposers|producers|herbivores|carnivores
In “grass → grasshopper → frog → snake”, which is the producer?|grass|grasshopper|frog|snake
In “grass → rabbit → fox”, the fox is a ___.|carnivore|herbivore|producer|decomposer
The main source of energy in most food chains is the ___.|sun|moon|soil|wind
""")
    b.rows("digestion", """
Which teeth are used for cutting food?|incisors|molars|premolars|wisdom teeth
Which teeth are used for grinding food?|molars|incisors|canines|none of them
Food passes from the mouth through the ___ to the stomach.|oesophagus|windpipe|intestine|lungs
Where is most digested food absorbed into the blood?|small intestine|stomach|mouth|lungs
Which organ holds undigested waste before it leaves the body?|large intestine|heart|lungs|brain
""")
    b.rows("sound and heat", """
Sound is produced by ___.|vibrations|light|magnets|shadows
Sound travels fastest through a ___.|solid|liquid|gas|vacuum
Sound cannot travel through ___.|a vacuum|water|wood|air
Heat moves from a hotter object to a ___ one.|cooler|hotter|bigger|heavier
Which of these is a good conductor of heat?|metal spoon|wooden spoon|plastic cup|rubber glove
A thermometer measures ___.|temperature|time|length|weight
Temperature is measured in ___.|degrees Celsius|kilograms|metres|litres
""")
    b.rows("electricity", """
A path along which electricity flows is called a ___.|circuit|magnet|shadow|battery
Which of these is a source of electricity?|battery|stone|rubber band|paper
Which of these conducts electricity?|copper wire|plastic|wood|rubber
Which of these is an insulator?|rubber|iron|copper|aluminium
A switch is used to ___ a circuit.|open or close|paint|stretch|wash
Which of these should we never touch with wet hands?|electric socket|book|spoon|pillow
Which of these is a renewable energy source?|solar|coal|petrol|diesel
""")
    b.rows("water and air", """
Water turning into vapour when heated is called ___.|evaporation|condensation|precipitation|freezing
Water vapour turning into tiny drops to form clouds is ___.|condensation|evaporation|melting|freezing
Rain, snow and hail are forms of ___.|precipitation|evaporation|condensation|pollution
Which gas do we breathe in to stay alive?|oxygen|carbon dioxide|nitrogen|hydrogen
Most of the air around us is ___.|nitrogen|oxygen|carbon dioxide|hydrogen
Which type of rock forms from cooled lava?|igneous|sedimentary|metamorphic|clay
""")
    b.rows("mixtures", """
Separating sand from water using filter paper is called ___.|filtration|evaporation|magnetism|freezing
Getting salt from salty water by heating is called ___.|evaporation|filtration|sieving|magnetism
Which method separates iron nails from sand?|using a magnet|filtration|evaporation|boiling
Which of these is a mixture?|salt and sand|pure water|a copper coin|gold
When sugar dissolves in water, the water is the ___.|solvent|solute|solid|crystal
""")
    b.rows("space", """
The planet closest to the Sun is ___.|Mercury|Venus|Earth|Mars
Which planet is called the Red Planet?|Mars|Venus|Jupiter|Saturn
The biggest planet in our solar system is ___.|Jupiter|Saturn|Earth|Mars
How many planets are in our solar system?|8|7|9|10
Which planet has big rings around it?|Saturn|Mars|Earth|Mercury
The Moon shines because it reflects light from the ___.|Sun|stars|Earth|clouds
""")
    b.rows("health", """
Typhoid is caught by eating or drinking ___.|contaminated food or water|too much sugar|cold air|sunlight
""")
    b.rows('changes', """
Melting ice is a ___ change.|temporary|permanent|harmful|hidden
Burning wood is a ___ change.|permanent|temporary|reversible|small
A change that cannot be reversed is called a ___ change.|permanent|temporary|cold|simple
Which of these is a permanent change?|cooking an egg|melting ice|stretching rubber|freezing water
Which of these is a temporary change?|freezing water|burning paper|baking bread|rusting iron
The falling of leaves in the dry season is a change in ___.|plants|animals|rocks|water
A plant produces flowers before it produces ___.|fruits|roots|stones|soil
A young frog is called a ___.|tadpole|puppy|chick|calf
The young of a butterfly is called a ___.|caterpillar|tadpole|chick|calf
A young cow is called a ___.|calf|kid|lamb|chick
A young goat is called a ___.|kid|lamb|calf|foal
""")
    b.rows('weather', """
Which of these is a type of weather?|rainy|loamy|sandy|stony
A thermometer measures ___.|temperature|rainfall|wind speed|time
A rain gauge measures ___.|rainfall|temperature|wind|time
A wind vane shows the ___ of the wind.|direction|rainfall|temperature|time
Which instrument measures air pressure?|barometer|thermometer|rain gauge|wind vane
A cloud with raindrops on a weather chart means ___ weather.|rainy|sunny|windy|snowy
A sun symbol on a weather chart means ___ weather.|sunny|rainy|cloudy|windy
Nigeria has two main seasons: the rainy season and the ___ season.|dry|snowy|frozen|icy
The harmattan is a ___ wind.|dry and dusty|wet and warm|snowy|salty
Weather records help us to ___ our activities.|plan|forget|break|hide
""")
    b.rows('road safety and accidents', """
An accident is an event that happens ___.|suddenly and unexpectedly|on purpose|slowly|only at night
A common cause of road accidents is ___.|overspeeding|walking|sleeping at home|reading
Using a phone while driving can cause an ___.|accident|exam|rainbow|election
Road safety officers in Nigeria belong to the ___.|FRSC|WAEC|NNPC|NEPA
Pedestrians should cross the road at a ___.|zebra crossing|bend in the road|top of a hill|busy junction
Car passengers should always fasten their ___.|seat belts|shoes|bags|hats
A motorcyclist should wear a ___.|crash helmet|cap|scarf|slippers
Which traffic light tells drivers to stop?|red|green|blue|white
Ignoring road signs can lead to ___.|accidents|good health|rain|sleep
Overloading a vehicle is ___.|dangerous|safe|good|cheap
""")
    b.rows('computers and ICT', """
ICT means Information and ___ Technology.|Communication|Cooking|Colour|Calculation
Which of these is an ICT gadget?|mobile phone|hoe|broom|stool
Starting a computer is called ___.|booting|baking|bouncing|boiling
Starting a computer that is switched off is a ___ boot.|cold|warm|hot|dry
Raw facts and figures are called ___.|data|software|hardware|power
Data that has been processed and is meaningful is called ___.|information|noise|dust|waste
A computer works in three steps: input, process and ___.|output|outing|inning|outside
Which gadget can we use to watch videos on the internet?|smartphone|stove|bucket|mat
Hardware is the part of the computer that we can ___.|touch|forget|eat|smell
Which of these is an example of software?|Microsoft Word|monitor|mouse|CPU
""")
    b.rows('water cycle', """
Water changing from liquid to vapour is called ___.|evaporation|condensation|freezing|melting
Water vapour turning into tiny drops of water is called ___.|condensation|evaporation|melting|erosion
Clouds are formed by ___.|condensation|erosion|digestion|photosynthesis
Rain falling from clouds is called ___.|precipitation|evaporation|condensation|erosion
The heat that causes evaporation comes from the ___.|sun|moon|stars|wind
When water freezes it changes to ___.|ice|steam|oil|smoke
The sun heats water in rivers and seas and it changes into ___.|water vapour|ice|soil|oil
The never-ending movement of water between earth and sky is the ___ cycle.|water|rock|plant|food
The unit for measuring liquid volume is the ___.|litre|kilogram|metre|second
""")
    b.rows('vehicles and energy sources', """
A vehicle is a machine used to carry people and ___.|goods|stones only|air|rain
Which of these is a land vehicle?|lorry|ship|aeroplane|canoe
A ship is a ___ vehicle.|water|land|air|rail
Most cars use petrol or ___ as fuel.|diesel|water|sand|sugar
The part that makes a vehicle move is the ___.|engine|seat|window|mirror
Which of these is a renewable source of energy?|the sun|petrol|coal|diesel
Solar panels change sunlight into ___.|electricity|rain|oil|wind
A wind turbine uses moving air to produce ___.|electricity|petrol|coal|water
The Kainji Dam uses flowing ___ to produce electricity.|water|wind|sunlight|coal
Petrol and diesel come from ___.|crude oil|rivers|clouds|rocks only
Energy is the ability to do ___.|work|nothing|sleep|laugh
""")
    b.rows('first aid and body care', """
A thermometer in a first aid box measures body ___.|temperature|mass|length|time
Teeth are used for biting and ___.|chewing|smelling|hearing|seeing
The tongue helps us to taste and ___.|speak|see|hear|smell
We should brush our teeth at least ___ a day.|twice|never|ten times|once a week
Sugary foods can cause tooth ___.|decay|growth|colour|music
Which of these keeps teeth healthy?|brushing and avoiding too many sweets|eating sweets all day|never brushing|biting hard stones
Gloves in a first aid box protect the helper's ___ from germs.|hands|shoes|hair|bag
Which of these is a locomotor movement?|running|standing still|sitting|stretching
Which of these is a non-locomotor movement?|bending|running|hopping|skipping
""")
    b.rows('races and ball games', """
A 5000 metres race is a ___ distance race.|long|short|middle|jump
A 100 metres race is a ___ race.|sprint|marathon|middle|long
A marathon is about ___ kilometres long.|42|10|5|100
In volleyball players hit the ball over a ___.|net|wall|river|pit
A volleyball team has ___ players on the court.|6|5|11|7
Dribbling in basketball means ___ the ball.|bouncing|kicking|hiding|eating
A basketball team has ___ players on the court.|5|6|11|7
Drinking water after a race helps to replace lost ___.|water|shoes|sound|colour
In a long race, runners should pace themselves to save ___.|energy|shoes|colour|noise
""")
    b.rows('measuring and shapes', """
We measure liquids with a ___.|measuring cylinder|ruler|scale|clock
1000 millilitres make one ___.|litre|metre|kilogram|gram
A square has ___ equal sides.|4|3|5|2
A triangle has ___ sides.|3|4|5|6
A circle can be drawn using a pair of ___.|compasses|scissors|tongs|pliers
A tool for cutting paper shapes is ___.|scissors|ruler|pencil|eraser
The opposite sides of a rectangle are ___.|equal|different|curved|missing
A tool for drawing straight lines is a ___.|ruler|compass|scissors|eraser
Cutting tools should be used ___.|carefully|carelessly|while running|while playing
""")
    return b.done()


def get_grade5_science():
    """Grade 5 Basic Science and Technology: cells, body systems, flowers, ecosystems, matter, energy, space, computers, nutrition."""
    b = _Bank(5, "science")
    b.rows("cells and body", """
The basic unit of life is the ___.|cell|tissue|organ|atom
Which part of the cell controls its activities?|nucleus|cell wall|chloroplast|cytoplasm
Which part is found in plant cells but not animal cells?|cell wall|nucleus|cell membrane|cytoplasm
Where does photosynthesis take place in a plant cell?|chloroplast|nucleus|cell wall|cytoplasm
Which blood cells carry oxygen?|red blood cells|white blood cells|platelets|plasma
Which blood cells fight germs?|white blood cells|red blood cells|platelets|plasma
Blood vessels that carry blood away from the heart are ___.|arteries|veins|nerves|bones
The organs that clean the blood and make urine are the ___.|kidneys|lungs|liver|heart
The organ that produces bile is the ___.|liver|kidney|stomach|heart
The gas our body gives out as waste when we breathe is ___.|carbon dioxide|oxygen|nitrogen|hydrogen
The nervous system is controlled by the ___.|brain|heart|stomach|lungs
""")
    b.rows("plants and flowers", """
The male part of a flower is the ___.|stamen|pistil|petal|sepal
The female part of a flower is the ___.|pistil|stamen|petal|sepal
Pollen is made in the ___.|anther|ovary|petal|root
The movement of pollen to the stigma is called ___.|pollination|germination|photosynthesis|evaporation
Seeds can be spread by wind, water and ___.|animals|magnets|mirrors|shadows
Which plant part takes in water and minerals from the soil?|root|leaf|flower|fruit
""")
    b.rows("ecosystems", """
A community of living things and their surroundings is an ___.|ecosystem|organ|atom|engine
A camel's hump stores ___.|fat|water|sand|air
Fish breathe using ___.|gills|lungs|wings|hands
Animals sleeping through the cold season is called ___.|hibernation|migration|adaptation|germination
Birds flying to warmer places for the season is called ___.|migration|hibernation|adaptation|evaporation
A feature that helps an animal survive in its habitat is an ___.|adaptation|accident|illness|enemy
Cutting down trees without replacing them is ___.|deforestation|afforestation|irrigation|erosion
Planting trees where there were none is ___.|afforestation|deforestation|erosion|pollution
Washing away of topsoil by water or wind is ___.|erosion|pollution|evaporation|germination
Burning fossil fuels increases ___ in the air, which warms the Earth.|carbon dioxide|oxygen|nitrogen|helium
Using resources wisely to protect the environment is called ___.|conservation|pollution|erosion|deforestation
""")
    b.rows("matter and change", """
A change that can be reversed, like melting ice, is a ___ change.|physical|chemical|permanent|nuclear
Burning wood is a ___ change.|chemical|physical|reversible|temporary
Rusting of iron is a ___ change.|chemical|physical|reversible|temporary
Which of these is a chemical change?|cooking an egg|melting ice|cutting paper|dissolving sugar
Which of these is a physical change?|melting ice|burning paper|rusting iron|cooking an egg
Lemon juice is an example of an ___.|acid|alkali|salt|metal
Soap solution is an ___.|alkali|acid|metal|gas
Which of these is an acid?|vinegar|soap|baking soda|toothpaste
Litmus paper is used to test for ___.|acids and bases|heat|sound|light
Which of these is a pure substance?|distilled water|sea water|air|soil
Water is made of hydrogen and ___.|oxygen|nitrogen|carbon|iron
The chemical formula of water is ___.|H2O|CO2|O2|NaCl
Common salt is called ___.|sodium chloride|calcium|iron oxide|carbon dioxide
""")
    b.rows("forces and energy", """
The unit of force is the ___.|newton|metre|kilogram|second
Which force slows down a car's tyres on the road?|friction|gravity|magnetism|light
A lever has a fulcrum, a load and an ___.|effort|battery|mirror|switch
A wheelbarrow is an example of a ___.|lever|pulley|screw|wedge
Which energy change happens in an electric bulb?|electrical to light and heat|light to sound|heat to sound|sound to electrical
Energy stored in food is ___ energy.|chemical|sound|nuclear|magnetic
A moving car has ___ energy.|kinetic|potential|chemical|sound
Energy cannot be created or ___.|destroyed|stored|measured|heated
Which of these is a renewable energy source?|wind|coal|petrol|natural gas
A device used to measure electric current is an ___.|ammeter|thermometer|barometer|speedometer
Which instrument measures air pressure?|barometer|thermometer|ammeter|ruler
Which instrument is used to see very small things?|microscope|telescope|periscope|stethoscope
Which instrument is used to see faraway stars?|telescope|microscope|stethoscope|thermometer
""")
    b.rows("earth and space", """
The layers of the Earth are the crust, the mantle and the ___.|core|water|cloud|sand
The Earth's seasons are caused by the tilt of its ___.|axis|moon|shadow|clouds
An eclipse of the sun happens when the ___ comes between the Sun and Earth.|Moon|Mars|Venus|cloud
The force that keeps planets going round the Sun is ___.|gravity|friction|magnetism|sound
The Sun is a ___.|star|planet|moon|comet
The Earth's natural satellite is the ___.|Moon|Sun|Mars|star
The study of stars and planets is called ___.|astronomy|biology|geology|botany
Rocks formed from layers of sand and mud are ___ rocks.|sedimentary|igneous|metamorphic|volcanic
""")
    b.rows("computers", """
Which part of the computer is like its brain?|CPU|monitor|mouse|speaker
Which device is used to type?|keyboard|monitor|printer|speaker
Which device prints on paper?|printer|monitor|mouse|speaker
Which device shows pictures and words on a computer?|monitor|keyboard|mouse|printer
The parts of a computer that you can touch are called ___.|hardware|software|apps|files
Programs that run on a computer are called ___.|software|hardware|cables|screens
Which of these is an input device?|keyboard|printer|monitor|speaker
Which of these is an output device?|monitor|keyboard|mouse|scanner
""")
    b.rows("nutrition and health", """
A balanced diet needs proteins, carbohydrates, fats, vitamins, minerals, water and ___.|roughage|sugar|soda|salt only
Lack of vitamin C causes ___.|scurvy|rickets|malaria|cholera
Lack of protein in children causes ___.|kwashiorkor|scurvy|rickets|malaria
Lack of vitamin D or calcium can cause ___.|rickets|scurvy|anaemia|goitre
Lack of iron in the blood causes ___.|anaemia|rickets|scurvy|goitre
Which of these diseases can spread from person to person?|malaria|rickets|kwashiorkor|scurvy
""")
    b.rows('programming language', """
A set of instructions that tells a computer what to do is a ___.|program|poem|picture|puzzle
The person who writes computer programs is a ___.|programmer|pilot|painter|plumber
Which of these is a programming language?|Python|Facebook|Google Chrome|Windows
Scratch is a programming language that uses coloured ___.|blocks|pencils|stones|books
A step-by-step plan for solving a problem is an ___.|algorithm|alphabet|antenna|album
A diagram that shows the steps of a process is a ___.|flowchart|calendar|timetable|map
A mistake in a program is called a ___.|bug|bee|worm|bat
Finding and fixing mistakes in a program is called ___.|debugging|baking|booting|browsing
Which of these is a programming language?|Java|Jupiter|Juice|Joint
The language that a computer understands is made of 0 and 1 and is called ___ code.|binary|colour|secret|picture
HTML is used to build ___.|web pages|houses|roads|cars
A program works only if its instructions are in the correct ___.|order|colour|size|price
""")
    b.rows('creativity', """
Creativity is the ability to think of new ___.|ideas|rules|problems|stones
Making a toy car from waste bottles shows ___.|creativity|laziness|pollution|fear
Which of these is a creative activity?|drawing and painting|sleeping|shouting|complaining
Using old things to make new useful things is called ___.|recycling|erosion|pollution|melting
Which of these helps us to be creative?|trying new ideas|giving up|fear of mistakes|copying always
Weaving baskets, pottery and beadwork are examples of ___.|crafts|sports|diseases|machines
An artist uses a ___ to paint.|brush|hammer|ruler|bucket
A person who designs and builds new things is an ___.|inventor|spectator|visitor|passenger
Adire cloth dyeing is an example of Nigerian ___.|creative art|sports|bad habit|machine
Which of these shows an original idea?|inventing a new game|copying a friend's work exactly|breaking a toy|doing nothing
Mixing colours to get new ones is part of ___.|art|football|farming|mining
""")
    b.rows('rhythmic activities', """
Rhythm is a regular ___ in music or movement.|beat|colour|taste|smell
Which of these is a rhythmic activity?|dancing|sleeping|reading silently|sitting still
Skipping with a rope is a ___ activity.|rhythmic|silent|slow|dangerous
The dundun, or talking drum, is popular among the ___ people.|Yoruba|Maasai|Inuit|Zulu
Clapping in time with a song shows a sense of ___.|rhythm|colour|smell|taste
Atilogwu is a lively dance of the ___ people.|Igbo|Yoruba|Hausa|Tiv
Swange is a dance of the ___ people.|Tiv|Igbo|Yoruba|Efik
Aerobics, gymnastics and dance are examples of ___.|rhythmic activities|ball games|field events|swimming strokes
Before rhythmic activities we should do a ___.|warm-up|heavy meal|fight|long sleep
A steady beat in music is also called the ___.|pulse|pot|pit|path
Skipping a rope improves ___ and heart health.|coordination|eyesight|hair|nails
""")
    b.rows('erosion', """
Erosion is the wearing away and carrying away of ___ by water, wind or ice.|soil|plastic|metal|glass
Which of these causes soil erosion?|heavy rainfall|laughing|singing|drinking water
Which of these can prevent erosion?|planting trees and grass|cutting down trees|bush burning|overgrazing
Removing plants from the land makes erosion ___.|worse|better|slower|impossible
Large channels cut into the land by running water are called ___.|gullies|ponds|hills|roads
Wind erosion is common in ___ areas.|dry|swampy|rainforest|wet
Making steps on hillsides, called terracing, helps to ___ erosion.|reduce|increase|cause|hide
Which of these is a human cause of erosion?|deforestation|rain|wind|sunshine
Bare soil is easily eroded because it has no ___ to hold it.|plant roots|rain|sun|wind
Erosion can destroy farmlands and ___.|roads|rainfall|sunlight|stars
Building drainage channels helps to ___ erosion.|control|start|increase|hide
South-eastern Nigeria is known for serious gully ___.|erosion|volcanoes|snowfall|earthquakes
""")
    b.rows('pollution', """
Pollution is the presence of harmful substances in the ___.|environment|school bag|mouth|book
Smoke from vehicles and factories causes ___ pollution.|air|land|water|noise
Dumping refuse on the roadside causes ___ pollution.|land|air|noise|sound
Oil spills in rivers and seas cause ___ pollution.|water|noise|light|heat
Loud generators and car horns cause ___ pollution.|noise|land|water|soil
Acid rain is caused by polluted ___.|air|soil|stones|food
Too much carbon dioxide in the air causes global ___.|warming|cooling|freezing|growing
Which of these reduces pollution?|recycling waste|burning plastics|dumping waste in drains|using more petrol
Plastic bags that are thrown away can block drains and cause ___.|floods|sunshine|rainbows|snow
Polluted water can spread ___.|cholera and typhoid|stronger bones|good hearing|better sight
Which of these is a type of pollution?|noise|sweet|colourful|friendly
Burning rubbish and smoking are examples of ___ pollution.|air|water|noise|light
""")
    b.rows('internet', """
The Internet is a worldwide network of connected ___.|computers|roads|rivers|markets
A program for browsing websites is called a ___.|web browser|word processor|calculator|painter
Which of these is a web browser?|Google Chrome|Microsoft Word|Windows|Paint
An electronic message sent over the internet is an ___.|email|envelope|egg|empire
The address of a website is called a ___.|URL|SUV|ATM|TV
A search engine helps us to ___ information online.|find|burn|wash|cook
Which of these is a search engine?|Google|Microsoft Excel|Paint|Notepad
WWW stands for World Wide ___.|Web|Water|Wind|Way
We should never share our ___ with strangers online.|password|favourite colour|shoe size|class
Which of these is a safe online habit?|telling a parent if something upsets you|sharing your password|meeting online strangers alone|opening unknown links
Wi-Fi and mobile data are ways to ___ to the internet.|connect|burn|dig|weigh
Cyberbullying means ___ others online.|harassing|helping|teaching|praising
""")
    b.rows('file extensions', """
A file extension is the group of letters after the ___ in a file name.|dot|comma|bracket|slash
The extension .docx is used for ___ files.|Microsoft Word|pictures|music|videos
A file ending with .jpg is a ___.|picture|song|video|spreadsheet
A file ending with .mp3 is an ___ file.|audio|image|text|zip
A file ending with .mp4 is a ___ file.|video|audio|Word|zip
PDF stands for Portable ___ Format.|Document|Drawing|Digital|Data
The extension .xlsx belongs to a ___ file.|spreadsheet|picture|video|song
The extension .pptx belongs to a ___.|presentation|photograph|song|game
The extension .txt is for a ___ file.|plain text|picture|video|music
The extension .exe is for a ___ that can run.|program|picture|song|letter
Files ending with .zip are ___ files.|compressed|printed|painted|frozen
Which extension is for pictures?|.png|.mp3|.docx|.xlsx
Which extension is for music?|.mp3|.jpg|.pptx|.txt
""")
    b.rows('athletics field events', """
The javelin is a ___ that is thrown.|spear|ball|rope|bat
Which of these is a field event?|shot put|100 metres race|relay|hurdles
The discus is shaped like a flat ___.|disc|spear|ball|rod
In the shot put, athletes ___ a heavy metal ball.|push|kick|roll|bounce
The triple jump has the hop, the step and the ___.|jump|skip|throw|run
In the pole vault, athletes use a long ___.|pole|rope|bat|net
Which event uses a landing sand pit?|long jump|discus|javelin|shot put
Which of these is a throwing event?|discus|long jump|high jump|triple jump
Which of these is a jumping event?|high jump|discus|javelin|shot put
In the high jump, athletes are judged by the ___ they clear.|height|colour|noise|speed
Chioma Ajunwa won Nigeria's first individual Olympic gold in the ___ in 1996.|long jump|high jump|triple jump|pole vault
""")
    b.rows('ball games', """
Which game is played over a high net by teams of six?|volleyball|football|cricket|hockey
In football, only the ___ may handle the ball inside the penalty area.|goalkeeper|referee|captain|coach
A football team has ___ players on the pitch.|11|9|15|7
Table tennis is also called ___.|ping-pong|squash|polo|golf
In cricket, the player who hits the ball is the ___.|batsman|goalkeeper|referee|umpire
A game played with a racket and a shuttlecock is ___.|badminton|football|handball|polo
In handball, players throw the ball with their ___.|hands|feet|heads|elbows only
The official who controls a match is the ___.|referee|coach|manager|fan
Which of these is NOT a ball game?|long jump|football|volleyball|tennis
Sportsmanship means ___.|playing fairly and respecting others|cheating|fighting|boasting
In tennis, points are won by hitting the ball over the ___.|net|river|pit|fence
""")
    b.rows('flowering plants', """
The part of a flower that attracts insects is the ___.|petal|root|stem|seed
The ___ protects the flower bud.|sepal|petal|stamen|stigma
A flower develops into a ___ after fertilisation.|fruit|root|leaf|stem
The ovary becomes the ___.|fruit|petal|stem|leaf
Ovules become ___.|seeds|roots|fruit|petals
The sticky top of the pistil is the ___.|stigma|anther|petal|sepal
Which of these is a flowering plant?|hibiscus|moss|fern|mushroom
The stem carries water up from the ___.|roots|petals|anthers|stigma
Flowers produce seeds for ___.|reproduction|erosion|pollution|evaporation
Seeds are protected inside the ___.|fruit|root|petal|sepal
Bright colours and sweet scent attract ___ to flowers.|insects|stones|rain|fish
""")
    b.rows('pollination', """
Pollination is the transfer of pollen from the anther to the ___.|stigma|root|petal|stem
Which of these is a pollinating agent?|bee|iron|plastic|soil
Pollen carried to a flower of a different plant of the same kind is ___ pollination.|cross|self|false|dry
Pollen transferred within the same flower is ___ pollination.|self|cross|wind|insect
Flowers pollinated by wind usually have ___ petals.|small and dull|large and bright|sweet-scented|nectar-filled
Insects visit flowers to collect ___.|nectar|stones|water|soil
Maize and grasses are mostly pollinated by ___.|wind|bees|birds|bats
After pollination, the next stage is ___.|fertilisation|germination|erosion|evaporation
Fertilisation happens when the male cell joins the ___.|ovule|petal|sepal|stem
Wind-pollinated flowers produce large amounts of light ___.|pollen|petals|nectar|fruit
Seeds can be dispersed by wind, water, animals and ___.|exploding pods|painting|singing|cooking
Without pollinators like bees, many crops would produce less ___.|fruit|rain|wind|sunlight
""")
    return b.done()


# ---------------------------------------------------------------- entry points
def get_questions(grade, subject):
    """All questions for one grade and subject ('english', 'math' or 'science')."""
    if grade not in GRADES or subject not in SUBJECTS:
        raise ValueError(f"No question bank for grade {grade!r}, subject {subject!r}")
    return globals()[f"get_grade{grade}_{subject}"]()


def get_all_questions():
    return [q for g in GRADES for s in SUBJECTS for q in get_questions(g, s)]


if __name__ == "__main__":
    for s in SUBJECTS:
        print(s, {g: len(get_questions(g, s)) for g in GRADES})
