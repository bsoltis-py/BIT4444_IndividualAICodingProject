Title: Audit & Multi-Table Dashboard
Type: AFK
Blocked by: 04
User stories covered: 11, 16, 17, 18, 19

## Parent

## What to build
Introduce an `audit_log` table that records every significant action on users, courses, and time‑cards (create, update, delete, review actions). Build an admin dashboard page that displays a joined view of **users**, **courses**, and **time_cards** together with audit entries, allowing filters by entity, actor, and date range. Ensure the page respects soft‑delete visibility and role‑based access.

## Acceptance criteria
- [ ] `audit_log` schema with columns: `id`, `entity_type`, `entity_id`, `action`, `actor_id`, `timestamp`, `details` (JSON).
- [ ] API endpoint `GET /admin/audit` returns filtered audit records.
- [ ] Admin UI shows a table joining users, courses, and time_cards, displaying status, reviewer info, timestamps, and soft‑delete flags.
- [ ] Filters for date range, actor, and entity type work correctly.
- [ ] All actions from Issues 01‑04 create corresponding audit entries.

## Blocked by
- 04