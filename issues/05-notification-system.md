Title: Notification System (Email + In‑App Toast)
Type: AFK
Blocked by: 04
User stories covered: 5, 6, 15

## Parent

## What to build
Integrate a notification subsystem that triggers on time‑card events (submission, approval, rejection, cancellation). Send an email via SMTP and display an in‑app toast using a WebSocket/message‑queue mechanism. Provide an admin UI page to preview email templates.

## Acceptance criteria
- [ ] Email is sent for each of the four events with appropriate subject/body.
- [ ] A toast notification appears in the UI for the same events.
- [ ] Admin page lists and previews email templates.

## Blocked by
- 04
