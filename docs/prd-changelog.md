# PRD Changelog

| PRD section | What I changed | Reason | Commit |
|---|---|---|---|
| Implementation Decisions – Data Model | Removed "Remove the foreign key from `assignments` to `courses`" and kept the relationship instead | The UI needs that connection between assignments and courses | 348d3f3 |
| Implementation Decisions / User Stories | Rejected time-cards return to draft so the TA can edit and resubmit the same card | So that the TA can make edits to the old timecard that was rejected instead of it being lost | edcdf01 |
| Implementation Decisions – Data Model / User Stories | Added a `rejection_reason` text field for Faculty to explain what the TA needs to fix | To clarify for future reference why the timecard was not valid | 2ceadfd |
| Implementation Decisions – Cancel-Action Workflow | TAs can only soft-delete their own drafts (`deleted_at`); only Faculty can cancel submitted/under-review cards (status `cancelled`, with `cancelled_by` and `cancelled_at`) | streamlines how TAs and Faculty can cancel their respective part of the timecard process | 036c199 |
| Implementation Decisions (Data Model, Validation, UI Pages) / User Stories | Removed the Assignment entity from scope: its CRUD, the Assignment → Course relationship, the `due_date` validation, and the "Assignment list per course" page | It did not fit in my system plan | cf9afc5 |