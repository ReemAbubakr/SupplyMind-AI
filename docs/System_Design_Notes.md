# System design notes

Short answers to the questions this design raises, each with the place in the code that shows it.

## Why is training offline, and why does the API only serve files?

Orders are planned once a month from complete months, so a forecast does not change between two requests. Training on request
would repeat about a minute of work and could give two users different answers. Instead, `run_pipeline.py` trains,
evaluates and writes result files and model versions. The API (`api/store.py`) loads them into memory and serves them.

- **When a run finishes**, `pipeline_state.json` changes. The API reloads on its next request: it reads everything first and
  then swaps it in, so a failed reload keeps the previous results.
- **The one live computation** is recommendations for a basket, scored with the saved model.
- **There is no endpoint that starts a run.** The API has no sign-in, so anyone who reaches it could start one.

*The cost:* results are as old as the last run, and a new product has no forecast until the next one. That fits monthly
planning. It would not fit prices or stock that change by the hour.

## What happens when something is missing?

| Missing | Dashboard | API |
|---|---|---|
| PostgreSQL | Every page works. Decisions cannot be saved, and decision figures show "Not available" instead of zero | Not affected, it does not use the database |
| Result files (no run yet) | Each page names the missing file and the command that creates it | 503 with the reason; `/health` answers "no results yet" |
| A damaged result file | A message that it could not be read, with details in the log | The previous results, or 503 if nothing was loaded yet |
| The last database write of a run | New results are shown. The copy in the `ai` schema stays old until `run_pipeline.py --from load_db`, or the next check with `--watch` | New results are served |

The rule behind this: a missing figure is never shown as zero, and an error never shows database details.

## What reduces the risk of a wrong recommendation?

1. **Before the data is used:** the [data contract](Data_Contract.md) refuses missing columns, wrong types and repeated keys. A
   bad delivery does not replace the last good one.
2. **Before training:** 38 checks on references and ranges. Errors stop the run. Warnings appear in the MLOps view with their
   exact text.
3. **While choosing a model:** forecasts are tested month by month, each trained only on earlier months. Choices were made on
   six validation months, the six test months only report. Everything is compared with "repeat last month".
4. **Before stock is ordered:** the safety buffer comes from the errors the model really made, and a backtest checks the
   service level it would have reached.
5. **After each run:** five checks compare the models with simple rules and with the previous run (`models/monitoring.py`).
6. **At the end a person decides.** Nothing is ordered automatically.

*What this does not catch:* wrong but plausible input, such as a missing sales channel. And monitoring warns; it does not
block a weaker model from being published.

## How are old decisions kept from looking current?

Each decision stores the finish time of the run it was made on, and the recommendation as shown at that moment. The dashboard
compares that time with the current run (`dashboard/impact.py`):

- same run: counts as approved, deferred or rejected
- another or unknown run: shown apart as "to confirm" and in none of the totals
- product no longer recommended: counted apart, without a value
- undone: the order is open again

The log only grows. The latest entry per product is its state, so changing one's mind never counts twice. There are no
foreign keys to the result tables, because those are replaced on every run and the log must outlive them.

*The cost:* running the pipeline again on unchanged data also asks for confirmation. That is deliberately strict; comparing the
stored recommendation with the new one would be the next refinement.

## What does the evidence show, and what not?

| Shown | Not shown |
|---|---|
| Forecast error 17.5% against 25.6% for repeating last month, on six held-out months | That it holds for another business, or in a year unlike the past ones |
| A 95.7% service level in a backtest against past demand | A service level in a real warehouse. The stock is one illustrative snapshot, not a history |
| The recommended order value differs between two model versions: $702,323 and $575,073 on the same historical data | Any saving. No order was placed and no stock was reduced |
| Churn scores rank customers better than a recency rule (AUC 0.764 against 0.709) | Probabilities. Of the customers scored around 74%, 44% left |
| The containers start, load the data and pass a smoke test | Behaviour under load. API latency and concurrent users were not measured |
| Decisions are recorded, undone and marked as old | Who made them. Names are typed, there is no sign-in ([access control](Access_Control.md)) |

## What would change for production?

In this order: sign-in and permissions; a real stock history, so that the service level can be checked against reality; alerts
when a check fails; blocking a run that is worse than the last; scheduled runs outside the application; and a load test.
