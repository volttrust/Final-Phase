"""Operator dashboard.  streamlit run src/volttrust/agent/dashboard.py
Talks to the FastAPI backend+ Sharing a card needs the operator's explicit confirmation."""
import json
import os
import urllib.error
import urllib.request

import streamlit as st

API = os.environ.get("VOLTTRUST_API", "http://127.0.0.1:8000")
COORDINATED_MIN = 3
LABELS = {"small": "Small", "medium": "Medium", "large": "Large"}
SHAPE_TXT = {"ramp": "Ramp (gradual)", "step": "Step (abrupt)", "spike": "Spike (short)"}


def call(path, body=None):
    req = urllib.request.Request(API + path, json.dumps(body).encode() if body is not None else None,
                                 {"Content-Type": "application/json"},
                                 method="POST" if body is not None else "GET")
    try:
        return json.loads(urllib.request.urlopen(req, timeout=120).read())
    except urllib.error.HTTPError as e:
        st.error(f"Backend error {e.code}: {e.read().decode(errors='replace')[:300]}")
        st.stop()
    except urllib.error.URLError:
        st.error(f"Cannot reach the backend at {API}. Start uvicorn first.")
        st.stop()


def chips(items, color="blue"):
    return " ".join(f":{color}-background[{i}]" for i in items) or "none"


def show_card(card, seen_at):
    st.subheader("Pattern card")
    with st.container(border=True):
        c1, c2 = st.columns(2)
        c1.metric("Attack type", str(card.get("attack_type", "unknown")).capitalize())
        c2.metric("Shape", SHAPE_TXT.get(card.get("shape"), str(card.get("shape", "unknown"))))
        st.markdown("**Signals:** " + chips(card.get("signals") or [], "blue"))
        d1, d2, d3 = st.columns(3)
        d1.metric("Size", LABELS.get(card.get("size_bucket"), "-"))
        d2.metric("Duration", LABELS.get(card.get("duration_bucket"), "-"))
        d3.metric("Meters affected", LABELS.get(card.get("meters_bucket"), "-"))

    st.subheader("Network evidence")
    st.progress(min(seen_at / COORDINATED_MIN, 1.0),
                text=f"Seen at {seen_at} other neighborhood(s). {COORDINATED_MIN} or more flags a possible coordinated attack.")


st.set_page_config(page_title="VoltTrust", layout="centered")
st.title("VoltTrust: investigation assistant")
alerts = call("/alerts")
aid = st.selectbox("Alert", [a["alert_id"] for a in alerts])
if st.button("Investigate", type="primary"):
    st.session_state["result"] = call(f"/investigate/{aid}", {})
    st.session_state["aid"] = aid

r = st.session_state.get("result")
if r:
    show_card(r["card"], r["seen_at"])

    st.subheader("Explanation")
    st.info(r["explanation"])
    st.caption(f"Written by: {r['explanation_source']} (no AI model). Similar past cases: {r['similar_cases']}")

    st.subheader("Proposal (needs your decision)")
    (st.warning if r["analysis"]["coordinated_flag"] else st.success)(r["proposal"]["action"])
    for note in r["analysis"].get("pattern_notes", []):
        st.write("- " + note)

    with st.expander("What leaves this node, and what stays"):
        st.markdown("**Shared only if you confirm:** the card fields above (coarse buckets, signed).")
        st.markdown("**Never shared:** raw readings, meter identities, times, the grid map, the full decision log.")
        st.json(r["card"])
    with st.expander("Audit log (hashes only leave the node)"):
        st.code("\n".join(r["log_hashes"]) or "empty")

    ok = st.checkbox("I (STEG operator) confirm this is a real event and approve sharing the card")
    if st.button("Share card with network", disabled=not ok):
        out = call("/cards/export", {"alert_id": st.session_state["aid"], "operator_confirmed": True})
        st.success("Card exported and signed.")
        st.json(out)
