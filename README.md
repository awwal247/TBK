# 60 Seconds of Fame
Flask + SQLite (SQLAlchemy) + HTML/CSS/JS. Users register/log in, take a 60-second English or Math test,
and every attempt (score, per-question answers, timing) is saved.

## Run
```
python -m venv venv && source venv/bin/activate     # Windows: venv\Scripts\activate
pip install -r requirements.txt
python gen_questions.py      # (optional) export the question bank to data/questions.json to read it
export SECRET_KEY="something-long-and-random"       # Windows: set SECRET_KEY=...
python app.py                # open http://localhost:5000
```
## How it works
- `question_bank.py`: the English and Math questions, one function per grade and subject (`get_grade1_math()` ... `get_grade5_english()`;
  `get_questions(grade, subject)` picks one with `f"get_grade{grade}_{subject}"`). Loaded into the DB on first run, once per subject and grade.
  Levels follow the Nigerian primary curriculum: Grade 1 counts and adds within 20, Grade 5 does decimals, percentages, HCF/LCM and tenses.
- Each quiz: a student only gets questions for their own grade; questions are shuffled, options are shuffled, and ones the user hasn't seen yet come first.
- Correct answers never go to the browser during the test; scoring happens on the server, then the review page shows every correct answer.
- Saved data: users, attempts (score, answered, duration, IP, user agent), per-question answers with response time. Users can export their data at `/export.csv`.
- Change a grade's questions by editing its function in `question_bank.py`, then delete that grade's rows from the `question` table
  (`DELETE FROM question WHERE subject='math' AND grade=3;`) and restart: the grade is re-seeded. Saved attempts keep pointing at their old questions.
- Questions from before the per-grade bank have no grade: they stay in the table so old results still display, but are never served.
- English/Math leaderboards and ranks compare students of the same grade only (like Multiplication already did).

## Grades, super users & reports
- Students choose Grade 1-5 at sign-up (cannot be changed). Multiplication test: first number = a table for that grade, second number 1-12
  (change `MAX_SECOND_NUMBER` / `GRADE_TABLES` in app.py).
- Super users (created automatically; password is `grade<N>`; change them after first login in production!):
  miss.islamiyyah/grade1, mrs.yusuf.so/grade2, mrs.yusuf.a/grade3, miss.mercy/grade4, master.nuraen/grade5.
- They log in to `/report`: their own grade's students only, with PDF + CSV downloads and per-student details.

## Phase 2 features
- **Basic Science** (Grades 1-5): `get_grade<N>_science()` in `question_bank.py`, its own card, leaderboard, badge and report column.
- **Adaptive tests**: unseen questions first, then topics the pupil is weak in, with difficulty following recent accuracy and how often others get each question right.
- **Weak topics**: accuracy per topic from tests and practice; shown on the dashboard, result page and each student's report.
- **Practice mode** (`/practice/<subject>`): 10 questions, no timer, instant feedback, never ranked.
- **Daily streak + question of the day**: one shared question per grade each (UTC) day.
- **Class groups** (`/classes`, teachers): create a group inside the grade; pupils join with a code on their Profile and get a class tab on the leaderboard.
- **Question admin** (`/admin/questions`, teachers): add, edit, hide questions for your grade with no redeploy. Seeding only fills an empty grade/subject, so edits are never overwritten.
- **Backup** (`/admin/backup.json`, teachers): pupils (no passwords), classes, questions, attempts, answers and practice.
- **Tests**: `pip install pytest` then `python -m pytest -q` (uses a temporary database).
- Existing databases upgrade in place on start-up (new columns and tables are added, nothing is deleted).

## Phase 3 features
- **Teacher tools hub** (`/tools`) links everything below.
- **Temporary password**: on a pupil's page a teacher issues one (or generates it); the pupil must choose their own at next sign-in.
- **Homework** (`/homework`): subject + minimum score + due date, for the grade or one class; done = a later timed test that meets the score.
- **Messages and weekly class goal** (`/announcements`): dashboard notices (14 days) and a shared weekly target of correct answers.
- **Report card PDF** per pupil with period and teacher comment.
- **XP and levels** (Beginner to Legend), computed from saved answers.
- **Year-end rollover** (`/admin/year-end`): move a grade up (optionally clearing results) or archive Grade 5 leavers. Download a backup first.
- **Installable app**: manifest, icons and a small service worker (static files cached, offline page).
- **Reading comprehension** questions for English Grades 3-5. Start-up now adds any topic missing from an existing database without touching teacher edits.

## Security
- `SECRET_KEY` is required on Vercel (24+ characters). The app refuses to start without it. Generate one: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
- Sign-in lockout: 3 failed tries per IP + username in 15 minutes, or 10 per username from anywhere (table `login_failure`, so it works across serverless instances).
- CSRF: every POST form carries `csrf_token`; page scripts send it as the `X-CSRF-Token` header (from `<meta name="csrf-token">`). New forms must include `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">`.
- Security headers with a per-request CSP nonce: inline scripts need `nonce="{{ csp_nonce() }}"`.
- Passwords: no length rule; common and breached passwords (Have I Been Pwned, only a 5-character hash prefix is sent) are refused. `DISABLE_PWNED_CHECK=1` turns the lookup off. Teachers still on the default `grade<N>` password must change it at first sign-in.
- Speed: stats are computed in bulk (never query per pupil); cold starts skip setup when the `init_signature` matches. Use Neon's pooled connection string and keep Vercel and Neon in the same region.
- Optional row-level security (Postgres): run `sql/rls.sql` then `sql/rls_role.sql` as the owner, then set `ENABLE_RLS=1`, `DATABASE_URL` (role `sixty_app`) and `ADMIN_DATABASE_URL` (owner). Test with `ENABLE_RLS=1 ADMIN_DATABASE_URL=... TEST_DATABASE_URL=... pytest`.
- Teacher accounts start on `grade<N>` (as before) and must choose their own password at first sign-in. A one-time repair on the next deploy puts every teacher back on `grade<N>` (an earlier version had replaced them with random passwords); it records itself and never runs again. Optional: `flask --app app set-teacher-password <username>` sets one from the command line.
- Requests over 1 MB are refused (413).
- Activity log (Teacher tools > Activity log): who deleted a pupil, reset a password, hid or edited a question, and so on, for the teacher's own grade.
- Row-level security without running SQL by hand: set `SETUP_TOKEN` and `SIXTY_APP_PASSWORD` in Vercel, redeploy, open `/setup/rls?token=<SETUP_TOKEN>` once. It applies the SQL and then closes itself. The page lists the remaining env vars (`ADMIN_DATABASE_URL`, `DATABASE_URL` as `sixty_app`, `ENABLE_RLS=1`).

## UI v2 (merged)
Avatars (Profile), daily goal, level and streak tiles, results celebration, 3-2-1 countdown, leaderboard podium, inactive-pupil flag for teachers (Report > filter), dyslexia-friendly font toggle. `GET /healthz` shows database status without secrets when a deploy misbehaves.

## Redesign notes

- **Design system**: `static/style.css` (tokens at the top: colours, `--silk` easing, type, spacing). Icons are one SVG sprite in `templates/_sprite.html`; shared macros (icon, timeline, empty state) live in `templates/_ui.html`.
- **Fonts**: bundled in `static/fonts` (Outfit 600/700/800, DM Sans 400/500/600, OFL licences included), so no internet is needed.
- **Scripts**: `app.js` (greeting, local times, reveal, toasts), `quiz.js` (focus-mode quiz, same API calls as before), `report.js` (teacher search, student drawer, heatmap toggle).
- **New routes**: `/results` (full history), `/profile` (account + change password), `/api/report/students?q=` and `/api/report/student/<id>` (teacher search and drawer, same-class only). All earlier routes, exports and the leaderboard ordering are unchanged.
- **Data-driven only**: achievements, the 7-day ring, personal bests, rank movement and the heatmap are computed from saved attempts. Achievement thresholds are constants near the top of `app.py` (`STAR_TARGET`, `SPEED_TARGET`, `PERFECT_MIN`).

## Deploying on Vercel + Neon

1. Create a Neon project and copy its **pooled** connection string (host contains `-pooler`).
2. Push this folder (the one containing `app.py`) to GitHub and import it in Vercel. Framework: Other. No build or start command is needed; `vercel.json` handles it.
3. In Vercel → Settings → Environment Variables add:
   - `DATABASE_URL` = the Neon connection string
   - `SECRET_KEY` = a long random value (`python -c "import secrets; print(secrets.token_hex(32))"`)
4. Deploy, then open the site once yourself. The first request creates the tables and loads the questions.
5. Log in with a teacher account and change its password under Profile (defaults are `grade1` … `grade5`).

Without `DATABASE_URL` the app uses a local SQLite file, so `python app.py` still works for development.
