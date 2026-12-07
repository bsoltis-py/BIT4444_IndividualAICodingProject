Title: TA Time‑Card CRUD (Draft)
Type: AFK
Blocked by: 01, 02
User stories covered: 1, 2, 3, 4, 5, 20, 16

## Parent

## What to build
Implement full create, read, update, and soft‑delete (draft) functionality for the **time_cards** entity. Each time‑card links a **user** (TA) and a **course**. Provide API endpoints for draft operations, UI components for a TA dashboard showing their draft cards, edit modal, and cancel (soft‑delete) action. Enforce validation rules for hours and date.

## Acceptance criteria
- [ ] API endpoints for POST, GET (list), GET by ID, PUT, DELETE (soft‑delete) on time_cards.
- [ ] TA UI displays a list of their draft time‑cards with edit and cancel options.
- [ ] Validation rejects negative hours, hours > 24, and future dates.

## Blocked by
- 01
- 02
