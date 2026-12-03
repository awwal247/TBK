"""Exports the grade-based English and Math question bank (question_bank.py) to data/questions.json.

The app itself loads questions straight from question_bank.py, so running this is optional: use it to
read, search or hand-check what each grade gets. Edit questions in question_bank.py.
"""
import json
import os

from question_bank import GRADES, SUBJECTS, get_questions

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "questions.json")
os.makedirs(os.path.dirname(out), exist_ok=True)
rows = [q for g in GRADES for s in SUBJECTS for q in get_questions(g, s)]
with open(out, "w", encoding="utf-8") as f:
    f.write("[\n" + ",\n".join(json.dumps(q, ensure_ascii=False) for q in rows) + "\n]\n")
for s in SUBJECTS:
    print(s, {g: len(get_questions(g, s)) for g in GRADES})
print(len(rows), "questions written to", out)
