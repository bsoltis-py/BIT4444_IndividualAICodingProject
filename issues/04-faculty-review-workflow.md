Title: Faculty Review Workflow
Type: AFK
Blocked by: 03
User stories covered: 7, 8, 9, 10, 11, 21, 20, 16, 17, 18

## Parent

## What to build
Add a Faculty review UI and API for **time_cards** in *under‑review* status. Implement actions to **approve**, **reject** (with a rejection reason), and **cancel** a card. Record the acting faculty member and timestamps (`approved_by`, `approved_at`, `rejected_by`, `rejected_at`, `cancellation_by`, `cancellation_at`) and maintain status transitions, returning a rejected card to **draft** state.

## Acceptance criteria
- [ ] Faculty can view a list of pending time‑cards.
- [ ] Approve action records faculty ID and timestamp, changes status to *approved*.
- [ ] Reject action records faculty ID, timestamp, and a non‑empty rejection reason; status returns to *draft*.
- [ ] Cancel action records faculty ID and timestamp; status becomes *cancelled*.
- [ ] All actions are audited and visible in the UI.

## Blocked by
- 03
