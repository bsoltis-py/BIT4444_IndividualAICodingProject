Title: Authentication & User Management
Type: AFK
Blocked by: None
User stories covered: 12, 14, 15, 16

## Parent

## What to build
Implement local username/password authentication with bcrypt, role‑based access control (`TA_STUDENT`, `TA_MANAGER`, `ADMIN`), and full CRUD operations for the **users** entity (create, read, update, soft‑delete). Expose API endpoints for login and user management, and provide an admin UI grid for managing users and their roles.

## Acceptance criteria
- [ ] Secure login using bcrypt‑hashed passwords.
- [ ] Role‑based route guards enforce permissions for all endpoints.
- [ ] Admin UI allows creating, editing, and soft‑deleting users, with role assignment.

## Blocked by
- None - can start immediately
