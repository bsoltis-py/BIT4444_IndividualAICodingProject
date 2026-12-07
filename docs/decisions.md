# Decisions
| Transcript line | Agent's recommendation | My decision | Reason |
|1- q1|status plus created_at/updated_at, no action timestamps|I want to add timestamps for approved, rejected, cancelled|Better accoubtability for when thing were done|
|2-q2|local login with sso as alternative|I opted for local login, no sso|simpler to integrate and this is not a real system|
|3-q3|either just email alerts or email plus pop up alerts|i wanted email alerts plus pop up alerts|To make the user fully aware and have record of change alerts|
|4-q4|edit in-place or keep old and new edits|i wanted just edit in-place|keep the logs simpler and less confusing|
|5-q5|TA cancels draft or submitted entries; Faculty cancels under-review or needs-edits entries|TA cancels drafts only; only Faculty cancels entries under review|drafts aren't seen by the admin yet; Faculty handles under-review entries in case serious changes are needed or the entry is invalid|
|6-q6|no record of who acted, then option 2 (separate columns) over option 1|record who acted, using separate approved_by and rejected_by columns|keep track of who makes changes; it may not be the same person"|
|7-q7|included Assignment → Course (many-to-one)|Assignment → Course|too many many-to-one cases|
