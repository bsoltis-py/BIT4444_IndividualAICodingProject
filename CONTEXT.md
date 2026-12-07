# TA Time Card System

A web application for Teaching Assistants (TAs) to submit weekly time‑card entries and for faculty/admins to review and approve them.

## Language

**TA**:
The teaching assistant who records hours worked for a course. _Avoid_: assistant, grader

**Faculty**:
The administrator or professor who reviews and approves time‑card submissions. _Avoid_: admin, instructor

**Authentication**:
The process by which a user proves their identity to the system, typically via a username and password stored locally or via an external single‑sign‑on provider. _Avoid_: login, sign‑in

**Notification**:
A message sent to a user about a system event, delivered via email and/or an in‑app toast (brief pop‑up) alert. _Avoid_: alert, reminder

**Edit‑request workflow**:
The process by which a Faculty reviewer marks a submitted time‑card as needing changes; the TA can then edit the same record and resubmit it. _Avoid_: revision, versioning

**Cancel‑action workflow**:
The process governing who may cancel a time‑card entry: a TA can cancel a draft entry; a Faculty member can cancel an entry that is under review. _Avoid_: delete, remove

**Time‑card entry**:
A record submitted by a TA documenting hours worked for a specific course on a given date, including start/end times or total hours, a description, and workflow status. _Avoid_: timesheet, log