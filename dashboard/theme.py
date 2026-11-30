"""Chart styling for the dashboard: one validated palette, recessive chrome, one axis per chart."""

import plotly.graph_objects as go
import plotly.io as pio

# Categorical slots — fixed order (validated for colour-vision deficiency); never cycled.
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
SEQUENTIAL = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]

# Status colours are reserved for state and always shown with a text label.
STATUS = {"good": "#0aac23", "warning": "#fbb315", "serious": "#f18a59", "critical": "#dc3c3d"}
NEUTRAL = "#9c9c9c"

INVENTORY_STATUS_COLOR = {
    "Stockout Risk": STATUS["critical"],
    "Reorder": STATUS["serious"],
    "Overstock": STATUS["warning"],
    "Dead Stock": STATUS["warning"],
    "Discontinued": NEUTRAL,
    "Healthy": STATUS["good"],
    "Inactive": "#c2c2c2",
    "Component": "#c2c2c2",
}

INK, INK_2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
FONT = '"Source Sans Pro", "Source Sans 3", system-ui, -apple-system, "Segoe UI", sans-serif'  # matches the app font

pio.templates["supplymind"] = go.layout.Template(
    layout=dict(
        font=dict(family=FONT, color=INK, size=13),
        colorway=SERIES,
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        margin=dict(l=10, r=10, t=90, b=10),
        title=dict(font=dict(size=15, color=INK), x=0, xanchor="left", yref="container", y=0.97, yanchor="top"),
        xaxis=dict(showgrid=False, linecolor=AXIS, tickfont=dict(color=INK_2), title=dict(font=dict(color=INK_2))),
        yaxis=dict(gridcolor=GRID, zeroline=False, linecolor=AXIS, tickfont=dict(color=INK_2),
                   title=dict(font=dict(color=INK_2))),
        legend=dict(orientation="h", yref="container", y=0.88, yanchor="top", xanchor="left", x=0,
                    font=dict(color=INK_2), title=dict(text="")),
        hoverlabel=dict(bgcolor="#ffffff", font=dict(family=FONT, color=INK), bordercolor=AXIS),
        hovermode="closest",
        bargap=0.25,
    )
)
pio.templates.default = "supplymind"


def style_bars(fig):
    """Thin bars with a surface-coloured gap; value labels sit outside the bar in text ink."""
    fig.update_traces(marker_line_color="#ffffff", marker_line_width=2, textposition="outside",
                      textfont=dict(color=INK_2), cliponaxis=False, selector=dict(type="bar"))
    return fig


def finish(fig):
    """Final layout pass for every chart: no legend headers, legend only for 2+ series."""
    fig.update_layout(legend_title_text="")
    named = {t.name for t in fig.data if t.showlegend is not False}
    if len(named) < 2 or fig.layout.showlegend is False:
        fig.update_layout(showlegend=False, margin=dict(t=50))

    # Leave room for value labels placed outside the longest bar.
    bars = [t for t in fig.data if t.type == "bar" and t.text is not None or (t.type == "bar" and t.texttemplate)]
    for orientation, axis in (("h", "xaxis"), ("v", "yaxis")):
        values = [v for t in bars if (t.orientation or "v") == orientation
                  for v in (t.x if orientation == "h" else t.y) if v is not None]
        if values:
            fig.update_layout({axis: dict(range=[0, max(values) * 1.15])})
    return fig


def style_lines(fig):
    fig.update_traces(line=dict(width=2), selector=dict(type="scatter"))
    return fig
