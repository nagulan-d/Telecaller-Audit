import hashlib
import json

import streamlit as st
import pandas as pd
import plotly.express as px

# Only LIGHT imports at the top. torch / transformers are imported lazily
# (inside get_auditor) so the page frame paints before the heavy import cost.
from config.audit_rules import COMPANY_POLICIES, SCRIPT_STEPS, COMPLIANCE_RULES
from utils.transcript_parser import parse_transcript
from utils.report_exporter import export_audit_json, export_turns_csv


st.set_page_config(
    page_title="Telecaller Head Auditing Dashboard",
    page_icon="🎧",
    layout="wide",
)

st.title("🎧 Telecaller Head Role — AI Call Auditing System")
st.caption("Dual-Transformer Pipeline: **RoBERTa** (Sentiment & Emotion) + **DeBERTa-v3** (NLI, Zero-Shot, Policy, Compliance & Contradictions)")

# ----------------------------------------------------------------------------
# Sidebar
# ----------------------------------------------------------------------------
with st.sidebar:
    st.header("⚙️ Audit Configuration")
    custom_policies = st.text_area(
        "Company Policies & Rules (one per line)",
        value="\n".join(COMPANY_POLICIES),
        height=130,
    )
    custom_script = st.text_area(
        "Expected Script Steps (one per line)",
        value="\n".join(SCRIPT_STEPS),
        height=130,
    )
    custom_compliance = st.text_area(
        "Compliance Rules (one per line)",
        value="\n".join(COMPLIANCE_RULES),
        height=110,
    )
    preload_models = st.checkbox(
        "Preload models after page loads",
        value=True,
        help="Loads RoBERTa/DeBERTa right after the page is drawn so the first audit starts faster.",
    )

# ----------------------------------------------------------------------------
# Input section
# ----------------------------------------------------------------------------
col_in1, col_in2 = st.columns([3, 1])
with col_in1:
    st.subheader("📄 Call Transcript Input")
with col_in2:
    if st.button("Load Sample Transcript", width="stretch"):
        with open("sample_data/sample_call.txt", "r", encoding="utf-8") as f:
            st.session_state["transcript_input"] = f.read()

uploaded_file = st.file_uploader("Upload a `.txt` transcript file (optional)", type=["txt"])
if uploaded_file is not None:
    # Only copy the file in ONCE, otherwise it overwrites the user's edits on every rerun.
    file_sig = (uploaded_file.name, uploaded_file.size)
    if st.session_state.get("_loaded_file_sig") != file_sig:
        st.session_state["transcript_input"] = uploaded_file.getvalue().decode("utf-8")
        st.session_state["_loaded_file_sig"] = file_sig

transcript_text = st.text_area(
    "Paste transcript (prefix lines with `Agent:` and `Customer:`)",
    key="transcript_input",
    height=220,
    placeholder="Agent: Good morning...\nCustomer: Hi, I have a question...",
)

run_audit = st.button("🚀 Run Full 14-Point Audit", type="primary", width="stretch")


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
def get_auditor():
    """Lazy import: torch/transformers load only when an audit actually starts."""
    from models.model_loader import load_audit_models
    from models.auditor_engine import TelecallerAuditor

    return TelecallerAuditor(load_audit_models())


@st.cache_resource
def report_cache() -> dict:
    """Shared in-memory cache of finished reports (replaces st.cache_data, which can't stream)."""
    return {}


def make_cache_key(transcript, policies, script, compliance) -> str:
    payload = json.dumps([transcript, policies, script, compliance], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# ----------------------------------------------------------------------------
# Section renderers: each takes (slot, report) and fills ONE placeholder slot
# ----------------------------------------------------------------------------
METRIC_LABELS = {
    "m_score": "Overall Audit Score",
    "m_verdict": "Verdict",
    "m_intent": "Customer Intent",
    "m_sent": "Customer Sentiment",
    "m_emotion": "Customer Emotion",
}


def r_m_score(slot, rep):
    slot.metric(METRIC_LABELS["m_score"], f"{rep['audit_score']} / 100")


def r_m_verdict(slot, rep):
    slot.metric(METRIC_LABELS["m_verdict"], rep["audit_verdict"])


def r_m_intent(slot, rep):
    d = rep["2_customer_intent"]
    slot.metric(METRIC_LABELS["m_intent"], d["top_label"].title(), f"{d['top_score']:.0%}")


def r_m_sent(slot, rep):
    d = rep["3_sentiment_analysis"]["customer"]
    slot.metric(METRIC_LABELS["m_sent"], d["label"].title(), f"{d['score']:.0%}")


def r_m_emotion(slot, rep):
    d = rep["4_customer_emotion"]
    slot.metric(METRIC_LABELS["m_emotion"], d["top_emotion"].title(), f"{d['score']:.0%}")


def label_info(key):
    def _render(slot, rep):
        d = rep[key]
        slot.info(f"**{d['top_label']}** ({d['top_score']:.2%})")
    return _render


def r_sentiment(slot, rep):
    s = rep["3_sentiment_analysis"]
    slot.markdown(
        f"- **Overall:** {s['overall']['label']} ({s['overall']['score']:.2%})\n"
        f"- **Customer:** {s['customer']['label']} ({s['customer']['score']:.2%})\n"
        f"- **Agent:** {s['agent']['label']} ({s['agent']['score']:.2%})"
    )


def r_topic(slot, rep):
    df = pd.DataFrame(
        list(rep["9_topic_classification"]["scores"].items()),
        columns=["Topic", "Confidence"],
    )
    slot.dataframe(df, width="stretch", hide_index=True)


def r_emotion_chart(slot, rep):
    df = pd.DataFrame(
        list(rep["4_customer_emotion"]["all_emotions"].items()),
        columns=["Emotion", "Score"],
    )
    fig = px.bar(df, x="Emotion", y="Score", color="Emotion", title="RoBERTa Emotion Profile")
    slot.plotly_chart(fig, width="stretch")


def table(key):
    def _render(slot, rep):
        slot.dataframe(pd.DataFrame(rep[key]), width="stretch", hide_index=True)
    return _render


def table_or_success(key, empty_msg):
    def _render(slot, rep):
        if rep[key]:
            slot.dataframe(pd.DataFrame(rep[key]), width="stretch", hide_index=True)
        else:
            slot.success(empty_msg)
    return _render


def r_professional(slot, rep):
    prof = rep["13_professional_language"]
    df = pd.DataFrame(list(prof["scores"].items()), columns=["Style", "Score"])
    with slot.container():
        st.info(f"**Assessment:** {prof['top_label']} ({prof['top_score']:.2%})")
        st.dataframe(df, width="stretch", hide_index=True)


def render_downloads(slot, rep):
    with slot.container():
        d1, d2 = st.columns(2)
        with d1:
            st.download_button(
                "⬇️ Download Full Audit Report (JSON)",
                data=export_audit_json(rep),
                file_name="telecaller_audit_report.json",
                mime="application/json",
                width="stretch",
            )
        with d2:
            st.download_button(
                "⬇️ Download Turn Analysis (CSV)",
                data=export_turns_csv(rep),
                file_name="telecaller_turn_analysis.csv",
                mime="text/csv",
                width="stretch",
            )


# report key  ->  [(slot name, renderer), ...]
SECTION_MAP = {
    "audit_score": [("m_score", r_m_score)],
    "audit_verdict": [("m_verdict", r_m_verdict)],
    "2_customer_intent": [("m_intent", r_m_intent), ("intent", label_info("2_customer_intent"))],
    "3_sentiment_analysis": [("m_sent", r_m_sent), ("sentiment", r_sentiment)],
    "4_customer_emotion": [("m_emotion", r_m_emotion), ("emotion_chart", r_emotion_chart)],
    "5_customer_satisfaction": [("satisfaction", label_info("5_customer_satisfaction"))],
    "6_customer_frustration": [("frustration", label_info("6_customer_frustration"))],
    "9_topic_classification": [("topic", r_topic)],
    "1_company_policy_rules": [("policy", table("1_company_policy_rules"))],
    "10_script_adherence": [("script", table("10_script_adherence"))],
    "11_compliance_detection": [("compliance", table("11_compliance_detection"))],
    "7_8_objections_and_handling": [
        ("objections", table_or_success("7_8_objections_and_handling", "No customer objections detected in this call."))
    ],
    "12_contradiction_detection": [
        ("contradictions", table_or_success("12_contradiction_detection", "No contradictions detected across turns."))
    ],
    "13_professional_language": [("professional", r_professional)],
    "14_risk_statements": [
        ("risk", table_or_success("14_risk_statements", "No risk-related statements flagged."))
    ],
    "turn_analysis": [("turns", table("turn_analysis"))],
}


def fill(slots, key, report):
    for slot_name, renderer in SECTION_MAP.get(key, []):
        renderer(slots[slot_name], report)


def render_all(slots, report):
    for key in report:
        fill(slots, key, report)
    if "turn_analysis" in report:
        render_downloads(slots["downloads"], report)


def pending(slot):
    slot.caption("⏳ Waiting for analysis...")


# ----------------------------------------------------------------------------
# Layout skeleton: headers + empty placeholder slots are drawn IMMEDIATELY.
# Each slot is replaced in place as soon as its result is ready.
# ----------------------------------------------------------------------------
def build_layout() -> dict:
    s = {}

    st.divider()
    st.subheader("📊 Executive Audit Summary")
    cols = st.columns(5)
    for col, name in zip(cols, METRIC_LABELS):
        s[name] = col.empty()
        s[name].metric(METRIC_LABELS[name], "⏳")

    tab1, tab2, tab3, tab4, tab5 = st.tabs(
        [
            "Customer Psychology & Intent",
            "Policy, Script & Compliance",
            "Objections & Contradictions",
            "Professionalism & Risk",
            "Turn-by-Turn & Export",
        ]
    )

    def new_slot(name):
        s[name] = st.empty()
        pending(s[name])

    with tab1:
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown("#### 🎯 Customer Intent (DeBERTa)")
            new_slot("intent")
            st.markdown("#### 😊 Customer Satisfaction (DeBERTa)")
            new_slot("satisfaction")
        with c2:
            st.markdown("#### 😤 Customer Frustration (DeBERTa)")
            new_slot("frustration")
            st.markdown("#### 💬 Sentiment Breakdown (RoBERTa)")
            new_slot("sentiment")
        with c3:
            st.markdown("#### 🏷️ Topic Classification (DeBERTa)")
            new_slot("topic")
        st.markdown("#### 🎭 Customer Emotion Distribution (RoBERTa)")
        new_slot("emotion_chart")

    with tab2:
        st.markdown("#### 📜 Company Policy & Rules Detection (DeBERTa NLI)")
        new_slot("policy")
        st.markdown("#### 📋 Script Adherence Detection (DeBERTa NLI)")
        new_slot("script")
        st.markdown("#### 🛡️ Compliance Detection (DeBERTa NLI)")
        new_slot("compliance")

    with tab3:
        st.markdown("#### 🚧 Objection Detection & Handling Analysis (DeBERTa)")
        new_slot("objections")
        st.markdown("#### ⚡ Contradiction Detection (DeBERTa NLI)")
        new_slot("contradictions")

    with tab4:
        st.markdown("#### 👔 Professional Language Analysis (DeBERTa)")
        new_slot("professional")
        st.markdown("#### 🚨 Risk-Related Statement Detection (DeBERTa)")
        new_slot("risk")

    with tab5:
        st.markdown("#### 🔍 Turn-by-Turn RoBERTa Sentiment & Emotion")
        new_slot("turns")
        s["downloads"] = st.empty()

    return s


# ----------------------------------------------------------------------------
# Main flow
# ----------------------------------------------------------------------------
if run_audit:
    if not transcript_text.strip():
        st.warning("Please paste a transcript or load the sample transcript first.")
        st.stop()

    turns = parse_transcript(transcript_text)
    if not turns:
        st.error("Could not parse any dialogue turns from the input.")
        st.stop()

    policies_list = [p.strip() for p in custom_policies.splitlines() if p.strip()]
    script_list = [s.strip() for s in custom_script.splitlines() if s.strip()]
    compliance_list = [c.strip() for c in custom_compliance.splitlines() if c.strip()]

    status = st.status("Starting audit...", expanded=False)
    slots = build_layout()  # skeleton appears right away

    cache = report_cache()
    key = make_cache_key(transcript_text, policies_list, script_list, compliance_list)

    if key in cache:
        report = cache[key]
        render_all(slots, report)
        status.update(label="Loaded from cache ⚡", state="complete")
    else:
        report = {}
        try:
            auditor = get_auditor()
            for k, v in auditor.audit_call_stream(
                turns=turns,
                policies=policies_list,
                script_steps=script_list,
                compliance_rules=compliance_list,
            ):
                if k == "_stage":
                    status.update(label=v, state="running")
                    continue
                report[k] = v
                fill(slots, k, report)  # <- this section appears NOW
            render_downloads(slots["downloads"], report)
            cache[key] = report
            while len(cache) > 20:  # keep the cache small (oldest first)
                cache.pop(next(iter(cache)))
            status.update(label="Audit complete ✅", state="complete")
        except Exception as exc:
            status.update(label="Audit failed", state="error")
            st.exception(exc)

    st.session_state["last_report"] = report

elif "last_report" in st.session_state and st.session_state["last_report"]:
    # Rerun caused by something else (e.g. a download click): redraw instantly from memory.
    slots = build_layout()
    render_all(slots, st.session_state["last_report"])

# ----------------------------------------------------------------------------
# Background-style warm-up: runs AFTER the page is drawn (and only when idle).
# ----------------------------------------------------------------------------
if preload_models and not run_audit and not st.session_state.get("_models_warmed"):
    with st.status("Preloading RoBERTa & DeBERTa in the background...", expanded=False) as warm:
        from models.model_loader import load_roberta_models, load_deberta_models

        load_roberta_models()
        load_deberta_models()
        warm.update(label="Models ready ✅", state="complete")
    st.session_state["_models_warmed"] = True