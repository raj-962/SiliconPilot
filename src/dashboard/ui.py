"""HTML building blocks (cards, tables, pills). Pure string functions; every value is escaped."""
from __future__ import annotations

from html import escape as esc


def page_header(title: str, subtitle: str) -> str:
    return f'<div class="sp-ph"><div class="sp-ph-t">{esc(title)}</div><div class="sp-ph-s">{esc(subtitle)}</div></div>'


def brand() -> str:
    return ('<div class="sp-brand"><div class="sp-logo"><i></i></div><div><div class="sp-bt">SiliconPilot</div>'
            '<div class="sp-bs">Chip layout explorer</div></div></div>')


def kpi(label: str, value: str, note: str = "", unit: str = "", tone: str = "") -> str:
    u = f"<small>{esc(unit)}</small>" if unit else ""
    n = f'<div class="n">{esc(note)}</div>' if note else ""
    return (f'<div class="sp-card sp-kpi"><div class="l"><b class="{tone}"></b>{esc(label)}</div>'
            f'<div class="v">{esc(value)}{u}</div>{n}</div>')


def grid(items: list[str], wide: bool = False, min_px: int | None = None) -> str:
    style = f' style="grid-template-columns:repeat(auto-fit,minmax({int(min_px)}px,1fr))"' if min_px else ""
    return f'<div class="sp-grid{" wide" if wide else ""}"{style}>' + "".join(items) + "</div>"


def hero(title: str, text: str = "", gold: bool = False, text_html: bool = False) -> str:
    body = f'<div class="s">{text if text_html else esc(text)}</div>' if text else ""
    return f'<div class="sp-hero{" gold" if gold else ""}"><div class="t">{esc(title)}</div>{body}</div>'


def note(text_html: str) -> str:
    """A short 'what am I looking at' box. Caller passes trusted, already-escaped HTML."""
    return f'<div class="sp-note">{text_html}</div>'


def heading(title: str, text: str = "") -> str:
    return f'<div class="sp-h">{esc(title)}</div>' + (f'<div class="sp-p">{esc(text)}</div>' if text else "")


def pill(text: str, kind: str = "no") -> str:
    return f'<span class="sp-pill {kind}">{esc(text)}</span>'


def legend(items: list[tuple[str, str]]) -> str:
    return '<div class="sp-legend">' + "".join(
        f'<span><i style="background:{c}"></i>{esc(t)}</span>' if c else f"<span>{esc(t)}</span>" for t, c in items
    ) + "</div>"


def table(rows: list[dict], cols: list[tuple[str, str, str]], highlight: set | None = None, key: str = "") -> str:
    """cols = [(header, row key, align 'l'|'r'|'h')]; align 'h' means the cell value is trusted HTML (pills)."""
    head = "".join(f'<th class="{"r" if a == "r" else ""}">{esc(h)}</th>' for h, _, a in cols)
    body = []
    for r in rows:
        cells = []
        for _, k, a in cols:
            v = r.get(k, "")
            cells.append(f'<td class="{"r" if a == "r" else ""}">{v if a == "h" else esc(str(v))}</td>')
        body.append(f'<tr class="{"hl" if highlight and r.get(key) in highlight else ""}">' + "".join(cells) + "</tr>")
    if not body:
        body = [f'<tr><td colspan="{len(cols)}">Nothing matches these filters.</td></tr>']
    return f'<div class="sp-tw"><table><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


def kv_card(title: str, pairs: list[tuple[str, str]]) -> str:
    inner = "".join(f"<span>{esc(a)}</span><span>{esc(b)}</span>" for a, b in pairs)
    return f'<div class="sp-card"><div class="sp-kvh">{esc(title)}</div><div class="sp-kv">{inner}</div></div>'


def step(n: int, title: str, text: str) -> str:
    return (f'<div class="sp-card sp-step"><div class="n">{n}</div><div class="t">{esc(title)}</div>'
            f'<div class="d">{esc(text)}</div></div>')


def term(name: str, text: str, example: str = "") -> str:
    e = f'<div class="e">{esc(example)}</div>' if example else ""
    return f'<div class="sp-card sp-term"><div class="t">{esc(name)}</div><div class="d">{esc(text)}</div>{e}</div>'


def fmt(v, spec: str = "", dash: str = "-") -> str:
    """Format a number for display; missing values become a dash."""
    try:
        if v is None or v != v:
            return dash
        return format(v, spec)
    except (TypeError, ValueError):
        return str(v)
