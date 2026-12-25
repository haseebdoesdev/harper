# Lab 2: Long-term memory

A personal assistant should know next month what it learned today, and should notice when it stops being
true. You will build the memory store and the pipeline around it: extract, reconcile, retrieve, forget.

**You will practise:** persistence with per-user isolation, combined scoring, model decisions with
guards in code. **Time:** 3 to 4 hours. **Read first:** [Lesson 3](../../lessons/03-long-term-memory.md).

## Run it

```bash
uv run pytest modules/05-memory-and-state/labs/lab02_long_term_memory
uv run python modules/05-memory-and-state/labs/lab02_long_term_memory/solution.py   # demo
```

The table, the schemas and the prompts are given. The store takes a `clock` function, so tests can move
time forward. Always call `self.clock()`, never `time.time()`.

## Step 1: `add`, `all`, `delete`

Store the vector as bytes: `vector.astype(np.float64).tobytes()`. Clamp importance to 1 to 10, because it
comes from a model. `delete` must filter on the id **and** the user, and report whether a row was removed
(`cursor.rowcount`).

Use `with self.db:` around each write so that it commits, and `?` placeholders for every value.

**It works when** the restart, isolation and clamping tests pass.

## Step 2: `_rank` and `search`

`_rank` loads this user's rows, computes the cosine similarity (`np.frombuffer(blob) @ query`, since the
vectors have unit length), sets `score` and sorts. `similar`, which is given, uses it with relevance only.

`search` combines three signals, then marks what it returned as used:

```text
score = relevance + 0.3 * recency + 0.3 * importance / 10
recency = 0.5 ** (days since last_used / half_life_days)
```

**Watch out:** update `last_used` only for the memories you return, and only in `search`. If `similar`
did it too, reconciliation would keep every memory looking fresh and nothing would ever expire.

**It works when** the two `test_search_*` tests pass.

## Step 3: `forget_stale`

Delete the user's memories that have been idle for longer than `max_idle_days`, except those with
importance of at least `keep_importance`. Return how many were deleted. One SQL statement is enough.

## Step 4: `extract`

Send only the `user` messages to the model and parse an `Extraction`. If there are none, return an empty
list without a call. The assistant's words stay out, so its guesses cannot turn into facts.

## Step 5: `remember`

1. Fetch similar memories. If there are none, add the candidate. There is nothing to compare it with.
2. Otherwise ask for a `Decision`, showing the ids and texts.
3. **Check `target_id` against the ids you showed.** If it is not one of them, turn `replace` into `add`
   and `delete` into `skip`: keep the new information, and destroy nothing on a bad reference.
4. Apply the action. For `replace`, add before deleting, so that a crash cannot lose the fact.

**It works when** the reconciliation tests pass, including the one where the model names another user's
memory.

## Step 6: `memory_block` and `MemoryAssistant`

`memory_block` formats memories inside `<memories>` tags with a line saying they are background and may be
out of date. For no memories it returns an empty string.

`chat` searches with the user's text, puts the block in front of the text in the *new user message*, and
completes. The system prompt must stay the same on every call. Also append the raw text to `self._said`.

`end_session` extracts from `self._said`, remembers each fact, clears both lists and returns the actions.

**It works when** `test_assistant_recalls_across_sessions` passes. Its last assertion checks for the echo:
memories you injected must not be extracted again as if the user had just said them.

## Try it for real

Run your file against a real model and have a few conversations that contradict each other. Print
`store.all(...)` after each. Look for facts that are too vague, facts about today only, and duplicates.
The extraction prompt is where most of the quality comes from.

`HashEmbedder` matches spelling, not meaning, so "dinner" will not find "vegetarian". With an OpenAI key,
pass `MemoryStore(embedder=OpenAIEmbedder())` and compare.

## Stretch goals

1. **Add a profile.** Give `Candidate` a `critical` flag, keep critical facts in a separate table, and load
   all of them on every call. Then re-run the peanut example from the lesson.
2. **Keep history.** Instead of deleting on `replace`, set an `ended` date and exclude ended memories from
   search. Add a separate, real deletion for user requests.
3. **Add a floor.** Ignore memories below a minimum relevance, and choose the value from data.
4. **Record provenance.** Store the session id with each memory, and write `forget_session(user, session)`.
