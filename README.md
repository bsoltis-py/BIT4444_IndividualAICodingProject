**Demo video:** (https://youtu.be/1yksbRwDNLo)

## About

This is a Teaching Assistant (TA) time card system built with Flask and MySQL. It has three user types: TA, Faculty (TA_MANAGER), and Admin.

- **TAs** create, edit, and cancel their own draft time cards (course, date, hours) and submit them to faculty for approval. They receive in-app notifications (plus a logged email) when a card is submitted, approved, or rejected, and a rejected card returns to draft with the faculty member's reason so it can be fixed and resubmitted.
- **Faculty** review submitted time cards and can approve them, reject them with a required reason, or cancel them.
- **Admins** manage users (create, edit roles, reset passwords, delete) and courses (create, edit, delete), and can view the audit dashboard, which shows every action in the system (who did what, and when) along with a joined view of time cards, TAs, and courses. Admins can also preview the notification templates.

Records are soft-deleted (marked with deleted_at) rather than removed, so history is preserved.

## Requirements

- Python 3.12
- Docker with a running MySQL 8 container, with port 3306 published to the host

## Setup

1. Clone the repository and enter its directory:

   ```sh
   git clone https://github.com/bsoltis-py/BIT4444_IndividualAICodingProject.git
   cd BIT4444_IndividualAICodingProject
   ```

2. Create and activate a virtual environment, then install the requirements:

   Make sure `python3` resolves to Python 3.12 (adjust your `PATH` if needed).

   ```sh
   python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt
   ```

3. Copy the example environment file and edit `DB_PASSWORD` (and any other `DB_` values) to match your MySQL configuration:

   ```sh
   cp .env.example .env
   ```

4. Create and load the database. Replace `mysql-container` with the name of your running MySQL 8 container. This command uses the container's `MYSQL_ROOT_PASSWORD` and the default database name, `ta_timecard`; if you change `DB_NAME`, change it here too.

   ```sh
   { printf 'CREATE DATABASE IF NOT EXISTS ta_timecard;\nUSE ta_timecard;\n'; cat db/schema.sql db/seed.sql; } | docker exec -i mysql-container sh -c 'exec mysql -uroot -p"$MYSQL_ROOT_PASSWORD"'
   ```

## Run

Make sure port 5001 is available, then start the development server:

```sh
flask --app run.py run --debug --port 5001
```

Port 5000 is used by macOS AirPlay, so this app runs on port 5001.

## Seeded logins

| Username | Password |
| --- | --- |
| `admin` | `admin123` |
| `faculty` | `faculty123` |
| `ta_john` | `ta1234` |
| `ta_jane` | `ta1234` |

## Tests

```sh
venv/bin/python -m pytest -q
```

## Project documents

- [Product requirements](docs/prd.md)
- [Decisions](docs/decisions.md)
- [Defects](docs/defects.md)
- [PRD changelog](docs/prd-changelog.md)
- [Reflection](docs/reflection.md)
- [Issues](issues/)
- [Chat logs](chat-logs/)
