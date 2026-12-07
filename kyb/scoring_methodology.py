"""Scoring explanations shared by the Evaluation Lab agent views."""

import streamlit as st


def render_scoring_methodology(accuracy, *, concurrency="", model_scope=""):
    with st.expander("Scoring Methodology and Rationale"):
        st.markdown(
            "**Accuracy 80% · Latency 10% · Cost 10%**\n\n"
            "Accuracy carries the most weight because errors can affect verification decisions. "
            "Latency reflects merchant wait time, and cost reflects how much the workflow costs to run at scale.\n\n"
            "**Accuracy**\n\n" + accuracy
        )
        st.markdown(
            "**Latency and cost**\n\n"
            "P50 is the median processing time. P90 is the time within which 90% of cases completed. "
            "We combine the normalized P50 and P90 scores with weights of 75% and 25% to account for slower cases. "
            "Cost uses estimated API charges per attempted case, including retries and excluding evaluation-only calls.\n\n"
            "For each latency and cost measure, the best value earns 100 and the worst earns 0. "
            "Identical values earn full credit. Service failures remain in applicable accuracy denominators.\n\n"
            "**Overall score = 0.8 × Accuracy + 0.1 × Latency + 0.1 × Cost**\n\n"
            "Scores are out of 100. The ranking uses overall score, while the selection also considers material accuracy "
            "and reliability concerns."
        )
        if model_scope or concurrency:
            st.caption(" ".join(part.strip() for part in (model_scope, concurrency) if part.strip()))
