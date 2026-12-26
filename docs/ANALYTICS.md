# Operational analytics

GET /api/v1/operator/report accepts optional start and end dates in YYYY-MM-DD format.
The interval is inclusive, defaults to seven local calendar days and supports up to 93 days.
The authenticated desk scopes each query. SQLite localtime uses the Windows shop clock
for day boundaries. Stored timestamps remain UTC.

| Measure | Definition |
| --- | --- |
| Overview counts | All desk jobs by current status. Overdue pending, queued, failed or ready jobs display as expired |
| Submitted today | Count by shop-local created_at date, independent of report filters |
| Completed value today | Sum of saved integer paise for jobs whose completed_at falls on the current shop day |
| Submitted | Count by created_at day |
| Status and mode distributions | Current effective status and print mode of jobs submitted in range |
| Failed and cancelled | Current counts in that submission cohort |
| Completed | Jobs whose completed_at falls in range, including subsequently expired orders |
| Completed value | Sum of the one historical price per completed job |
| Impressions | Snapshot billable pages multiplied by copies for completed jobs |
| Mean actual queue wait | Final processing start minus the last approval or retry before success |
| Mean PDF duration | Completion minus processing start for the successful virtual attempt |

Each completed job contributes once. Failed attempts have no completion timestamp.
An expired output can retain completion data after private file deletion. Missing
durations are excluded from means and empty averages display a dash. Times include
supervisor overhead. Values are confirmed order amounts. Payment collection and
measured hardware speed are outside this application.

Day and category charts use labelled HTML meters with explicit values. The order list
uses server-side filters, stable ID ordering and bounded pages. Queue estimates use
the scheduling model described in SCHEDULING.md. No algorithm benchmark is inferred.
