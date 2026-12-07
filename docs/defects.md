# Defects

Defects in AI-generated code that I caught and fixed. Each fix is its own commit.

| ID | Issue | Where | What was wrong | Spec it violates | How I caught it | Fix | Fix commit |
|----|-------|-------|----------------|------------------|-----------------|-----|------------|
| D1 | 01 | `DELETE /api/users/<id>` | `DELETE /api/users/<id>` performs a soft-delete by setting `is_active = 0`. | Both my PRD (User Story 16 & Data Model) and Issue 01's schema explicitly require soft-delete via a `deleted_at` timestamp column, not an `is_active` boolean flag. |  | I Replace `is_active = 0` with `deleted_at = NOW()` (or current UTC timestamp) and ensure `GET /api/users` and login queries filter `WHERE deleted_at IS NULL`. |  |
| D2 | 01 | `db/schema.sql` (line 2) | I found that the copilot ai wrote the schema.sql file in sqllite and not in mysql like the project requires | requiring mysql language for the database | by running a command prompt that directed schema to execute an action but the languages were a mismatch | I told where the lines of code had and error (line 2) and prompted it to rewrite the file to match the sql type |  |
| D3 |  |  |  |  |  |  |  |
| D4 |  |  |  |  |  |  |  |