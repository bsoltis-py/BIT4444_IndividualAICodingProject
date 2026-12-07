## Agent skills

### Issue tracker
Issues are stored as individual markdown files in the `issues/` directory (e.g., `issues/01-create‑account.md`). See `docs/agents/issue-tracker.md`.

### Domain docs
Single‑context layout: the repository‑wide glossary lives in `CONTEXT.md` at the root, and Architecture‑Decision Records are kept in `docs/adr/`. See `docs/agents/domain.md`.

---

**Project‑specific rules**

- This is a Python Flask web app built from the Flask template already in the repo (`run.py`, `app/`). Application code goes in `app/`, tests go in `tests/`.
- The database is MySQL. Schema goes in `db/schema.sql`, seed data in `db/seed.sql`.
- **Do not edit** `docs/decisions.md`, `docs/prd‑changelog.md`, `docs/defects.md`, or `docs/reflection.md` — those files are managed by you.
- **Never commit or push** automatically; you will commit every AI‑generated file yourself before editing it.