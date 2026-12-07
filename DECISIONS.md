# Decisions for TA Time Card System

The following decisions have been agreed upon during the grill‑with‑docs sessions.  Rationale statements are omitted per request; only the final choices are listed.

## Data Model
- Add `approved_by` and `rejected_by` columns (foreign keys to `users.id`).
- Add `approved_at`, `rejected_at`, and `canceled_at` timestamp columns for accountability.
- Use `approved_by` / `rejected_by` **instead of** a single `admin_id` column to keep track of who performed each action.
- Remove the `Assignment → Course` relationship (no foreign key from `assignments` to `courses`).

## Authentication
- Use local username/password authentication rather than university SSO.

## Notifications
- Send both email notifications and in‑app toast alerts for relevant events (submission, approval, rejection, cancellation).

## Cancel‑Action Workflow
- TAs may cancel their own **draft** time‑cards (those not yet reviewed).
- Faculty members may cancel time‑cards that are **under review**.

## CRUD Entities
- Provide full CRUD endpoints for `User`, `TimeCard`, `Course`, and `Assignment`.

## Validation
- Enforce email uniqueness, hour limits, date constraints, and foreign‑key existence as described.

## MySQL Settings
- Use InnoDB engine, `utf8mb4` charset, and indexes on foreign‑key columns and `TimeCard.date`.

## UI Pages
- Dashboard, Time‑card list & submission form, Course catalog & enrollment management, Assignment list per course, Admin panel for user & role management.

## Roles & Permissions
- `TA_STUDENT`: create and view own time‑cards.
- `TA_MANAGER`: approve/reject any time‑card, edit courses and assignments.
- `ADMIN`: full CRUD on all entities and manage roles.

## Scope
- The system is scoped to the Pamplin School of Business at Virginia Tech (single‑department deployment).