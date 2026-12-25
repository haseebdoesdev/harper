# Database failover

Use when the primary Postgres node is unreachable or replication lag exceeds 60 seconds.

1. Confirm the primary is down from two networks, not one.
2. Promote the replica: `pgctl promote replica-1`.
3. Point the `orders-db` DNS record at the replica. The TTL is 30 seconds.
4. Watch the write error rate until it returns to zero.
