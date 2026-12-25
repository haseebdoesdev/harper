# Disk full

Use when a node reports more than 90 percent disk usage.

1. Find the largest directory with `du -xh / | sort -h | tail`.
2. Rotate logs before deleting anything.
3. Never delete the Postgres write-ahead log to free space.
