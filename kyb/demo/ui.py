"""Shared display primitives for merchant and Risk Operations surfaces."""

import html

import streamlit as st

from kyb.core import OUTCOMES, mask
from kyb.demo.state import FIELDS, SOURCE_FIELDS, duration, local_time

STATUSES = {
    "pending": ("In review queue", "amber"),
    "running": ("Processing", "blue"),
    "review": ("Human review required", "amber"),
    "more_evidence": ("Awaiting merchant evidence", "amber"),
    "resubmit": ("Awaiting replacement", "amber"),
    "rejected": ("Rejected", "red"),
    "error": ("Verification unavailable", "red"),
    "verified": ("Automatically verified", "green"),
    "human_verified": ("Verified by Risk Operations", "green"),
}


def e(value):
    return html.escape(str(value if value is not None and value != "" else "—"), quote=True)


def chip(text, color="dark"):
    return f'<span class="cedar-badge {color}">{e(text)}</span>'


def state(case):
    if case is None:
        return "not_started"
    return "running" if case.job else case.outcome


def status(case):
    return STATUSES.get(state(case), ("Ready to submit", "dark"))


def status_html(case):
    return chip(*status(case))


def heading(title, description=None, badge=""):
    detail = f"<p>{e(description)}</p>" if description else ""
    st.html(f'<div class="cedar-heading"><div><h1>{e(title)}</h1>{detail}</div>{badge}</div>')


def section(title, description=None):
    detail = f"<p>{e(description)}</p>" if description else ""
    st.html(f'<div class="cedar-section"><h2>{e(title)}</h2>{detail}</div>')


def notice(title, detail, *, label=None, color="green", actions=None):
    before = chip(label, color) if label else ""
    content = f"{before}<h2>{e(title)}</h2><p>{e(detail)}</p>"
    if actions is None:
        st.html(f'<div class="cedar-notice {color}">{content}</div>')
        return
    with st.container(key="cedar-action-notice"):
        message, controls = st.columns(2, vertical_alignment="center")
        message.html(f'<div class="cedar-notice-copy {color}">{content}</div>')
        with controls:
            actions()


def pairs(items):
    cells = "".join(f'<div><dt class="cedar-term">{e(label)}</dt><dd class="cedar-value">{e(value)}</dd></div>'
                    for label, value in items)
    st.html(f'<dl class="cedar-kv">{cells}</dl>')


def business_fields(profile):
    pairs([(label, mask(field, profile.get(field))) for field, label in FIELDS.items()])


def table(headers, rows, *, markup=(), modifier=""):
    heads = "".join(f'<th scope="col">{e(label)}</th>' for label in headers)
    body = "".join("<tr>" + "".join(
        f"<td>{value if index in markup else e(value)}</td>" for index, value in enumerate(row)
    ) + "</tr>" for row in rows)
    style = f"cedar-table cedar-table--{e(modifier)}" if modifier else "cedar-table"
    st.html(f'<div class="cedar-table-wrap"><table class="{style}"><thead><tr>{heads}</tr></thead>'
            f'<tbody>{body}</tbody></table></div>')


def activity(items):
    rows = "".join(
        f'<div class="cedar-row"><span class="cedar-dot" aria-hidden="true">•</span>'
        f'<div><strong>{e(title)}</strong><p>{e(detail)}</p></div></div>'
        for title, detail in items
    )
    st.html(f'<div>{rows}</div>')


def finding(title, detail=None, *, badge="", body=""):
    st.html(f'<div class="cedar-finding"><strong>{e(title)}</strong> {badge}'
            + (f'<p>{e(detail)}</p>' if detail else "") + body + "</div>")


def quote(text):
    return f'<div class="cedar-quote">{e(text)}</div>'


def label_for(field):
    return SOURCE_FIELDS.get(field, field.replace("_", " ").title())


def title_case(value):
    return str(value).replace("_", " ").title() if value else "Unknown"


def money(value):
    return f"US${value:.5f}" if isinstance(value, (int, float)) else "Unpriced"


def file_info(intake):
    size = len(intake.original_image or intake.document.data)
    mime = {"application/pdf": "PDF", "image/png": "PNG", "image/jpeg": "JPEG"}[intake.original_mime]
    return f"{mime} · {size / 1024:.0f} KB · {intake.document.pages} page(s)"


def source_image(intake, page, width):
    try:
        st.image(intake.original_image or intake.document.preview(page, 2.5), width=width)
    except (ValueError, RuntimeError, OSError):
        st.warning("This source page could not be rendered.")


def source_view(case):
    intake = case.intake
    doc = intake.document
    page_key = f"demo-source-page-{case.id}"

    def navigate(delta):
        st.session_state[page_key] = min(doc.pages, max(1, st.session_state[page_key] + delta))

    if page_key not in st.session_state:
        st.session_state[page_key] = 1
    with st.container(key="demo-source"):
        if doc.pages == 1:
            description, zoom = st.columns([2.75, 1], gap="small", vertical_alignment="center")
            with description:
                section("Original document", f"Page 1 of 1 · {file_info(intake).split(' · ')[0]}")
        else:
            section("Original document", file_info(intake))
            if doc.pages != len(doc.selected):
                st.caption(f"Model input included {len(doc.selected)} of {doc.pages} pages. The reviewer has the whole upload.")
            previous, page, following, zoom = st.columns([.5, 1.1, .5, 1.15], vertical_alignment="bottom")
            current = st.session_state[page_key]
            previous.button("‹", key=f"prev-{case.id}", help="Previous source page",
                            disabled=current <= 1, on_click=navigate, args=(-1,), width="stretch")
            page.number_input("Page", min_value=1, max_value=doc.pages, step=1, key=page_key)
            following.button("›", key=f"next-{case.id}", help="Next source page",
                             disabled=current >= doc.pages, on_click=navigate, args=(1,), width="stretch")
        scale = zoom.selectbox("Zoom", ["Fit", "125%", "175%"], key=f"zoom-{case.id}")
        current = st.session_state[page_key]
        with st.container(key="demo-paper-fit" if scale == "Fit" else "demo-paper"):
            source_image(intake, current, {"Fit": "stretch", "125%": 660, "175%": 920}[scale])
        st.caption(doc.name)
        if doc.pages > 1:
            with st.expander("Page thumbnails"):
                pages = range(max(1, current - 1), min(doc.pages, current + 1) + 1)
                for column, candidate in zip(st.columns(3), pages):
                    with column:
                        source_image(intake, candidate, 85)
                        st.button(f"Page {candidate}", key=f"thumb-{case.id}-{candidate}",
                                  on_click=set_page, args=(case.id, candidate))

def set_page(case_id, page):
    st.session_state[f"demo-source-page-{case_id}"] = page


def receipt_path(case):
    if not case.run:
        return
    run = case.run
    pairs([
        ("Run or archive ID", run["id"]),
        ("Captured", local_time(run["timestamp"])),
        ("Processing duration", duration(run["latency_ms"] / 1000)),
        ("Original decision", OUTCOMES[run["actual"]]),
    ])
