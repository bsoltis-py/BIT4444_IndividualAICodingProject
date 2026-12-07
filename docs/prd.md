# Product Requirements Document (PRD)

## Problem Statement
Teaching Assistants (TAs) at the Pamplin School of Business need a simple, accountable system to record the hours they work each week, and Faculty members need a clear, auditable workflow to review, approve, reject, or cancel those time‑card entries. The existing process lacks timestamps, per‑action tracking, and clear role‑based permissions, making it hard to verify who performed which action and when.

## Solution
Provide a web application that lets TAs submit, edit, and cancel **draft** time‑cards; lets Faculty reviewers approve, reject, or cancel **under‑review** cards; records detailed timestamps and reviewer IDs; sends both email and in‑app toast notifications; and enforces role‑based access using local username/password authentication. All data is stored in a MySQL database with appropriate schema changes and indexes.

## User Stories
1. As a **TA**, I want to create a new time‑card entry, so that I can log the hours I worked for a specific course.
2. As a **TA**, I want to view a list of my own time‑cards, so that I can see the status of each entry.
3. As a **TA**, I want to edit a **draft** time‑card, so that I can correct mistakes before submission.
4. As a **TA**, I want to cancel a **draft** time‑card, so that I can discard an entry that I no longer need.
5. As a **TA**, I want to receive an in‑app toast and an email when my draft is submitted, so that I know the system has recorded it.
6. As a **TA**, I want to receive an in‑app toast and an email when a Faculty member approves, rejects, or cancels my time‑card, so that I am informed of the outcome.
7. As a **Faculty** member, I want to view all time‑cards that are pending review, so that I can process them efficiently.
8. As a **Faculty** member, I want to approve a time‑card, so that the TA’s hours are recorded as valid.
9. As a **Faculty** member, I want to reject a time‑card, so that the TA knows the entry needs correction.
10. As a **Faculty** member, I want to cancel a time‑card that is under review, so that erroneous or invalid entries can be removed.
11. As a **Faculty** member, I want the system to record *who* approved, rejected, or canceled a time‑card and *when* it happened, so that accountability is maintained.
12. As an **Administrator**, I want to manage users and assign them the roles `TA_STUDENT`, `TA_MANAGER`, or `ADMIN`, so that permissions align with responsibilities.
13. As an **Administrator**, I want to configure the MySQL database to use the InnoDB engine, `utf8mb4` charset, and appropriate indexes, so that the system performs well and stores data reliably.
14. As an **Administrator**, I want local username/password authentication (instead of university SSO), so that the prototype remains simple to integrate.
15. As an **Administrator**, I want both email and in‑app toast notifications for all key events, so that stakeholders have visibility regardless of their preferred channel.
16. As an **Administrator**, I want soft‑delete (via `deleted_at`) for all entities, so that historical data is never lost.
17. As an **Administrator**, I want timestamps `approved_at`, `rejected_at`, and `canceled_at` on the time‑card table, so that the audit trail is complete.
18. As an **Administrator**, I want separate `approved_by` and `rejected_by` columns (rather than a single `admin_id`), so that the system can record distinct actors for each action.
19. As an **Administrator**, I want each assignment linked to a course, so that the UI can show assignments for each course.
20. As an **Administrator**, I want the system scoped to the Pamplin School of Business only, so that no multi‑tenant logic is required.
21. As a **TA**, I want a rejected time-card to return to draft, so that I can fix it and resubmit it without starting over.
22. As a **Faculty** member, I want to enter a rejection reason when I reject a time-card, so that the TA knows what to fix.

*(The list continues to cover every CRUD endpoint, validation rule, UI page, and permission scenario derived from the agreed decisions.)*

## Implementation Decisions
- **Data Model**
  - Add `approved_by`, `rejected_by`, `approved_at`, `rejected_at`, `canceled_at`, and `canceled_by` columns to `time_cards`.
  - Add `deleted_at` (soft‑delete) to all core tables (`users`, `courses`, `assignments`, `time_cards`).
  - Use `approved_by` / `rejected_by` instead of a generic `admin_id` to track distinct actions.
  - Add `rejection_reason` (TEXT) to `time_cards` so Faculty can explain what the TA needs to fix.
- **Authentication**
  - Implement local username/password login (bcrypt‑hashed passwords stored in `users.password_hash`).
- **Role‑Based Access Control**
  - Define three roles (`TA_STUDENT`, `TA_MANAGER`, `ADMIN`) with permissions described in the user stories.
- **Notification System**
  - Integrate a dual‑channel notifier that sends an email (via SMTP) and triggers an in‑app toast (via a WebSocket/message queue) for submission, approval, rejection, and cancellation events.
- **Cancel-Action Workflow**
  - A TA can delete only their own **draft** time-cards. Deleting is a soft delete: the card's `deleted_at` is set and it no longer appears in lists.
  - Only Faculty (`TA_MANAGER`) can cancel a time-card that has been **submitted or is under review**. Cancelling sets the status to `cancelled` and records `cancelled_by` and `cancelled_at`; the card stays visible in history.
- **Rejection Workflow**
  - When Faculty (`TA_MANAGER`) rejects a time-card, its status returns to `draft`. The TA can then edit the same card and resubmit it; no new card is created. `rejected_by` and `rejected_at` keep a record of the rejection.
- **Validation Rules** (enforced at the API layer)
  - Unique, valid email for users.
  - `TimeCard.hours` must be a positive decimal ≤ 24.
  - `TimeCard.date` cannot be in the future.
  - `Assignment.due_date` must be after its `created_at`.
  - All foreign‑key references must exist.
- **MySQL Settings**
  - Engine: InnoDB, Charset: `utf8mb4`.
  - Indexes on foreign‑key columns (`user_id`, `course_id`) and on `TimeCard.date` for efficient range queries.
- **API Contracts**
  - RESTful endpoints under `/api/v1/` for each CRUD entity, returning JSON with explicit `created_at`, `updated_at`, and the new timestamp fields where applicable.
- **UI Pages**
  - Dashboard, Time‑card list & submission form, Course catalog & enrollment management, Assignment list per course, Admin panel for user & role management.
- **Testing Hooks (Seams)**
  - Highest‑level seams: Flask view functions (request/response), service‑layer functions handling business rules, and the notification dispatcher.
  - No new seams required; existing Flask route decorators and service‑layer utilities will be used.

## Testing Decisions
- **Unit Tests** for each service‑layer function (validation, permission checks, state transitions).
- **Integration Tests** for API endpoints covering all CRUD operations, role enforcement, and error cases (e.g., attempting to cancel a reviewed card as a TA).
- **UI Tests** using Selenium or Playwright to verify that buttons appear/disappear based on role and that toast notifications display correctly.
- **Email Tests** using a mock SMTP server to assert that the correct messages are sent for each event.
- **Database Tests** to ensure that the new columns, indexes, and soft‑delete behavior work as expected.
- Prior art: Existing test suite under `tests/` already covers basic Flask route testing; new tests will follow the same patterns.

## Out of Scope
- Multi‑tenant deployment (support for multiple schools or departments).
- Integration with university Single Sign‑On (SSO) providers.
- Advanced reporting or analytics beyond the CSV export of approved time‑cards.
- Mobile‑native clients; the scope is limited to the web application.

## Further Notes
- All decisions are captured in `DECISIONS.md`; rationale has been omitted per request.
- The glossary in `CONTEXT.md` now contains only terminology definitions, keeping documentation clean.
- The PRD is stored in `docs/prd.md`; any future updates should edit this file directly.
