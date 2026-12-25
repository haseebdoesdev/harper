# Lab 03: A trace analyzer

Reading traces by eye works for five of them. In this lab you write the program that reads five thousand and
tells you which five to open. It rebuilds the tree of spans, adds up time and tokens, recognizes the shapes that
nearly always mean trouble, checks whether the agent followed the rules, and translates everything into
OpenTelemetry's names.

**Time:** 2 to 3 hours. **Files:** edit [`starter.py`](starter.py). The input format is what `Tracer.save` in
[`aiprep/tracing.py`](../../../../aiprep/tracing.py) writes.

```bash
uv run pytest modules/10-evals-and-observability/labs/lab03_trace_analyzer
```

A span in the file looks like this:

```json
{"id": 3, "name": "tool", "parent_id": 1, "start": 5012.71, "end": 5012.74, "error": null, "attributes": {"tool": "find_order", "args": {"order_id": "17"}, "is_error": true, "result": "KeyError: '17'"}}
```

Agents produce three kinds of span: `agent`, `llm` and `tool`. Note that a failed tool has `is_error: true` in
its attributes, while `error` on the span itself stays empty, because the *agent* handled the failure.

## Step 1: rebuild the tree

Write `load_trace` and `Node.walk`. Spans can be in any order in the file, so read them all first and link them
afterwards.

**Orphans:** traces get cut off. A process dies, or a batch is lost. A span whose parent is missing becomes a
root, so that you can still see it.

## Step 2: self time

Write `Node.self_time`: the time in this span that is not covered by any child.

Subtracting the sum of the children's durations looks right and is wrong as soon as two tools run in parallel.
Two children, from second 1 to 5 and from 3 to 7, cover 6 seconds and not 8. Go through the children by start
time and remember how far you have covered.

## Step 3: totals

Write `summarize`. If your self times are right, `seconds_by_name` adds up to the total duration of the run (when
siblings do not overlap), and the tests use that as a check.

## Step 4: percentiles

Write `percentile` with the nearest-rank method: sort, and take the smallest value that has at least q% of the
values at or below it. Watch for the off-by-one error, and for floating point.

## Step 5: find problems

Write `find_problems`. Four shapes:

- **loop:** the same tool with the same arguments, `max_repeats` times in a row. `{"a": 1, "b": 2}` and
  `{"b": 2, "a": 1}` are the same arguments. Report each loop once, and not once per extra call.
- **ignored error:** the last tool call failed, and the run ended as if all was well.
- **context growth:** the last model call read more than `max_growth` times as many tokens as the first.
- **failed:** the root span has an error.

These are hints and not verdicts. An agent that says "I could not find that order" after a failed lookup did
everything right, and will still be flagged. The purpose is to choose what a person reads next.

## Step 6: check the path

Write `check_trajectory`. Required tools must have *succeeded*. Forbidden tools must not even have been
*attempted*. With `in_order`, the required tools must succeed in that order, with anything in between.

**A hint for the order check:** `all(x in iterator for x in wanted)`, where `iterator` is a single iterator that
is used up as it goes. Try it out in a Python shell until you see why it works.

## Step 7: speak OpenTelemetry

Write `to_otel`. It maps names and attributes to the `gen_ai.*` conventions. Tool arguments and results are left
out unless `include_content` is set, because they can hold personal data. The safe choice must be the default.

## See it work

```bash
uv run python modules/10-evals-and-observability/labs/lab03_trace_analyzer/solution.py
```

It records three scripted agents: a healthy one, one that repeats the same failing lookup until it runs out of
steps, and one that promises "Your order is on its way!" after its lookup had failed. For the last one you should
see:

```text
bluffing: 2 model calls, 1 tool calls (1 failed), 904 in / 17 out
    ignored error: finished right after find_order failed
    context growth: 4 to 900 input tokens
```

## Stretch goals

1. **Fleet view.** Read a folder of traces and print p50 and p95 for duration and cost, plus the number of runs
   with each problem.
2. **Critical path.** When tools run in parallel, only the slowest one matters. Compute the chain of spans that
   determines the total duration.
3. **Alternating loops.** Detect A, B, A, B, A, B, which the current check misses.
4. **Real export.** With `uv run --with opentelemetry-sdk`, turn each node into a real OpenTelemetry span with its
   original start and end time.
5. **Point it at your own agent** from [module 03](../../../03-tools-and-agent-loop/README.md), and see what it
   finds.
