"""Export the current view to a self-contained HTML report (and PDF if a
renderer is available).

The HTML path is dependency-light: it stitches Plotly figures (as embedded
HTML) and metric tables into one institutional-looking document. PDF is
best-effort — it tries, in order, ``plotly`` static images via ``kaleido``
wrapped by ``weasyprint``/``pdfkit`` if present, and otherwise returns ``None``
so the caller can offer HTML only.
"""
from __future__ import annotations

import datetime as _dt
import io
from typing import Sequence

import plotly.graph_objects as go

from genie.app import theme

_DISCLAIMER = (
    "Decision-support tool, NOT financial advice. Figures shown may be derived "
    "from mock/sample data while the services layer is being wired."
)


def _figure_html(fig: go.Figure, include_js: bool) -> str:
    """Serialize one figure to an HTML fragment (Plotly.js loaded once)."""
    return fig.to_html(
        full_html=False,
        include_plotlyjs="cdn" if include_js else False,
        config={"displayModeBar": False},
    )


def build_html_report(
    title: str,
    figures: Sequence[go.Figure],
    *,
    summary_rows: Sequence[tuple[str, str]] | None = None,
    subtitle: str | None = None,
) -> str:
    """Assemble a standalone HTML report string.

    Args:
        title: Report title (e.g. "Regime Dashboard").
        figures: Ordered Plotly figures to embed.
        summary_rows: Optional (label, value) pairs rendered as a header table.
        subtitle: Optional subtitle line under the title.

    Returns:
        A complete HTML document as a string.
    """
    now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    summary_html = ""
    if summary_rows:
        cells = "".join(
            f"<tr><td style='color:{theme.SLATE};padding:4px 16px 4px 0'>{k}</td>"
            f"<td style='color:{theme.INK};font-weight:600'>{v}</td></tr>"
            for k, v in summary_rows
        )
        summary_html = f"<table style='margin:12px 0 24px'>{cells}</table>"

    figs_html = []
    for i, fig in enumerate(figures):
        figs_html.append(
            f"<div style='margin:18px 0'>{_figure_html(fig, include_js=(i == 0))}</div>"
        )

    subtitle_html = (
        f"<div style='color:{theme.SLATE};font-size:14px'>{subtitle}</div>"
        if subtitle
        else ""
    )
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<title>Genie — {title}</title>
<style>body{{font-family:{theme.FONT_FAMILY};background:{theme.CANVAS};
  color:{theme.INK};margin:0;padding:32px 40px}}
  h1{{font-size:24px;margin:0}} .footer{{color:{theme.MUTED};font-size:11px;
  margin-top:32px;border-top:1px solid {theme.HAIRLINE};padding-top:12px}}</style>
</head><body>
  <h1>Genie — {title}</h1>{subtitle_html}
  <div style="color:{theme.MUTED};font-size:12px;margin-top:4px">Generated {now}</div>
  {summary_html}
  {''.join(figs_html)}
  <div class="footer">{_DISCLAIMER}</div>
</body></html>"""


def html_bytes(
    title: str,
    figures: Sequence[go.Figure],
    *,
    summary_rows: Sequence[tuple[str, str]] | None = None,
    subtitle: str | None = None,
) -> bytes:
    """Return the HTML report encoded as UTF-8 bytes (ready for download)."""
    return build_html_report(
        title, figures, summary_rows=summary_rows, subtitle=subtitle
    ).encode("utf-8")


def pdf_bytes(
    title: str,
    figures: Sequence[go.Figure],
    *,
    summary_rows: Sequence[tuple[str, str]] | None = None,
    subtitle: str | None = None,
) -> bytes | None:
    """Best-effort PDF render of the report.

    Tries ``weasyprint`` against the generated HTML. Returns ``None`` if no PDF
    renderer is installed so the caller can gracefully offer HTML only.
    """
    html = build_html_report(title, figures, summary_rows=summary_rows, subtitle=subtitle)
    try:  # weasyprint is the preferred pure-python path
        from weasyprint import HTML  # type: ignore

        buf = io.BytesIO()
        HTML(string=html).write_pdf(buf)
        return buf.getvalue()
    except Exception:  # noqa: BLE001 — any failure → no PDF, caller falls back
        return None
