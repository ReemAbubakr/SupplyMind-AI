# Demo walkthrough

About three minutes. It shows one decision from question to record, and what the system refuses to do.

**Before you start:** a stack with results. Use the Docker demo database ([setup](../Docker.md)), because step 3 writes to the
decision log. `make smoke-test` tells you whether everything answers.

| # | Do | Point out |
|---|---|---|
| 1 | Open `/?view=planner`, then switch **View as** to *Procurement & Finance* | The same results, sorted for another question. It is a view, not a permission |
| 2 | *What-if*: move **Vendor delay** to 30 days | More products to order and more money needed. Nothing is saved |
| 3 | *Decisions*: choose the first product, enter a name, **Save decision** | Approved spend goes up and the open high-priority amount goes down. It is a record, no order is placed |
| 4 | *Overview* | The same figures on the home page |
| 5 | *Ask the data*: "which items need restocking?" | The answer names its file and the question it was understood as |
| 6 | *Ask the data*: "what is the stock price of Apple?" | It says that it cannot answer. No figure is made up |
| 7 | *Decisions* → **Undo a decision** | The order is open again and both entries stay in the history |
| 8 | Optional: **View as** *MLOps / Data Lead* | The exact data warning and the comparison with simple methods |

If someone asks about savings: the stock is a fixed sample snapshot, so amounts are illustrative.

## Recording it

There is no recording in the repository yet. This plays steps 1 to 7 in a real browser and records it (about 75 seconds):

```bash
pip install playwright
playwright install chromium
python docs/demo/record_demo.py --record-decision
```

The result is `docs/demo/recording/demo.webm`, which Git ignores. `--record-decision` saves one approval as "Demo" and undoes
it; both entries stay in the log. Without it, the form is filled in and not saved.

**Before publishing:** watch it once, and check that no real names or data are visible. For the README, upload the file by
dragging it into the README editor on GitHub, or convert it:

```bash
ffmpeg -i docs/demo/recording/demo.webm -vf "fps=8,scale=960:-1" docs/images/demo.gif
```

Keep the GIF below 10 MB, for example by cutting it to steps 2 to 4.
