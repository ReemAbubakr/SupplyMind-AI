"""Chart styling for the dashboard: one small palette, quiet axes, one scale per chart."""

import plotly.graph_objects as go
import plotly.io as pio

# Data colours, checked for colour-vision deficiency and 3:1 contrast on white. PRIMARY = observed or
# main series, FORECAST = anything predicted, NEUTRAL = context (baselines, partial months, the rest).
PRIMARY, FORECAST, NEUTRAL = "#00729c", "#c8741a", "#98a5af"

# Status colours are reserved for state and always appear next to a text label.
STATUS = {"critical": "#b42318", "warning": "#c8741a", "good": "#2f7d4f", "neutral": "#7b8993"}
INVENTORY_STATUS_COLOR = {
    "Stockout Risk": STATUS["critical"],
    "Reorder": STATUS["warning"],
    "Healthy": STATUS["good"],
    "Overstock": "#7a6a3a",
    "Dead Stock": "#7a6a3a",
    "Discontinued": STATUS["neutral"],
    "Inactive": NEUTRAL,
    "Component": NEUTRAL,
}

INK, INK_2, GRID, AXIS = "#17242e", "#4d5d69", "#e6ebef", "#b9c4cc"
FONT = '"Source Sans", "Segoe UI", system-ui, -apple-system, sans-serif'   # same as style.css

pio.templates["supplymind"] = go.layout.Template(
    layout=dict(
        font=dict(family=FONT, color=INK, size=14),
        colorway=[PRIMARY, FORECAST, NEUTRAL],
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        margin=dict(l=8, r=16, t=8, b=8),
        xaxis=dict(showgrid=False, linecolor=AXIS, tickfont=dict(color=INK_2, size=13), automargin=True,
                   title=dict(font=dict(color=INK_2, size=13))),
        yaxis=dict(gridcolor=GRID, zeroline=False, tickfont=dict(color=INK_2, size=13), automargin=True,
                   title=dict(font=dict(color=INK_2, size=13))),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, xanchor="left",
                    font=dict(color=INK_2, size=13), title=dict(text="")),
        hoverlabel=dict(bgcolor="#ffffff", font=dict(family=FONT, color=INK, size=14), bordercolor=AXIS),
        hovermode="closest",
        bargap=0.35,
        barcornerradius=3,
    )
)
pio.templates.default = "supplymind"


def horizontal_bars(labels, values, text, color=PRIMARY, hover=None, name=None) -> go.Bar:
    """Bars with the value written at the end; `text` is the formatted value."""
    return go.Bar(x=list(values), y=list(labels), orientation="h", text=list(text), textposition="outside",
                  cliponaxis=False, textfont=dict(color=INK, size=13), marker_color=color, name=name,
                  customdata=list(hover) if hover is not None else None,
                  hovertemplate="%{customdata}<extra></extra>" if hover is not None else "%{y}: %{text}<extra></extra>")


def finish_bars(fig: go.Figure, rows: int, series: int = 1, height: int | None = None) -> go.Figure:
    """Size a horizontal bar chart to its rows (or a fixed height) and leave room for the end labels."""
    longest = max((v for t in fig.data for v in t.x if v is not None), default=1)
    fig.update_layout(height=height or 52 + rows * (22 + 16 * series) + (28 if series > 1 else 0), showlegend=series > 1)
    fig.update_xaxes(visible=False, range=[0, (longest or 1) * 1.18])
    fig.update_yaxes(showgrid=False, autorange="reversed", ticksuffix="  ")
    return fig
