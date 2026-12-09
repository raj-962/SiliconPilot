"""Design tokens for light and dark, and the CSS that applies them.

Streamlit's own widgets are themed from .streamlit/config.toml ([theme.light] / [theme.dark]).
Everything we draw ourselves (cards, tables, charts) reads the tokens below, chosen by the
theme Streamlit reports at run time.
"""
from __future__ import annotations

LIGHT = {
    "mode": "light", "bg": "#F3F5F8", "card": "#FFFFFF", "line": "#DDE3EA", "ink": "#15202B", "muted": "#5B6775",
    "pass": "#0B6E6D", "on_pass": "#FFFFFF", "pass_soft": "#E3F2F1", "miss": "#9AA7B5", "miss_cell": "#D9DFE6",
    "on_miss": "#15202B", "gold": "#855F10", "gold_soft": "#FFF8E8", "gold_line": "#E3C27A", "bad": "#B4483D",
    "bad_soft": "#FBECEA", "wash": "#EEF2F6",
}
DARK = {
    "mode": "dark", "bg": "#0E151D", "card": "#16202B", "line": "#2A3745", "ink": "#E8EDF2", "muted": "#9BA9B8",
    "pass": "#38BDB7", "on_pass": "#06231F", "pass_soft": "#143332", "miss": "#6B7B8C", "miss_cell": "#2B3846",
    "on_miss": "#E8EDF2", "gold": "#E5B450", "gold_soft": "#2A2412", "gold_line": "#7A6128", "bad": "#E58A7F",
    "bad_soft": "#3A1F1C", "wash": "#1B2733",
}


def mode() -> str:
    """'dark' or 'light', as reported by the browser through Streamlit; light if unknown."""
    try:
        import streamlit as st
        return "dark" if st.context.theme.type == "dark" else "light"
    except Exception:
        return "light"


def tokens(m: str | None = None) -> dict:
    return DARK if (m or mode()) == "dark" else LIGHT


def css(t: dict) -> str:
    return f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500;12..96,600;12..96,700&family=Instrument+Sans:wght@400;500;600&display=swap');
:root {{ --sp-bg:{t['bg']}; --sp-card:{t['card']}; --sp-line:{t['line']}; --sp-ink:{t['ink']}; --sp-muted:{t['muted']};
  --sp-pass:{t['pass']}; --sp-on-pass:{t['on_pass']}; --sp-pass-soft:{t['pass_soft']}; --sp-miss:{t['miss']};
  --sp-gold:{t['gold']}; --sp-gold-soft:{t['gold_soft']}; --sp-gold-line:{t['gold_line']}; --sp-bad:{t['bad']};
  --sp-bad-soft:{t['bad_soft']}; --sp-wash:{t['wash']}; }}
html, body, .stApp, .stMarkdown, p, li, label, td, th, button, input, textarea, select
  {{ font-family: 'Instrument Sans', 'Segoe UI', system-ui, -apple-system, Helvetica, Arial, sans-serif; }}
.block-container {{ max-width: 1240px; padding: 2.6rem 2.4rem 4rem 2.4rem; }}
[data-testid="stToolbar"] {{ right: 1rem; }}
[data-testid="stDecoration"], footer, .stAppDeployButton, [data-testid="stAppDeployButton"] {{ display: none; }}
.sp-ph {{ margin: 0 0 22px 0; }}
.sp-ph-t {{ font-family: 'Bricolage Grotesque', 'Instrument Sans', sans-serif; font-size: 2rem; font-weight: 600;
  letter-spacing: -0.015em; color: var(--sp-ink); line-height: 1.15; }}
.sp-ph-s {{ color: var(--sp-muted); font-size: 1.05rem; margin-top: 6px; max-width: 70ch; line-height: 1.55; }}
.sp-brand {{ display: flex; align-items: center; gap: 11px; padding: 6px 4px 14px 4px; }}
.sp-logo {{ width: 34px; height: 34px; border-radius: 9px; background: var(--sp-pass); display: grid; place-items: center; }}
.sp-logo i {{ width: 16px; height: 16px; border: 2.5px solid var(--sp-on-pass); border-radius: 3px; position: relative; }}
.sp-logo i::after {{ content: ''; position: absolute; inset: 3px; background: var(--sp-on-pass); border-radius: 1px; }}
.sp-bt {{ font-family: 'Bricolage Grotesque', sans-serif; font-weight: 600; font-size: 1.2rem; color: var(--sp-ink); line-height: 1.1; }}
.sp-bs {{ font-size: .82rem; color: var(--sp-muted); margin-top: 2px; }}
.sp-grid {{ display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); margin: 0 0 20px 0; }}
.sp-grid.wide {{ grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); }}
.sp-card {{ background: var(--sp-card); border: 1px solid var(--sp-line); border-radius: 14px; padding: 18px 20px; }}
.sp-card.flat {{ background: var(--sp-wash); }}
.sp-kpi .l {{ color: var(--sp-muted); font-size: .95rem; display: flex; align-items: center; gap: 8px; }}
.sp-kpi .l b {{ width: 9px; height: 9px; border-radius: 50%; background: var(--sp-pass); display: inline-block; }}
.sp-kpi .l b.g {{ background: var(--sp-gold); }} .sp-kpi .l b.m {{ background: var(--sp-miss); }}
.sp-kpi .v {{ font-family: 'Bricolage Grotesque', sans-serif; font-size: 2.15rem; font-weight: 600; color: var(--sp-ink);
  line-height: 1.15; margin: 6px 0 2px 0; font-variant-numeric: tabular-nums; }}
.sp-kpi .v small {{ font-size: 1rem; font-weight: 500; color: var(--sp-muted); margin-left: 4px; }}
.sp-kpi .n {{ color: var(--sp-muted); font-size: .9rem; line-height: 1.4; }}
.sp-hero {{ background: var(--sp-card); border: 1px solid var(--sp-line); border-left: 6px solid var(--sp-pass);
  border-radius: 14px; padding: 26px 30px; margin: 0 0 20px 0; }}
.sp-hero.gold {{ background: var(--sp-gold-soft); border-color: var(--sp-gold-line); border-left: 6px solid var(--sp-gold); }}
.sp-hero .t {{ font-family: 'Bricolage Grotesque', sans-serif; font-size: 1.95rem; font-weight: 600; line-height: 1.22;
  color: var(--sp-ink); max-width: 44ch; letter-spacing: -0.01em; }}
.sp-hero .s {{ color: var(--sp-muted); font-size: 1.05rem; margin-top: 10px; max-width: 64ch; line-height: 1.55; }}
.sp-hero code {{ font-size: .88rem; }}
.sp-note {{ background: var(--sp-wash); border-radius: 12px; padding: 14px 18px; margin: 0 0 16px 0; color: var(--sp-ink);
  font-size: 1rem; line-height: 1.6; border-left: 4px solid var(--sp-miss); }}
.sp-note b.k {{ color: var(--sp-pass); }}
.sp-h {{ font-family: 'Bricolage Grotesque', sans-serif; font-size: 1.25rem; font-weight: 600; color: var(--sp-ink);
  margin: 26px 0 4px 0; letter-spacing: -0.01em; }}
.sp-p {{ color: var(--sp-muted); font-size: 1rem; line-height: 1.6; max-width: 72ch; margin: 0 0 12px 0; }}
.sp-legend {{ display: flex; flex-wrap: wrap; gap: 20px; color: var(--sp-muted); font-size: .95rem; margin: 0 0 8px 0; }}
.sp-legend i {{ display: inline-block; width: 13px; height: 13px; border-radius: 4px; margin-right: 8px; vertical-align: -2px; }}
.sp-pill {{ display: inline-block; padding: 2px 11px; border-radius: 999px; font-size: .85rem; font-weight: 600; white-space: nowrap; }}
.sp-pill.ok {{ background: var(--sp-pass-soft); color: var(--sp-pass); }}
.sp-pill.no {{ background: var(--sp-wash); color: var(--sp-muted); }}
.sp-pill.gold {{ background: var(--sp-gold-soft); color: var(--sp-gold); border: 1px solid var(--sp-gold-line); }}
.sp-pill.bad {{ background: var(--sp-bad-soft); color: var(--sp-bad); }}
.sp-tw {{ overflow-x: auto; border: 1px solid var(--sp-line); border-radius: 12px; background: var(--sp-card); margin: 6px 0 14px 0; }}
.sp-tw table {{ border-collapse: collapse; width: 100%; font-size: .93rem; }}
.sp-tw th {{ text-align: left; font-weight: 600; color: var(--sp-muted); font-size: .88rem; padding: 11px 10px;
  border-bottom: 1px solid var(--sp-line); background: var(--sp-wash); white-space: nowrap; position: sticky; top: 0; }}
.sp-tw td {{ padding: 10px 10px; border-bottom: 1px solid var(--sp-line); color: var(--sp-ink); white-space: nowrap;
  font-variant-numeric: tabular-nums; }}
.sp-tw tr:last-child td {{ border-bottom: none; }}
.sp-tw tr.hl td {{ background: var(--sp-gold-soft); }}
.sp-tw .r {{ text-align: right; }} .sp-tw th.r {{ text-align: right; }}
.sp-tw tbody tr:hover td {{ background: var(--sp-wash); }}
.sp-step {{ position: relative; padding-top: 22px; }}
.sp-step .n {{ position: absolute; top: -14px; left: 18px; width: 30px; height: 30px; border-radius: 50%; background: var(--sp-pass);
  color: var(--sp-on-pass); font-weight: 700; display: grid; place-items: center; font-size: .95rem; }}
.sp-step .t, .sp-term .t {{ font-weight: 600; font-size: 1.05rem; color: var(--sp-ink); margin-bottom: 4px; }}
.sp-step .d, .sp-term .d {{ color: var(--sp-muted); font-size: .97rem; line-height: 1.55; }}
.sp-term .e {{ color: var(--sp-ink); font-size: .92rem; margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--sp-line); }}
.sp-kv {{ display: grid; grid-template-columns: 1fr auto; gap: 8px 16px; font-size: .97rem; }}
.sp-kv span:nth-child(odd) {{ color: var(--sp-muted); }} .sp-kv span:nth-child(even) {{ color: var(--sp-ink); font-weight: 600;
  text-align: right; font-variant-numeric: tabular-nums; }}
.sp-kvh {{ font-weight: 600; color: var(--sp-ink); margin-bottom: 10px; font-size: 1.02rem; }}
[class*="st-key-card"] {{ background: var(--sp-card); border-radius: 14px; padding: 8px 12px 4px 12px; }}
button[role="tab"] {{ font-size: 1.02rem; padding: 10px 16px; }}
[data-testid="stSidebarNav"] a, [data-testid="stSidebarNavLink"] {{ border-radius: 10px; }}
@media (max-width: 760px) {{ .block-container {{ padding: 1.4rem 1rem 3rem 1rem; }} .sp-ph-t {{ font-size: 1.6rem; }}
  .sp-hero .t {{ font-size: 1.5rem; }} }}
</style>
"""
