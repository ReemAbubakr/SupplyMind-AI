# Screenshots

`overview.png`, `demand_forecast.png` and `inventory.png` show an earlier version of the dashboard. To replace them:

1. Run the pipeline and start the dashboard: `streamlit run dashboard/app.py`.
2. Set the browser window to about 1440 × 1000 pixels at 100% zoom.
3. Open the address, wait until the charts are drawn, and take the picture (Windows: `Win + Shift + S`).
4. Save it here under the same name. The README picks it up.

| File | Address | Should show |
|---|---|---|
| `overview.png` | `http://localhost:8501/?view=planner` | Key figures, next actions, decision impact |
| `demand_forecast.png` | `http://localhost:8501/demand` | One product with its forecast range |
| `inventory.png` | `http://localhost:8501/inventory?view=planner` | The filtered order list |
| `decisions.png` (new) | `http://localhost:8501/decisions?view=finance` | Decision impact with a few recorded decisions |
| `validation.png` (new) | `http://localhost:8501/?view=mlops` | The data validation section with its warning |

New files need a line in the README, for example `![Decisions](docs/images/decisions.png)`.

Use test decisions and no real names. A short screen recording works the same way: record the steps *What-if → Decisions →
Overview*, save it as `workflow.gif` below 10 MB, and add it to the README.
