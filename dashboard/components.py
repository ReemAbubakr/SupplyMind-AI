"""Building blocks shared by every dashboard page."""

import functools
import html
import logging

import streamlit as st

from dashboard import data

log = logging.getLogger(__name__)

# symbol + word: a status is never shown by colour alone
STATE_MARK = {"critical": "▲", "warning": "◆", "good": "●", "neutral": "–"}
STATUS_LABEL = {"Stockout Risk": "▲ Stockout Risk", "Reorder": "◆ Reorder", "Healthy": "● Healthy",
                "Overstock": "■ Overstock", "Dead Stock": "■ Dead Stock", "Discontinued": "– Discontinued",
                "Inactive": "– Inactive", "Component": "– Component"}


def money(value) -> str:
    if value is None or value != value:
        return "Not available"
    for limit, suffix in ((1e6, "M"), (1e3, "K")):
        if abs(value) >= limit:
            return f"${value / limit:,.1f}{suffix}" if abs(value) < 100 * limit else f"${value / limit:,.0f}{suffix}"
    return f"${value:,.0f}"


def number(value, digits: int = 0) -> str:
    return "Not available" if value is None or value != value else f"{value:,.{digits}f}"


def percent(value, digits: int = 0, signed: bool = False) -> str:
    if value is None or value != value:
        return "Not available"
    return f"{value:{'+' if signed else ''}.{digits}%}"


def markdown_text(text: str) -> str:
    """Escape '$' so Streamlit does not read a pair of amounts as a formula."""
    return text.replace("$", "\\$")


def page_header(title: str, subtitle: str) -> None:
    st.markdown(f'<header class="sm-head"><h1>{html.escape(title)}</h1><p>{html.escape(subtitle)}</p></header>',
                unsafe_allow_html=True)


def section(title: str, note: str | None = None) -> None:
    extra = f"<p>{html.escape(note)}</p>" if note else ""
    st.markdown(f'<div class="sm-section"><h2>{html.escape(title)}</h2>{extra}</div>', unsafe_allow_html=True)


def kpis(items: list[dict]) -> None:
    """One row of figures: {label, value, note, state}. `state` adds a mark and colour to the note."""
    cells = []
    for item in items:
        state = item.get("state")
        mark = f'<span aria-hidden="true">{STATE_MARK[state]}</span> ' if state else ""
        cells.append(f'<div class="sm-kpi"><dt>{html.escape(item["label"])}</dt>'
                     f'<dd class="sm-value">{html.escape(item["value"])}</dd>'
                     f'<dd class="sm-note {f"is-{state}" if state else ""}">{mark}{html.escape(item.get("note", ""))}</dd></div>')
    st.markdown(f'<dl class="sm-kpis">{"".join(cells)}</dl>', unsafe_allow_html=True)


def next_actions(items: list[tuple[str, str, str]]) -> None:
    """Up to a handful of (count, what to do, page key) prompts; the page opens with one click."""
    pages = st.session_state.get("_pages", {})
    with st.container(border=True):
        st.markdown('<div class="sm-panel"><h3>Next actions</h3></div>', unsafe_allow_html=True)
        if not items:
            st.markdown("Nothing needs action right now.")
        for count, action, page in items:
            left, right = st.columns([5, 1], vertical_alignment="center")
            left.markdown(f"**{markdown_text(count)}** {markdown_text(action)}")
            if page in pages:
                right.page_link(pages[page], label="Open", icon=":material/arrow_forward:")


def chart(fig, title: str, note: str | None = None, key: str | None = None) -> None:
    """A titled chart panel. theme=None keeps our own template instead of Streamlit's."""
    with st.container(border=True):
        section_note = f"<p>{html.escape(note)}</p>" if note else ""
        st.markdown(f'<div class="sm-panel"><h3>{html.escape(title)}</h3>{section_note}</div>', unsafe_allow_html=True)
        st.plotly_chart(fig, width="stretch", theme=None, key=key or title,
                        config={"displayModeBar": False, "responsive": True})


def table(df, columns: dict, key: str, download: str | None = None, height: int | str = "auto") -> None:
    """A table with readable headers. `columns` maps column -> label or column_config object."""
    if df.empty:
        st.info("Nothing matches these filters. Widen them to see more.", icon=":material/filter_alt_off:")
        return
    view = df[list(columns)].copy()
    for column in ("status", "new_status"):
        if column in view:
            view[column] = view[column].map(STATUS_LABEL).fillna(view[column])
    st.dataframe(view, width="stretch", hide_index=True, column_config=columns, key=key, height=height)
    if download:
        st.download_button("Download as CSV", df[list(columns)].to_csv(index=False).encode("utf-8-sig"), download,
                           "text/csv", key=f"{key}_download", icon=":material/download:")


def guarded(page):
    """Show a clear message instead of a traceback when results are missing or unreadable."""
    @functools.wraps(page)
    def wrapper():
        try:
            page()
        except data.MissingResults as exc:
            st.info(f"**No results for this page yet.** `{exc}` has not been created. Run the pipeline and this "
                    "page fills in by itself:\n\n"
                    "- with the database: `python run_pipeline.py`\n"
                    "- from existing extracts: `python run_pipeline.py --skip-etl --skip-db-load`",
                    icon=":material/hourglass_empty:")
        except (KeyError, ValueError, OSError, data.UnreadableResults) as exc:    # truncated, outdated or locked result file
            log.exception("Page %s could not be rendered", page.__name__)
            st.error("**These results could not be read.** A file may be incomplete, or written by an older version. "
                     "If a pipeline run is in progress, wait for it to finish; otherwise run `python run_pipeline.py` "
                     f"again. Details are in the dashboard log ({type(exc).__name__}).", icon=":material/error:")
    return wrapper
