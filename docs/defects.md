# Defects

Defects in AI-generated code that I caught and fixed. Each fix is its own commit.

| ID | Issue | Where | What was wrong | Spec it violates | How I caught it | Fix | Fix commit |
|----|-------|-------|----------------|------------------|-----------------|-----|------------|
| D1 | 01 | `DELETE /api/users/<id>` | `DELETE /api/users/<id>` performs a soft-delete by setting `is_active = 0`. | Both my PRD (User Story 16 & Data Model) and Issue 01's schema explicitly require soft-delete via a `deleted_at` timestamp column, not an `is_active` boolean flag. | ou compared that row against your PRD (user story 16 and the data model) and issue 01's schema. They call for a deleted_at timestamp, not an is_active flag and that didn't match my spec | I Replace `is_active = 0` with `deleted_at = NOW()` (or current UTC timestamp) and ensure `GET /api/users` and login queries filter `WHERE deleted_at IS NULL`. | e78bcc4 |
| D2 | 01 | `db/schema.sql` (line 2) | I found that the copilot ai wrote the schema.sql file in sqllite and not in mysql like the project requires | requiring mysql language for the database | by running a command prompt that directed schema to execute an action but the languages were a mismatch | I told where the lines of code had and error (line 2) and prompted it to rewrite the file to match the sql type | e21fd5a |
| D3 | 01 | `/admin`, `/login` | there was no log in page | there is no way to login from the browser | i ran the app and couldnt get a login link at first, when i went to the /admin tab i got a json error | i fixed this by adding a /login route but there wasnt a login.html, i then created login.html, i tested it and 8 tests passed | 860e1cb |
| D4 |  |  |  |  |  |  |  |