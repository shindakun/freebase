logs/app.log is a large application log. Write report.json in this folder with these keys:

- "total_requests": the number of request lines. A request line starts with an ISO timestamp (2026-11-30T13:05:22Z) and has key=value fields, including endpoint= and latency_ms=. Fields come in any order.
- "errors_by_hour": for request lines with level=ERROR, a map from hour ("2026-11-30T13") to a map from error code (the code= field) to its count.
- "p95_latency_by_endpoint": a map from endpoint to the nearest-rank 95th percentile of latency_ms over all its request lines: sort the values ascending and take the value at 1-based rank ceil(0.95 * n).
- "top_users_by_errors": the 5 users (user= field) with the most ERROR request lines, as [[user, count], ...], by count descending, then user ascending.

Ignore every other line: indented stack trace lines, malformed lines, and lines without the required fields.
