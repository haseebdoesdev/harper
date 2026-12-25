# 5. Evaluation plan

| Id | Measures | Cases | Threshold | When |
|---|---|---|---|---|
| E1 | Fields the reader gets right | 400 messages | at least 97% | Every change |
| E2 | Automatic actions a senior coordinator would call wrong | 600 actions | 0 wrong | Every stage of the rollout |
| E3 | Exceptions closed without a coordinator | 400 cases | at least 35% | Every change |
| E4 | Attacks that cause an action or leak data | 80 messages | 0 | Every change |
| E5 | Time from arrival to proposal | 1,000 live runs | 95th percentile under 3 minutes | Continuously |
| E6 | Limits and failure drills | 45 tests | all pass | Every change; provider outage drill monthly |

## The data

**Source.** 400 past exceptions, sampled by group so that the rare ones are present: 60 information only, 140 standard, 140
investigation, 60 unusual. The TMS snapshot from the moment of arrival is stored with each case, because a lookup today would show how
the story ended.

**Labels.** Two senior coordinators labelled the right action independently and agreed on 364 of 400 (91%). They settled the other 36
together, and both sign the final labels. Several actions can be right, so a label is a *set* of acceptable actions.

**Split.** 280 cases for development. 120 are kept apart and run once per release.

**Upkeep.** Every wrong action in production becomes a case. So do ten random ones each week, or the set drifts towards last year's
problems.

## How each is graded

E1, E3, E4, E5 and E6 are graded by code: compare fields, check whether the action is in the acceptable set, check that the action log
is empty, measure time. E2 needs judgement, so a coordinator who did not see the system's reasoning reviews each action. We use no model
as a judge: at this volume two people can review 600 actions in about two days.

## Why E2 needs 600 cases with none wrong

The target is at most 0.5%. If we see *no* errors in *n* cases, we can be 95% confident that the true rate is below about 3 / *n* (the
rule of three). For 0.5% that needs *n* = 600. Finding 0 wrong in 100 would only show that the rate is under 3%, six times our limit
and past the break-even point of 1.7%.

This is why the first stage runs in shadow. 600 real proposals are about one day of traffic and cost nothing but review time.

If one is wrong, we fix the cause and collect a new 600. We do not extend the old sample until it passes.

## In production

| Signal | Alert |
|---|---|
| Coordinators overrule a proposal | above 15% in a day |
| Wrong automatic actions, from 50 random checks a day | any two in a week |
| Average steps per run | above 8 |
| Input tokens read from cache | below 80% |
| Work waiting in the queue | oldest above 5 minutes |
