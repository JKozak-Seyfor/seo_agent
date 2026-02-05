# streamlit_app.py
# Streamlit UI -> POST JSON to a Make webhook (Agent 0 input)
#
# Run:
#   pip install streamlit requests
#   streamlit run streamlit_app.py

from __future__ import annotations

import json
import re
from typing import List

import requests
import streamlit as st


INTENT_OPTIONS = [
    "informational",
    "commercial",
    "transactional",
    "navigational",
    "other",
]

TONE_OPTIONS = [
    "neutral",
    "professional",
    "casual",
    "expert",
]

LANGUAGE_PLACEHOLDER = 'e.g. "en" or "cs"'


def parse_seed_links(text: str) -> List[str]:
    """
    Accepts:
      - one URL per line, or
      - comma-separated, or
      - whitespace-separated
    Returns a cleaned list, preserving order and removing empties/duplicates.
    """
    if not text or not text.strip():
        return []

    # Split on newlines, commas, or semicolons
    raw = re.split(r"[\n,;]+", text.strip())
    cleaned: List[str] = []
    seen = set()
    for item in raw:
        item = item.strip()
        if not item:
            continue
        if item not in seen:
            cleaned.append(item)
            seen.add(item)
    return cleaned


def parse_keywords(text: str) -> List[str]:
    """
    Accepts:
      - one keyword per line, or
      - comma-separated, or
      - semicolon-separated
    Returns a cleaned list, preserving order and removing empties/duplicates.
    """
    if not text or not text.strip():
        return []
    raw = re.split(r"[\n,;]+", text.strip())
    cleaned: List[str] = []
    seen = set()
    for item in raw:
        item = item.strip()
        if not item:
            continue
        if item not in seen:
            cleaned.append(item)
            seen.add(item)
    return cleaned


def is_likely_url(s: str) -> bool:
    # Lightweight check (not strict); we avoid being overly strict for demos.
    return bool(re.match(r"^https?://", s, flags=re.IGNORECASE))


def post_to_webhook(webhook_url: str, payload: dict, timeout_s: int = 20) -> requests.Response:
    headers = {"Content-Type": "application/json"}
    return requests.post(webhook_url, headers=headers, data=json.dumps(payload), timeout=timeout_s)


st.set_page_config(page_title="SEO Article Job Sender", layout="centered")
st.title("SEO Article Job → Make Webhook")
st.caption("Fill the form and send a JSON payload to your Make custom webhook (Agent 0 input).")

with st.sidebar:
    st.subheader("Webhook")
    webhook_url = st.text_input(
        "Make webhook URL",
        placeholder="https://hook.make.com/…",
        help="Paste the Custom webhook URL from your Make scenario.",
    )
    st.markdown("---")
    st.subheader("Request settings")
    timeout_s = st.number_input("HTTP timeout (seconds)", min_value=5, max_value=120, value=20, step=1)
    show_payload = st.checkbox("Show JSON payload before sending", value=True)

st.markdown("### Article request")

# Note: replaced single keyword input with a multi-keyword text area.
st.markdown(
    "Enter keywords (one per line or comma-separated). "
    "The first keyword will be used as the primary keyword. "
    "If you prefer, check 'Send full keywords array' to include all keywords explicitly."
)

with st.form("job_form", clear_on_submit=False):
    keywords_text = st.text_area(
        "keywords (one per line or comma-separated)",
        placeholder="Primary keyword on first line, optional secondary keywords on following lines or comma-separated.",
        height=100,
    )

    send_full_array = st.checkbox("Send full keywords array (include `keywords` array in payload)", value=False)

    # Legacy single-line inputs (kept for compatibility and clarity)
    language = st.text_input("language (string)", placeholder=LANGUAGE_PLACEHOLDER)
    audience = st.text_input("audience (string)", placeholder="e.g. SMB accountants, developers, marketers…")

    col1, col2 = st.columns(2)
    with col1:
        tone = st.selectbox("tone (string)", options=TONE_OPTIONS, index=0)
    with col2:
        intent = st.selectbox("intent (string)", options=INTENT_OPTIONS, index=0)

    length_words = st.number_input("length_words (number)", min_value=100, max_value=10000, value=1200, step=50)

    brand_notes = st.text_area(
        "brand_notes (string)",
        placeholder="Any constraints, style guidance, must-include points, banned claims, product names, etc.",
        height=120,
    )

    seed_links_text = st.text_area(
        "seed_links (array of strings, optional)",
        placeholder="Paste URLs (one per line) or comma-separated.\nExample:\nhttps://example.com/page-1\nhttps://example.com/page-2",
        height=120,
    )

    submitted = st.form_submit_button("Send to webhook")

# Parse keywords & seed links
keywords = parse_keywords(keywords_text)
seed_links = parse_seed_links(seed_links_text)

# Build payload keyword fields (Fix A behavior: if send_full_array is True, include ONLY `keywords` array;
# otherwise include `keyword` (primary) and optional `secondary_keywords`)
payload_keyword_fields = {}
if keywords:
    if send_full_array:
        payload_keyword_fields["keywords"] = keywords
    else:
        # backwards-compatible: primary keyword + optional secondary_keywords
        payload_keyword_fields["keyword"] = keywords[0]
        if len(keywords) > 1:
            payload_keyword_fields["secondary_keywords"] = keywords[1:]
else:
    # no keywords entered; keep keyword empty (Agent 0 validation will catch this)
    if not send_full_array:
        payload_keyword_fields["keyword"] = ""
    else:
        payload_keyword_fields["keywords"] = []

# Build payload
# NOTE: include primary keyword only when not using full-array mode (Fix A)
payload = {
    **({"keywords": payload_keyword_fields.get("keywords")} if send_full_array else {}),
    **({"keyword": payload_keyword_fields.get("keyword")} if not send_full_array else {}),
    "language": language.strip() if language else "",
    "audience": audience.strip() if audience else "",
    "tone": tone,
    "length_words": int(length_words),
    "intent": intent,
    "brand_notes": brand_notes.strip() if brand_notes else "",
}

# attach secondary_keywords only when not using full-array mode
if not send_full_array and "secondary_keywords" in payload_keyword_fields:
    payload["secondary_keywords"] = payload_keyword_fields["secondary_keywords"]

if seed_links:
    payload["seed_links"] = seed_links

# UX: preflight warnings and validation
errors: List[str] = []
if submitted:
    if not webhook_url or not webhook_url.strip():
        errors.append("Webhook URL is required (paste it in the sidebar).")
    # validation depends on mode
    if send_full_array:
        if not payload.get("keywords"):
            errors.append("At least one keyword is required in keywords array (enter at least one keyword).")
    else:
        if not payload.get("keyword"):
            errors.append("keyword is required (enter at least one keyword).")
    if not payload["language"]:
        errors.append("language is required.")
    # Optional gentle check for links
    bad_links = [u for u in seed_links if not is_likely_url(u)]
    if bad_links:
        st.warning(
            "Some seed_links don't look like http(s) URLs. They'll still be sent, but you may want to fix them:\n"
            + "\n".join(f"- {u}" for u in bad_links)
        )

    if errors:
        for e in errors:
            st.error(e)

    if show_payload:
        st.markdown("### Payload preview")
        st.code(json.dumps(payload, indent=2, ensure_ascii=False), language="json")

    if not errors:
        try:
            with st.spinner("Sending…"):
                resp = post_to_webhook(webhook_url.strip(), payload, timeout_s=int(timeout_s))

            st.markdown("### Result")
            st.write(f"HTTP status: **{resp.status_code}**")

            # Try to show JSON response if possible, otherwise text
            content_type = resp.headers.get("Content-Type", "")
            if "application/json" in content_type.lower():
                try:
                    st.json(resp.json())
                except Exception:
                    st.text(resp.text)
            else:
                # Make webhooks often return empty or plain text; show whatever we got.
                if resp.text.strip():
                    st.text(resp.text)
                else:
                    st.info("No response body (this is common for webhooks).")

        except requests.exceptions.RequestException as ex:
            st.error(f"Request failed: {ex}")
