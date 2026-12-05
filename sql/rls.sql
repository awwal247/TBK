-- ============================================================================================================
-- Row-level security (RLS) for 60 Seconds of Fame. OPTIONAL second lock, enforced by Postgres itself.
-- Run as the database OWNER (e.g. Neon's default role), in the Neon SQL editor or psql. Safe to run again.
--
-- What it enforces, even if the Python code has a bug:
--   * a pupil can read/write only their own tests and practice answers and their own account;
--   * a pupil can read classmates of the SAME grade only (names and scores, for the leaderboard), never other grades;
--   * a teacher can read/change only pupils, classes, homework, messages and questions of THEIR grade;
--   * nobody can make themselves a teacher or change their own grade;
--   * only a teacher can run the year-end move (grade + 1), through one controlled function.
-- It only applies to the role the app connects with (sixty_app, see rls_role.sql), because the owner role bypasses RLS.
-- The app tells Postgres who is asking with three transaction-local settings (set in app.py when ENABLE_RLS=1):
--   app.uid  = signed-in user id ('' when nobody)   app.mode = 'user' | 'auth' (login/register pages) | 'system' (start-up)
-- ============================================================================================================

CREATE OR REPLACE FUNCTION app_uid() RETURNS int LANGUAGE sql STABLE AS
  $$ SELECT NULLIF(current_setting('app.uid', true), '')::int $$;
CREATE OR REPLACE FUNCTION app_mode() RETURNS text LANGUAGE sql STABLE AS
  $$ SELECT COALESCE(NULLIF(current_setting('app.mode', true), ''), 'user') $$;
-- SECURITY DEFINER: these read "user" as the owner, so the policies below can ask "what grade is this user?" without recursing
CREATE OR REPLACE FUNCTION app_grade() RETURNS int LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS
  $$ SELECT grade FROM "user" WHERE id = app_uid() $$;
CREATE OR REPLACE FUNCTION app_is_teacher() RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS
  $$ SELECT COALESCE((SELECT is_super FROM "user" WHERE id = app_uid()), false) $$;
CREATE OR REPLACE FUNCTION grade_of(uid int) RETURNS int LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS
  $$ SELECT grade FROM "user" WHERE id = uid $$;

-- Year-end rollover changes pupils' grade. Postgres checks the NEW row against the read policy too, so a teacher could not move
-- pupils out of their own grade with a plain UPDATE. This one controlled function does exactly that and nothing else.
CREATE OR REPLACE FUNCTION app_year_end_move(archive_leavers boolean) RETURNS int LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE n int;
BEGIN
  IF NOT app_is_teacher() THEN RAISE EXCEPTION 'only a teacher can run the year-end rollover'; END IF;
  IF archive_leavers THEN
    UPDATE "user" SET archived = true, class_id = NULL WHERE grade = app_grade() AND NOT is_super;
  ELSE
    UPDATE "user" SET grade = grade + 1, class_id = NULL WHERE grade = app_grade() AND NOT is_super;
  END IF;
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $$;

DO $$ DECLARE t text; p record; BEGIN
  FOREACH t IN ARRAY ARRAY['user','attempt','attempt_answer','practice_answer','classroom','assignment','announcement','weekly_goal','question','audit_log'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    FOR p IN SELECT policyname FROM pg_policies WHERE schemaname = 'public' AND tablename = t LOOP
      EXECUTE format('DROP POLICY %I ON %I', p.policyname, t);   -- start clean so re-running never stacks old rules
    END LOOP;
    EXECUTE format('CREATE POLICY system_all ON %I FOR ALL USING (app_mode() = ''system'') WITH CHECK (app_mode() = ''system'')', t);
  END LOOP;
END $$;

-- ---- user
CREATE POLICY auth_pages   ON "user" FOR ALL    USING (app_mode() = 'auth') WITH CHECK (app_mode() = 'auth');   -- sign-in and sign-up look people up
CREATE POLICY read_grade   ON "user" FOR SELECT USING (id = app_uid() OR grade = app_grade());
CREATE POLICY update_self  ON "user" FOR UPDATE USING (id = app_uid())
  WITH CHECK (id = app_uid() AND is_super = app_is_teacher() AND grade = app_grade());                         -- may not promote self or change grade
CREATE POLICY update_pupil ON "user" FOR UPDATE USING (app_is_teacher() AND grade = app_grade() AND NOT is_super)
  WITH CHECK (app_is_teacher() AND NOT is_super AND grade = app_grade());                                       -- teacher: reset password, class, archive
CREATE POLICY delete_pupil ON "user" FOR DELETE USING (app_is_teacher() AND grade = app_grade() AND NOT is_super);

-- ---- attempt (a timed test) and attempt_answer
CREATE POLICY read_grade   ON attempt FOR SELECT USING (user_id = app_uid() OR grade_of(user_id) = app_grade());
CREATE POLICY insert_self  ON attempt FOR INSERT WITH CHECK (user_id = app_uid());
CREATE POLICY update_self  ON attempt FOR UPDATE USING (user_id = app_uid()) WITH CHECK (user_id = app_uid());
CREATE POLICY delete_own   ON attempt FOR DELETE USING (user_id = app_uid() OR (app_is_teacher() AND grade_of(user_id) = app_grade()));

CREATE POLICY read_via_attempt ON attempt_answer FOR SELECT USING (EXISTS (SELECT 1 FROM attempt a WHERE a.id = attempt_id));
CREATE POLICY insert_own ON attempt_answer FOR INSERT WITH CHECK (EXISTS (SELECT 1 FROM attempt a WHERE a.id = attempt_id AND a.user_id = app_uid()));
CREATE POLICY delete_own ON attempt_answer FOR DELETE USING (EXISTS (SELECT 1 FROM attempt a WHERE a.id = attempt_id
  AND (a.user_id = app_uid() OR (app_is_teacher() AND grade_of(a.user_id) = app_grade()))));

-- ---- practice answers and question of the day
CREATE POLICY read_grade  ON practice_answer FOR SELECT USING (user_id = app_uid() OR grade_of(user_id) = app_grade());
CREATE POLICY insert_self ON practice_answer FOR INSERT WITH CHECK (user_id = app_uid());
CREATE POLICY delete_own  ON practice_answer FOR DELETE USING (user_id = app_uid() OR (app_is_teacher() AND grade_of(user_id) = app_grade()));

-- ---- classes, homework, messages, weekly goal: everyone in the grade reads, only that grade's teacher writes
DO $$ DECLARE t text; BEGIN
  FOREACH t IN ARRAY ARRAY['classroom','assignment','announcement','weekly_goal'] LOOP
    EXECUTE format('CREATE POLICY read_grade ON %I FOR SELECT USING (grade = app_grade())', t);
    EXECUTE format('CREATE POLICY teacher_write ON %I FOR ALL USING (app_is_teacher() AND grade = app_grade()) WITH CHECK (app_is_teacher() AND grade = app_grade())', t);
  END LOOP;
END $$;

-- ---- questions: everyone signed in reads; only that grade's teacher changes them
CREATE POLICY read_all      ON question FOR SELECT USING (true);
CREATE POLICY teacher_write ON question FOR ALL USING (app_is_teacher() AND grade = app_grade()) WITH CHECK (app_is_teacher() AND grade = app_grade());

-- ---- audit log: a teacher reads and adds lines for their own grade; nobody can change or delete a line
CREATE POLICY teacher_read ON audit_log FOR SELECT USING (app_is_teacher() AND grade = app_grade());
CREATE POLICY teacher_add  ON audit_log FOR INSERT WITH CHECK (app_is_teacher() AND grade = app_grade());
