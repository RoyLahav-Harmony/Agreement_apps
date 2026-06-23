"""
agreement_tool.py

Loads two annotated JSON files from the contact-discovery annotation platform,
displays each conversation alongside both annotators' labels, and highlights
agreements and disagreements.

Only conversations labeled by BOTH annotators are shown.

Usage:
    streamlit run agreement_tool.py
"""

import json
import html as _html
import pandas as pd
import altair as alt
import streamlit as st
from pymongo import MongoClient

@st.cache_resource
def _get_mongo_client():
    client = MongoClient(st.secrets["mongodb"]["uri"], serverSelectionTimeoutMS=5000)
    client.admin.command("ping")
    return client

def _list_annotation_projects():
    try:
        return sorted(_get_mongo_client()["roy's_projects"].list_collection_names())
    except Exception:
        return []

def _load_project_annotations(project_name):
    try:
        return list(_get_mongo_client()["roy's_projects"][project_name].find(
            {"Labels": {"$exists": True, "$ne": None}}, {"_id": 0}
        ))
    except Exception:
        return []

st.set_page_config(page_title="Agreement Tool", layout="wide", page_icon="🤝")

# ── CSS ───────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');
html, body, [class*="css"], .stApp { font-family: 'Inter', sans-serif !important; }
#MainMenu { visibility: hidden; }
footer    { visibility: hidden; }
[data-testid="stToolbar"]    { display: none; }
[data-testid="stDecoration"] { display: none; }
.stApp { background-color: #F1F5F9; }
.stApp p, .stApp li, .stApp span, .stApp label,
.stApp div, .stApp h1, .stApp h2, .stApp h3, .stApp h4 { color: #0F172A; }
hr { border-color: #E2E8F0 !important; margin: 0.6rem 0; }

/* ── Buttons ── */
.stApp .stButton > button,
.stApp .stButton > button:hover,
.stApp .stButton > button:disabled,
.stApp .stButton > button:focus {
    background-color: #93C5FD !important;
    color: #1E3A5F !important;
    border: none !important;
    border-radius: 6px !important;
    opacity: 1 !important;
}

/* ── File uploaders ── */
[data-testid="stFileUploader"],
[data-testid="stFileUploaderDropzone"] {
    background-color: #DBEAFE !important;
    border-color: #93C5FD !important;
    border-radius: 8px !important;
}
[data-testid="stFileUploaderDropzone"] * { color: #1E3A5F !important; }
[data-testid="stFileUploaderDropzone"] button,
[data-testid="stFileUploaderDropzone"] button * {
    background-color: #93C5FD !important;
    color: #1E3A5F !important;
}

/* ── Number input (jump-to / chat counter) ── */
.stApp input[type="number"] {
    background-color: #DBEAFE !important;
    border-color: #93C5FD !important;
    color: #1E3A5F !important;
    border-radius: 6px !important;
}

/* ── Selectboxes ── */
[data-baseweb="select"] > div {
    background: #EFF6FF !important;
    border-color: #93C5FD !important;
}
[data-baseweb="select"] * {
    color: #0F172A !important;
    background-color: transparent !important;
}
[data-baseweb="popover"] * {
    color: #0F172A !important;
    background-color: #EFF6FF !important;
}
[data-baseweb="popover"] li:hover {
    background-color: #DBEAFE !important;
}

.turn-reply {
    background: #EFF6FF; border: 1px solid #BFDBFE;
    border-left: 4px solid #2563EB; border-radius: 8px;
    padding: 10px 14px; margin-bottom: 8px;
}
.turn-assistant {
    background: #F8FAFC; border: 1px solid #E2E8F0;
    border-left: 4px solid #94A3B8; border-radius: 8px;
    padding: 10px 14px; margin-bottom: 8px;
}
.turn-label { font-size: 0.72rem; font-weight: 600; text-transform: uppercase;
               letter-spacing: 0.06em; margin-bottom: 5px; }
.reply-label { color: #2563EB; }
.asst-label  { color: #94A3B8; }

.contact-header {
    background: #F1F5F9; border-radius: 6px; padding: 6px 10px;
    margin: 10px 0 6px; font-size: 0.78rem; font-weight: 700;
    color: #334155; text-transform: uppercase; letter-spacing: 0.05em;
}
.badge-agree    { background:#D1FAE5; color:#065F46; border:1px solid #6EE7B7;
                  border-radius:4px; padding:2px 8px; font-size:0.72rem; font-weight:600; }
.badge-disagree { background:#FEE2E2; color:#991B1B; border:1px solid #FCA5A5;
                  border-radius:4px; padding:2px 8px; font-size:0.72rem; font-weight:600; }
.summary-bar {
    background: white; border: 1px solid #E2E8F0; border-radius: 10px;
    padding: 10px 14px; margin-bottom: 12px;
}

/* ── Dataframe / chart element toolbar ── */
[data-testid="stElementToolbar"],
[data-testid="stElementToolbar"] > div,
.stElementToolbar,
.stElementToolbar > div {
    background-color: #BFDBFE !important;
    border: 1px solid #93C5FD !important;
    border-radius: 6px !important;
}
[data-testid="stElementToolbarButton"],
.stElementToolbar button {
    background-color: #BFDBFE !important;
    color: #1E3A5F !important;
}
[data-testid="stElementToolbarButton"] svg,
.stElementToolbar button svg {
    fill: #1E3A5F !important;
    stroke: #1E3A5F !important;
}
</style>
""", unsafe_allow_html=True)

# ── Helpers ───────────────────────────────────────────────────────────────────

def _fmt(val):
    if val is None:
        return "—"
    if val == "N/A":
        return "N/A"
    if isinstance(val, bool):
        return str(val)
    if isinstance(val, list):
        return "[ ]" if not val else f"[{', '.join(str(v) for v in val)}]"
    if isinstance(val, str):
        return val if val.strip() else "—"
    return str(val)

def _eq(a, b):
    def _norm(v):
        if v is None or v == [] or v == "":
            return "__EMPTY__"
        return v
    return _norm(a) == _norm(b)

def _extract_fields(speaker_dict):
    """Return a flat dict of the six comparable fields from one speaker annotation."""
    if not speaker_dict or speaker_dict == "N/A":
        return {}
    fname_raw = speaker_dict.get("Fname", ["", []])
    lname_raw = speaker_dict.get("Lname", ["", []])
    return {
        "First name":          fname_raw[0]  if isinstance(fname_raw, list) else fname_raw,
        "First name turns":    fname_raw[1]  if isinstance(fname_raw, list) and len(fname_raw) > 1 else fname_raw,
        "Last name":           lname_raw[0]  if isinstance(lname_raw, list) else lname_raw,
        "Last name turns":     lname_raw[1]  if isinstance(lname_raw, list) and len(lname_raw) > 1 else lname_raw,
        "Speaker is contact":  speaker_dict.get("contact_is_speaker"),
        "Intro includes name": speaker_dict.get("intro_includes_name"),
        "Intro excludes name": speaker_dict.get("intro_doesnt_include_name"),
        "Name known":          speaker_dict.get("contact_name_known"),
    }

def _norm_name_str(raw):
    """Return the first name string from Fname/Lname data, or None if N/A."""
    if not raw or raw == "N/A":
        return None
    if isinstance(raw, list) and raw:
        return raw[0][0] if isinstance(raw[0], list) else raw[0]
    return None

def _norm_turns(raw):
    """Return a sorted list of turn ints from a turn-range field, or None if N/A."""
    if raw is None or raw == "N/A":
        return None
    if isinstance(raw, list):
        return sorted([v for v in raw if isinstance(v, int)])
    return None

def _name_turns(raw):
    """Return the turns list from the first Fname/Lname entry, or None if N/A."""
    if not raw or raw == "N/A":
        return None
    if isinstance(raw, list) and raw:
        turns = raw[0][1] if isinstance(raw[0], list) and len(raw[0]) > 1 else (raw[1] if len(raw) > 1 else [])
        return _norm_turns(turns)
    return None

def _agreement_pct(labels_a, labels_b):
    total = agrees = 0
    for sp_key in set(list(labels_a.keys()) + list(labels_b.keys())):
        fa = _extract_fields(labels_a.get(sp_key, {}))
        fb = _extract_fields(labels_b.get(sp_key, {}))
        for field in set(list(fa.keys()) + list(fb.keys())):
            total += 1
            if _eq(fa.get(field), fb.get(field)):
                agrees += 1
    return (agrees / total * 100) if total else 100.0

# ── Data source ───────────────────────────────────────────────────────────────

st.markdown("## 🤝 Agreement Tool")

source_mode = st.radio(
    "Load from:", ["📂 Upload a file", "☁️ MongoDB project"],
    horizontal=True, label_visibility="collapsed",
)

data = None

if source_mode == "📂 Upload a file":
    uploaded = st.file_uploader(
        "Upload combined annotated JSON", type="json",
        label_visibility="collapsed",
    )
    if uploaded and st.session_state.get("_ag_file") != uploaded.name:
        data = json.load(uploaded)
        st.session_state["_ag_file"] = uploaded.name
        st.session_state.pop("_ag_by_annotator", None)
    elif not uploaded:
        st.info("Upload a combined annotated JSON file to begin.")
        st.stop()

else:
    projects = _list_annotation_projects()
    if not projects:
        st.warning("No annotation projects found in MongoDB.")
        st.stop()
    selected_project = st.selectbox("Select project", options=projects)
    if st.button("⬇️ Load from MongoDB", type="primary"):
        with st.spinner(f"Loading '{selected_project}' from MongoDB…"):
            data = _load_project_annotations(selected_project)
        if not data:
            st.error(f"No labeled annotations found in '{selected_project}'.")
            st.stop()
        st.session_state["_ag_file"] = f"mongodb:{selected_project}"
        st.session_state.pop("_ag_by_annotator", None)
    elif "_ag_by_annotator" not in st.session_state:
        st.info("Select a project and click Load to begin.")
        st.stop()

# ── Load & split by annotator ─────────────────────────────────────────────────

if data is not None:
    by_annotator = {}
    for conv in data:
        ann = conv.get("annotator", "unknown")
        cid = conv.get("chat_id")
        if cid:
            by_annotator.setdefault(ann, {})[cid] = conv
    st.session_state["_ag_by_annotator"] = by_annotator
    st.session_state["_ag_idx"]          = 0

by_annotator = st.session_state["_ag_by_annotator"]
annotators   = sorted(by_annotator.keys())

if len(annotators) < 2:
    st.warning(f"Only one annotator found ({annotators[0] if annotators else '—'}). Need at least two to compare.")
    st.stop()

# ── Annotator selection ───────────────────────────────────────────────────────

sc1, sc2 = st.columns(2)
name_a = sc1.selectbox("Annotator 1", annotators, index=0, key="sel_a")
name_b = sc2.selectbox("Annotator 2", [a for a in annotators if a != name_a],
                        index=0, key="sel_b")

map_a = by_annotator[name_a]
map_b = by_annotator[name_b]

both = sorted([
    cid for cid in map_a
    if cid in map_b
    and "Labels" in map_a[cid]
    and "Labels" in map_b[cid]
])
n_total = len(both)

total_a = sum(1 for c in map_a.values() if "Labels" in c)
total_b = sum(1 for c in map_b.values() if "Labels" in c)
st.caption(
    f"{name_a}: {total_a} labeled  ·  "
    f"{name_b}: {total_b} labeled  ·  "
    f"Both labeled: **{n_total}**"
)

if n_total == 0:
    st.warning(f"No conversations are labeled by both {name_a} and {name_b}.")
    st.stop()

# ── Tabs ──────────────────────────────────────────────────────────────────────

tab_review, tab_stats = st.tabs(["📋 Review", "📊 Statistics"])

# ── TAB 1: Review ─────────────────────────────────────────────────────────────

with tab_review:

    # Navigation
    idx = max(0, min(st.session_state.get("_ag_idx", 0), n_total - 1))

    nc1, nc2, nc3, nc4 = st.columns([1, 2, 2, 1])
    if nc1.button("← Prev", disabled=(idx == 0), use_container_width=True):
        st.session_state["_ag_idx"] = idx - 1
        st.rerun()
    nc2.markdown(
        f"<div style='text-align:center;padding-top:6px'>"
        f"Conversation <b>{idx + 1}</b> / <b>{n_total}</b></div>",
        unsafe_allow_html=True,
    )
    jump = nc3.number_input(
        "Jump to", min_value=1, max_value=n_total,
        value=idx + 1, step=1, label_visibility="collapsed",
    )
    if int(jump) - 1 != idx:
        st.session_state["_ag_idx"] = int(jump) - 1
        st.rerun()
    if nc4.button("Next →", disabled=(idx == n_total - 1), use_container_width=True):
        st.session_state["_ag_idx"] = idx + 1
        st.rerun()

    # Current conversation data
    cid      = both[idx]
    conv_a   = map_a[cid]
    conv_b   = map_b[cid]
    turns    = conv_a.get("turns", [])
    labels_a = conv_a.get("Labels", {})
    labels_b = conv_b.get("Labels", {})

    pct       = _agreement_pct(labels_a, labels_b)
    badge_cls = "badge-agree" if pct >= 80 else "badge-disagree"

    st.markdown(
        f'<div class="summary-bar">'
        f'<code style="font-size:0.75rem">{cid}</code>'
        f'&emsp;<span class="{badge_cls}">{pct:.0f}% agreement</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

    left, right = st.columns([1.2, 1], gap="large")

    with left:
        st.markdown("**Conversation**")
        with st.container(height=680):
            for turn in turns:
                key      = list(turn.keys())[0]
                text     = turn[key]
                is_reply = key.startswith("reply ")
                label_tag = f"Reply {key.split(' ', 1)[1]}" if is_reply else "Agent"
                css       = "turn-reply" if is_reply else "turn-assistant"
                lbl_cls   = "reply-label" if is_reply else "asst-label"
                st.markdown(
                    f'<div class="{css}">'
                    f'<div class="turn-label {lbl_cls}">{label_tag}</div>'
                    f'{_html.escape(str(text))}</div>',
                    unsafe_allow_html=True,
                )

    with right:
        st.markdown("**Annotation Comparison**")

        all_sp_keys = sorted(
            set(list(labels_a.keys()) + list(labels_b.keys())),
            key=lambda k: int(k.split(" ")[1]) if len(k.split(" ")) > 1 and k.split(" ")[1].isdigit() else 0,
        )

        if not all_sp_keys:
            st.info("No speaker annotations found in either file.")
        else:
            with st.container(height=680):
                for sp_key in all_sp_keys:
                    sp_num = sp_key.split(" ")[-1]
                    sa = labels_a.get(sp_key)
                    sb = labels_b.get(sp_key)
                    fa = _extract_fields(sa)
                    fb = _extract_fields(sb)

                    st.markdown(
                        f'<div class="contact-header">Contact {sp_num}</div>',
                        unsafe_allow_html=True,
                    )

                    hc1, hc2, hc3, hc4 = st.columns([2, 3, 3, 0.7])
                    hc1.markdown("<small><b>Field</b></small>", unsafe_allow_html=True)
                    hc2.markdown(f"<small><b>{name_a}</b></small>", unsafe_allow_html=True)
                    hc3.markdown(f"<small><b>{name_b}</b></small>", unsafe_allow_html=True)
                    hc4.markdown("<small><b>✓</b></small>", unsafe_allow_html=True)

                    st.markdown("<hr/>", unsafe_allow_html=True)

                    all_fields = list(fa.keys()) or list(fb.keys())
                    for field in all_fields:
                        val_a  = fa.get(field)
                        val_b  = fb.get(field)
                        agreed = _eq(val_a, val_b)
                        colour = "#065F46" if agreed else "#991B1B"
                        icon   = "✅" if agreed else "❌"

                        rc1, rc2, rc3, rc4 = st.columns([2, 3, 3, 0.7])
                        rc1.markdown(
                            f"<small style='color:#475569'><b>{field}</b></small>",
                            unsafe_allow_html=True,
                        )
                        rc2.markdown(
                            f"<small style='color:{colour}'>{_html.escape(_fmt(val_a))}</small>",
                            unsafe_allow_html=True,
                        )
                        rc3.markdown(
                            f"<small style='color:{colour}'>{_html.escape(_fmt(val_b))}</small>",
                            unsafe_allow_html=True,
                        )
                        rc4.markdown(icon)

                    if sa is None:
                        st.caption(f"⚠ {name_a} did not annotate this contact")
                    elif sb is None:
                        st.caption(f"⚠ {name_b} did not annotate this contact")

                    st.markdown("---")

# ── TAB 2: Statistics ─────────────────────────────────────────────────────────

with tab_stats:

    # ── Accumulate all data in one pass ───────────────────────────────────────
    field_disagree = {}
    field_total    = {}

    # Name presence counters: {field: {outcome: count}}
    NAME_FIELDS = {"First name": "Fname", "Last name": "Lname"}
    name_presence = {f: {"agree": 0, "differ": 0, f"{name_a}_only": 0,
                         f"{name_b}_only": 0, "both_na": 0} for f in NAME_FIELDS}

    # Turn bias counters: {field: {outcome: count}}
    TURN_FIELDS = ["First name turns", "Last name turns",
                   "Speaker is contact", "Intro includes name", "Intro excludes name"]
    turn_bias = {f: {f"{name_a}_earlier": 0, f"{name_b}_earlier": 0,
                     f"{name_a}_wider": 0, f"{name_b}_wider": 0,
                     f"{name_a}_only": 0, f"{name_b}_only": 0,
                     "agree": 0, "both_na": 0, "total": 0} for f in TURN_FIELDS}

    for cid in both:
        la = map_a[cid]["Labels"]
        lb = map_b[cid]["Labels"]
        for sp_key in set(list(la.keys()) + list(lb.keys())):
            sa = la.get(sp_key, {}) or {}
            sb = lb.get(sp_key, {}) or {}
            fa = _extract_fields(sa)
            fb = _extract_fields(sb)

            # Overall disagreement rate
            for field in set(list(fa.keys()) + list(fb.keys())):
                field_total[field]    = field_total.get(field, 0) + 1
                if not _eq(fa.get(field), fb.get(field)):
                    field_disagree[field] = field_disagree.get(field, 0) + 1

            # Name presence
            for label, raw_key in NAME_FIELDS.items():
                na_str = _norm_name_str(sa.get(raw_key))
                nb_str = _norm_name_str(sb.get(raw_key))
                if na_str is None and nb_str is None:
                    name_presence[label]["both_na"] += 1
                elif na_str is not None and nb_str is None:
                    name_presence[label][f"{name_a}_only"] += 1
                elif na_str is None and nb_str is not None:
                    name_presence[label][f"{name_b}_only"] += 1
                elif na_str.lower() == nb_str.lower():
                    name_presence[label]["agree"] += 1
                else:
                    name_presence[label]["differ"] += 1

            # Turn range bias
            def _get_turns(field, sp_a, sp_b):
                if field == "First name turns":
                    return _name_turns(sp_a.get("Fname")), _name_turns(sp_b.get("Fname"))
                if field == "Last name turns":
                    return _name_turns(sp_a.get("Lname")), _name_turns(sp_b.get("Lname"))
                key_map = {
                    "Speaker is contact":  "contact_is_speaker",
                    "Intro includes name": "intro_includes_name",
                    "Intro excludes name": "intro_doesnt_include_name",
                }
                k = key_map.get(field)
                return _norm_turns(sp_a.get(k)), _norm_turns(sp_b.get(k))

            for tf in TURN_FIELDS:
                ta, tb = _get_turns(tf, sa, sb)
                turn_bias[tf]["total"] += 1
                if ta is None and tb is None:
                    turn_bias[tf]["both_na"] += 1
                elif ta is not None and tb is None:
                    turn_bias[tf][f"{name_a}_only"] += 1
                elif ta is None and tb is not None:
                    turn_bias[tf][f"{name_b}_only"] += 1
                elif ta == tb:
                    turn_bias[tf]["agree"] += 1
                else:
                    start_a = min(ta) if ta else None
                    start_b = min(tb) if tb else None
                    if start_a is not None and start_b is not None:
                        if start_a < start_b:
                            turn_bias[tf][f"{name_a}_earlier"] += 1
                        elif start_b < start_a:
                            turn_bias[tf][f"{name_b}_earlier"] += 1
                    if len(ta) > len(tb):
                        turn_bias[tf][f"{name_a}_wider"] += 1
                    elif len(tb) > len(ta):
                        turn_bias[tf][f"{name_b}_wider"] += 1

    if not field_total:
        st.info("No field data found.")
        st.stop()

    # ── Section 1: Overall disagreement rate ──────────────────────────────────
    st.markdown(f"### Overall disagreement rate per field")
    st.caption(f"Across all {n_total} jointly-labeled conversations")

    rows = []
    for field in field_total:
        total    = field_total[field]
        disagree = field_disagree.get(field, 0)
        rows.append({
            "Field":                  field,
            "Disagreement rate (%)":  round(disagree / total * 100, 1),
            "Disagreements":          disagree,
            "Total comparisons":      total,
        })
    rows.sort(key=lambda r: r["Disagreement rate (%)"], reverse=True)
    df = pd.DataFrame(rows).set_index("Field")

    chart = (
        alt.Chart(df.reset_index())
        .mark_bar(color="#3B82F6")
        .encode(
            x=alt.X("Disagreement rate (%):Q", scale=alt.Scale(domain=[0, 100]),
                    axis=alt.Axis(labelColor="#1E3A5F", titleColor="#1E3A5F",
                                  gridColor="#BFDBFE")),
            y=alt.Y("Field:N", sort="-x",
                    axis=alt.Axis(labelColor="#1E3A5F", titleColor="#1E3A5F")),
            tooltip=["Field:N",
                     alt.Tooltip("Disagreement rate (%):Q", format=".1f"),
                     "Disagreements:Q", "Total comparisons:Q"],
        )
        .properties(height=380, background="#EFF6FF")
        .configure_view(strokeWidth=0)
    )
    st.altair_chart(chart, use_container_width=True)

    st.markdown("---")

    # ── Section 2: Name presence breakdown ────────────────────────────────────
    st.markdown("### Name presence breakdown")
    st.caption(
        f"Each bar shows one field. "
        f"Left (blue) = only {name_a} labeled it. "
        f"Centre (green) = both agreed. "
        f"Right (orange) = only {name_b} labeled it."
    )

    range_rows = []
    extra_rows  = []
    for label in NAME_FIELDS:
        counts = name_presence[label]
        total  = sum(counts.values()) or 1
        a_pct     = counts[f"{name_a}_only"] / total * 100
        b_pct     = counts[f"{name_b}_only"] / total * 100
        agree_pct = counts["agree"]   / total * 100
        half      = agree_pct / 2

        range_rows += [
            {"Field": label, "Category": f"Only {name_a}",
             "x1": -(a_pct + half), "x2": -half,
             "Count": counts[f"{name_a}_only"], "Pct": round(a_pct, 1)},
            {"Field": label, "Category": "Both agree",
             "x1": -half, "x2": half,
             "Count": counts["agree"], "Pct": round(agree_pct, 1)},
            {"Field": label, "Category": f"Only {name_b}",
             "x1": half, "x2": half + b_pct,
             "Count": counts[f"{name_b}_only"], "Pct": round(b_pct, 1)},
        ]
        extra_rows.append({
            "Field":       label,
            "Both differ": f"{counts['differ']} ({counts['differ']/total*100:.0f}%)",
            "Both N/A":    f"{counts['both_na']} ({counts['both_na']/total*100:.0f}%)",
            "Total":       total,
        })

    range_df = pd.DataFrame(range_rows)
    cat_order = [f"Only {name_a}", "Both agree", f"Only {name_b}"]
    name_chart = (
        alt.Chart(range_df)
        .mark_bar(height=30)
        .encode(
            y=alt.Y("Field:N",
                    axis=alt.Axis(labelColor="#1E3A5F", titleColor="#1E3A5F",
                                  labelFontSize=13, title=None)),
            x=alt.X("x1:Q",
                    title=f"← Only {name_a} (%)   |   Only {name_b} (%) →",
                    axis=alt.Axis(labelColor="#1E3A5F", titleColor="#1E3A5F",
                                  gridColor="#BFDBFE")),
            x2=alt.X2("x2:Q"),
            color=alt.Color("Category:N",
                            sort=cat_order,
                            scale=alt.Scale(domain=cat_order,
                                            range=["#3B82F6", "#10B981", "#F59E0B"]),
                            legend=alt.Legend(labelColor="#1E3A5F", titleColor="#1E3A5F",
                                              orient="bottom")),
            tooltip=[
                alt.Tooltip("Field:N"),
                alt.Tooltip("Category:N"),
                alt.Tooltip("Count:Q",  title="Count"),
                alt.Tooltip("Pct:Q",    title="%", format=".1f"),
            ],
        )
        .properties(height=alt.Step(70), background="#EFF6FF")
        .configure_view(strokeWidth=0)
    )
    st.altair_chart(name_chart, use_container_width=True)

    st.markdown("---")

    # ── Section 3: Turn range bias — Tornado chart ────────────────────────────
    st.markdown("### Turn range bias")
    st.caption(
        f"Blue bars (left) = {name_a}'s tendency · Orange bars (right) = {name_b}'s tendency · "
        f"Longer bar = stronger lean"
    )

    METRICS = [
        ("Starts earlier",        f"{name_a}_earlier", f"{name_b}_earlier"),
        ("Wider range",           f"{name_a}_wider",   f"{name_b}_wider"),
        ("Has value, other N/A",  f"{name_a}_only",    f"{name_b}_only"),
    ]

    tornado_rows = []
    label_order  = []
    for tf in TURN_FIELDS:
        b     = turn_bias[tf]
        denom = b["total"] or 1
        for metric, a_key, b_key in METRICS:
            row_label = f"{tf}  ·  {metric}"
            label_order.append(row_label)
            a_pct = b.get(a_key, 0) / denom * 100
            b_pct = b.get(b_key, 0) / denom * 100
            tornado_rows += [
                {"Label": row_label, "Field": tf, "Metric": metric,
                 "Annotator": name_a, "Value": -round(a_pct, 1),
                 "Pct": round(a_pct, 1), "Count": b.get(a_key, 0)},
                {"Label": row_label, "Field": tf, "Metric": metric,
                 "Annotator": name_b, "Value":  round(b_pct, 1),
                 "Pct": round(b_pct, 1), "Count": b.get(b_key, 0)},
            ]

    tornado_df = pd.DataFrame(tornado_rows)

    bars = (
        alt.Chart(tornado_df)
        .mark_bar()
        .encode(
            y=alt.Y("Label:N", sort=label_order, title=None,
                    axis=alt.Axis(labelColor="#1E3A5F", labelLimit=320, labelFontSize=11)),
            x=alt.X("Value:Q",
                    title=f"← {name_a} (%)   |   {name_b} (%) →",
                    axis=alt.Axis(labelColor="#1E3A5F", titleColor="#1E3A5F",
                                  gridColor="#BFDBFE")),
            color=alt.Color("Annotator:N",
                            scale=alt.Scale(domain=[name_a, name_b],
                                            range=["#3B82F6", "#F59E0B"]),
                            legend=alt.Legend(labelColor="#1E3A5F", titleColor="#1E3A5F",
                                              orient="bottom")),
            tooltip=[
                alt.Tooltip("Field:N"),
                alt.Tooltip("Metric:N"),
                alt.Tooltip("Annotator:N"),
                alt.Tooltip("Count:Q",  title="Count"),
                alt.Tooltip("Pct:Q",    title="% of total", format=".1f"),
            ],
        )
    )

    # Centre line at x = 0
    zero_line = (
        alt.Chart(pd.DataFrame({"x": [0]}))
        .mark_rule(color="#334155", strokeWidth=1.5)
        .encode(x=alt.X("x:Q"))
    )

    tornado_chart = (
        (bars + zero_line)
        .properties(height=alt.Step(22), background="#EFF6FF")
        .configure_view(strokeWidth=0)
    )
    st.altair_chart(tornado_chart, use_container_width=True)
