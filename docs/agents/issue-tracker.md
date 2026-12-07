# Issue tracker – local markdown

The repository uses a **local‑markdown** issue tracker:

* **Location** – All issues are plain markdown files under the top‑level `issues/` directory.  
* **Naming** – Each file is named `<NN>-<short‑slug>.md`, where `NN` is a sequential number that reflects dependency order (e.g., `issues/01-create-account.md`).  
* **Creation** – “Publishing” an issue means writing the markdown file into `issues/`. No external issue‑tracker service (GitHub, GitLab, Jira, etc.) is consulted.  
* **PRDs** – Product requirement documents are written to a single file `docs/prd.md`. Creating or updating a PRD is done by overwriting that file (only when you explicitly permit it).  
* **Triaging** – No triage labels are applied; the workflow relies on the file name/numbering and any custom fields you add inside the markdown.  

A typical issue template might look like:

````markdown
---
title: Short title of the issue
status: open | in‑progress | done | wontfix
assignee: @username
depends_on: 02‑another‑issue
---

## Description
… free‑form description …

## Acceptance criteria
- [ ] …
````

Feel free to adjust the template to match your preferred workflow. The `docs/agents/issue-tracker.md` file can be edited later to refine the conventions.