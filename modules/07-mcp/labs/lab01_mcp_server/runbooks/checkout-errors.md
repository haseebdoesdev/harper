# Checkout errors

Use when the checkout error rate is above 2 percent for five minutes.

1. Check the payment provider status page.
2. If the provider is healthy, roll back the latest checkout deploy.
3. If errors mention database timeouts, continue with the database failover runbook.
