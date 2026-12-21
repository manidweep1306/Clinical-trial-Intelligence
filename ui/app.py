"""TrialGuard clinical trial integrity dashboard."""

import html
import os
from typing import Any

import httpx
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
SPECIALIST_AGENTS = [
    "missing_results_agent",
    "broken_promises_agent",
    "track_record_agent",
    "pattern_finder_agent",
    "side_effect_agent",
    "timeline_agent",
]
LOCAL_AGENTS = {
    "missing_results_agent",
    "timeline_agent",
    "track_record_agent",
}
EXAMPLE_QUERIES = [
    "Find completed clinical trials with missing results",
    "Compare reported adverse events with published papers",
    "Find trials with outcome switching",
]


class ApiError(Exception):
    """A safe, user-facing API request error."""


class ApiTimeoutError(ApiError):
    """The API request timed out before a response arrived."""


def api_request(
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: float = 30.0,
) -> Any:
    try:
        response = httpx.request(
            method,
            f"{API_BASE_URL}{path}",
            params=params,
            json=payload,
            timeout=timeout,
        )
    except httpx.TimeoutException as error:
        raise ApiTimeoutError(
            f"The request to {API_BASE_URL}{path} timed out after "
            f"{timeout:.0f} seconds. The audit may still be running; "
            "try again shortly."
        ) from error
    except httpx.RequestError as error:
        raise ApiError(
            f"Cannot reach the TrialGuard API at {API_BASE_URL}. "
            "Check that the backend is running and the URL is correct."
        ) from error

    if response.is_error:
        if response.status_code >= 500:
            message = f"The backend returned an error (HTTP {response.status_code})."
        else:
            try:
                message = str(response.json().get("detail", "Request was rejected."))
            except (ValueError, AttributeError):
                message = "Request was rejected."
        raise ApiError(message)

    if not response.content:
        return {}
    try:
        return response.json()
    except ValueError as error:
        raise ApiError("The backend returned an unreadable response.") from error


def _safe(value: Any) -> str:
    return html.escape(str(value if value is not None else ""))


def _pill(label: str, kind: str) -> str:
    return (
        f'<span class="status-pill {html.escape(kind, quote=True)}">'
        f"{_safe(label)}</span>"
    )


def _severity(confidence: float) -> str:
    if confidence >= 0.8:
        return "High Risk"
    if confidence >= 0.6:
        return "Medium"
    return "Low"


def _severity_kind(severity: str) -> str:
    return {
        "High Risk": "rose",
        "Medium": "amber",
        "Low": "slate",
    }.get(severity, "slate")


def _metric_card(label: str, value: Any) -> str:
    return (
        '<div class="metric-card">'
        f'<div class="metric-label">{_safe(label)}</div>'
        f'<div class="metric-value">{_safe(value)}</div>'
        "</div>"
    )


def _render_registry_table(signals: list[dict[str, Any]]) -> None:
    rows = []
    for signal in signals:
        confidence = float(signal.get("confidence", 0))
        severity = _severity(confidence)
        status = str(signal.get("status", "unknown")).title()
        status_kind = (
            "sage" if status == "Approved"
            else "amber" if status == "Pending"
            else "rose" if status == "Rejected"
            else "slate"
        )
        rows.append(
            "<tr>"
            f'<td class="mono">{_safe(signal.get("nct_id", ""))}</td>'
            f"<td>{_safe(signal.get('agent', ''))}</td>"
            f"<td>{_safe(signal.get('signal_type', ''))}</td>"
            f'<td class="mono">{confidence:.2f}</td>'
            f"<td>{_pill(severity, _severity_kind(severity))}</td>"
            f"<td>{_pill(status, status_kind)}</td>"
            f'<td class="mono">{_safe(signal.get("created_at", ""))}</td>'
            f"<td>{_safe(signal.get('summary', ''))}</td>"
            "</tr>"
        )
    st.markdown(
        '<div class="table-wrap"><table class="registry-table">'
        "<thead><tr>"
        "<th>NCT ID</th><th>Agent</th><th>Signal Type</th><th>Confidence</th>"
        "<th>Severity</th><th>Status</th><th>Created</th><th>Summary</th>"
        "</tr></thead><tbody>"
        f'{"".join(rows)}'
        "</tbody></table></div>",
        unsafe_allow_html=True,
    )


def _render_episode_table(episodes: list[dict[str, Any]]) -> None:
    rows = []
    for episode in episodes:
        rows.append(
            "<tr>"
            f'<td class="mono">{_safe(episode.get("created_at", ""))}</td>'
            f"<td>{_safe(episode.get('agent_name', ''))}</td>"
            f'<td class="mono">{_safe(episode.get("nct_id") or "")}</td>'
            f"<td>{_safe(episode.get('outcome') or '')}</td>"
            f"<td>{_safe(episode.get('content', ''))}</td>"
            "</tr>"
        )
    st.markdown(
        '<div class="table-wrap"><table class="registry-table">'
        "<thead><tr>"
        "<th>Created</th><th>Agent</th><th>NCT ID</th><th>Outcome</th><th>Episode</th>"
        "</tr></thead><tbody>"
        f'{"".join(rows)}'
        "</tbody></table></div>",
        unsafe_allow_html=True,
    )


def _inject_styles() -> None:
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Inter:wght@400;500;600;700&display=swap');

        :root {
            --ink: #0F172A;
            --muted: #64748B;
            --line: #E2E8F0;
            --teal: #0F4C5C;
            --canvas: #F8FAFC;
        }
        html, body, [class*="css"] {
            font-family: "Inter", sans-serif;
            color: var(--ink);
        }
        .stApp { background: var(--canvas); }
        .block-container {
            max-width: 1440px;
            padding-top: 1.5rem;
            padding-bottom: 3rem;
        }
        #MainMenu, footer { visibility: hidden; }
        [data-testid="stSidebar"] {
            background: #FFFFFF;
            border-right: 1px solid var(--line);
        }
        [data-testid="stSidebar"] .block-container {
            padding-top: 1.5rem;
        }
        .masthead {
            display: flex;
            align-items: flex-end;
            justify-content: space-between;
            gap: 1.5rem;
            padding: 0.5rem 0 1.25rem;
            border-bottom: 1px solid var(--line);
            margin-bottom: 1.5rem;
        }
        .brand {
            margin: 0;
            color: var(--teal);
            font-size: 2rem;
            font-weight: 700;
            letter-spacing: -0.06em;
            line-height: 1.1;
        }
        .brand-subtitle {
            margin-top: 0.4rem;
            color: #475569;
            font-size: 0.91rem;
        }
        .live-status {
            display: inline-flex;
            align-items: center;
            gap: 0.55rem;
            justify-content: flex-end;
            color: #475569;
            font-size: 0.78rem;
            font-weight: 600;
            white-space: nowrap;
            width: 100%;
        }
        .live-dot {
            width: 0.55rem;
            height: 0.55rem;
            border-radius: 50%;
            background: #16A34A;
        }
        .live-dot.offline { background: #B91C1C; }
        .metric-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 8px;
            padding: 1rem 1.05rem;
            min-height: 5.2rem;
        }
        .metric-label {
            color: #64748B;
            font-size: 0.72rem;
            font-weight: 600;
            letter-spacing: 0.045em;
            text-transform: uppercase;
        }
        .table-wrap {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 8px;
            overflow-x: auto;
        }
        .registry-table {
            border-collapse: collapse;
            font-size: 0.82rem;
            min-width: 900px;
            width: 100%;
        }
        .registry-table th {
            background: #F8FAFC;
            color: #475569;
            font-size: 0.7rem;
            letter-spacing: 0.04em;
            padding: 0.7rem 0.75rem;
            text-align: left;
            text-transform: uppercase;
        }
        .registry-table td {
            border-top: 1px solid #E2E8F0;
            color: #334155;
            line-height: 1.5;
            max-width: 25rem;
            padding: 0.65rem 0.75rem;
            vertical-align: top;
        }
        .metric-value {
            color: #0F172A;
            font-family: "IBM Plex Mono", monospace;
            font-size: 1.42rem;
            font-weight: 500;
            margin-top: 0.4rem;
        }
        [data-testid="stMetricValue"] {
            font-family: "IBM Plex Mono", monospace;
        }
        .document-card {
            background: #FFFFFF;
            border: 1px solid #CBD5E1;
            border-radius: 8px;
            padding: 1.25rem 1.4rem;
            line-height: 1.75;
            white-space: normal;
        }
        .document-title {
            color: #0F4C5C;
            font-size: 0.74rem;
            font-weight: 700;
            letter-spacing: 0.07em;
            margin-bottom: 0.65rem;
            text-transform: uppercase;
        }
        .status-pill {
            display: inline-block;
            border-radius: 999px;
            font-size: 0.72rem;
            font-weight: 600;
            line-height: 1.5;
            margin: 0.1rem 0.15rem 0.1rem 0;
            padding: 0.18rem 0.58rem;
            white-space: nowrap;
        }
        .sage { background: #DCFCE7; color: #166534; }
        .amber { background: #FEF3C7; color: #92400E; }
        .rose { background: #FEE2E2; color: #991B1B; }
        .slate { background: #F1F5F9; color: #334155; }
        .agent-row {
            align-items: center;
            display: flex;
            flex-wrap: wrap;
            gap: 0.4rem;
            margin-top: 0.5rem;
        }
        .agent-pill {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 6px;
            color: #334155;
            font-size: 0.76rem;
            padding: 0.28rem 0.5rem;
        }
        .mono {
            font-family: "IBM Plex Mono", monospace;
            font-size: 0.88em;
        }
        .section-kicker {
            color: #64748B;
            font-size: 0.74rem;
            font-weight: 700;
            letter-spacing: 0.07em;
            text-transform: uppercase;
        }
        [data-testid="stVerticalBlockBorderWrapper"] {
            border-color: #E2E8F0 !important;
            border-radius: 8px !important;
            box-shadow: none !important;
        }
        button[kind="primary"] {
            background: #0F4C5C;
            border-color: #0F4C5C;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_sidebar(health: dict[str, Any] | None, health_error: str | None) -> None:
    with st.sidebar:
        st.markdown("### System Status")
        if health_error:
            st.error(health_error)
            api_state = "Unavailable"
            database_state = "Unavailable"
            details: dict[str, Any] = {}
        else:
            api_state = str(health.get("status", "unknown")).title()
            database = str(health.get("database", "unknown"))
            database_state = "Connected" if database == "connected" else "Disconnected"
            details = health.get("details", {}) or {}
            st.markdown(_pill(api_state, "sage" if api_state == "Healthy" else "amber"),
                        unsafe_allow_html=True)
            st.caption(f"PostgreSQL: {database_state}")

        if not health_error:
            st.metric("Signals in database", details.get("signals_in_db", 0))
            st.metric("Pending reviews", details.get("pending_reviews", 0))
            st.metric("Episodes", details.get("episodes_count", 0))
        else:
            st.caption(f"PostgreSQL: {database_state}")

        st.button("Refresh Status", width="stretch")
        st.divider()
        st.caption("API base URL")
        st.code(API_BASE_URL, language=None)


def _render_signal_evidence(signal_detail: dict[str, Any]) -> None:
    evidence = signal_detail.get("evidence")
    if not evidence:
        st.caption("No evidence details were returned for this signal.")
    elif isinstance(evidence, list):
        for item in evidence:
            st.markdown(f"- {item}")
    else:
        st.write(evidence)


def _render_audit_console() -> None:
    st.subheader("Audit Query")
    preset_columns = st.columns(3)
    for column, preset in zip(preset_columns, EXAMPLE_QUERIES):
        if column.button(preset, key=f"preset_{preset}", width="stretch"):
            st.session_state["audit_query"] = preset

    with st.container(border=True):
        with st.form("analysis_form"):
            task = st.text_area(
                "Audit Query",
                key="audit_query",
                placeholder="Describe the clinical trial integrity question to investigate.",
                height=95,
            )
            nct_text = st.text_input(
                "NCT IDs (optional)",
                placeholder="NCT01234567, NCT07654321",
            )
            max_studies = st.slider("Max Studies", min_value=1, max_value=10, value=2)
            submitted = st.form_submit_button(
                "Run Audit",
                type="primary",
                width="stretch",
            )

    if submitted:
        nct_ids = [
            item.strip().upper()
            for item in nct_text.replace("\n", ",").split(",")
            if item.strip()
        ]
        payload = {
            "task": task.strip(),
            "nct_ids": nct_ids,
            "max_studies": max_studies,
        }
        if not payload["task"]:
            st.warning("Enter an audit query before submitting.")
        else:
            try:
                with st.spinner("Running the audit..."):
                    result = api_request(
                        "POST",
                        "/api/v1/analyze",
                        payload=payload,
                        timeout=240.0,
                    )
                st.session_state["latest_analysis"] = result
                st.success("Audit completed.")
            except ApiTimeoutError as error:
                st.error(f"Audit timed out: {error}")
            except ApiError as error:
                st.error(f"Audit could not be completed: {error}")

    result = st.session_state.get("latest_analysis")
    if result:
        st.markdown("### Executive Brief")
        brief = _safe(result.get("final_brief", "No brief was returned.")).replace("\n", "<br>")
        st.markdown(
            f'<div class="document-card"><div class="document-title">'
            f"Executive Brief</div>{brief}</div>",
            unsafe_allow_html=True,
        )

        metrics = result.get("routing_metrics", {}) or {}
        kpis = st.columns(5)
        cards = [
            ("Signals Detected", result.get("total_signals", 0)),
            ("Pending Review", result.get("signals_requiring_review", 0)),
            ("Local Calls (Ollama)", metrics.get("local_calls", 0)),
            ("Cloud Calls (Gemini)", metrics.get("cloud_calls", 0)),
            ("Latency (s)", metrics.get("duration_sec", result.get("duration_seconds", 0))),
        ]
        for column, (label, value) in zip(kpis, cards):
            column.markdown(_metric_card(label, value), unsafe_allow_html=True)

        agents = metrics.get("agents_activated") or result.get("agents_activated", [])
        st.markdown('<div class="section-kicker">Agents Activated</div>', unsafe_allow_html=True)
        pills = []
        for agent_name in agents:
            tier = "Local" if agent_name in LOCAL_AGENTS else "Cloud"
            pills.append(
                f'<span class="agent-pill">{_safe(agent_name)} '
                f'{_pill(tier, "slate")}</span>'
            )
        st.markdown(
            f'<div class="agent-row">{"".join(pills) or "No agent details returned."}</div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            f'Run ID: <span class="mono">{_safe(result.get("run_id", "not available"))}</span>'
            f' &nbsp;|&nbsp; Estimated cloud calls saved: '
            f'<span class="mono">{_safe(metrics.get("estimated_cloud_calls_saved", 0))}</span>',
            unsafe_allow_html=True,
        )

    st.divider()
    st.markdown("### Detected Signals Registry")
    filters = st.columns(2)
    selected_severity = filters[0].selectbox(
        "Severity",
        ["All severities", "High Risk", "Medium", "Low"],
    )
    selected_status = filters[1].selectbox(
        "Status",
        ["All statuses", "pending", "approved", "rejected"],
    )
    params: dict[str, Any] = {"limit": 200}
    if selected_status != "All statuses":
        params["status"] = selected_status
    try:
        signals = api_request("GET", "/api/v1/signals", params=params)
        if not isinstance(signals, list):
            raise ApiError("The signals endpoint returned an unexpected response.")
    except ApiError as error:
        st.error(f"Could not load the signals registry: {error}")
        return

    visible_signals = [
        signal for signal in signals
        if selected_severity == "All severities"
        or _severity(float(signal.get("confidence", 0))) == selected_severity
    ]
    if not visible_signals:
        st.info("No signals match the selected filters.")
        return

    _render_registry_table(visible_signals)

    for signal in visible_signals:
        confidence = float(signal.get("confidence", 0))
        label = (
            f"{signal.get('nct_id', 'NCT ID unavailable')} | "
            f"{signal.get('signal_type', 'Signal')} | "
            f"{confidence:.2f}"
        )
        signal_id = str(signal.get("signal_id", ""))
        with st.expander(label):
            st.write(signal.get("summary", "No summary provided."))
            status = str(signal.get("status", "unknown")).title()
            st.markdown(
                f"{_pill(_severity(confidence), _severity_kind(_severity(confidence)))} "
                f"{_pill(status, 'sage' if status == 'Approved' else 'amber' if status == 'Pending' else 'rose')}",
                unsafe_allow_html=True,
            )
            if st.button("Load full evidence", key=f"signal_detail_{signal_id}"):
                try:
                    st.session_state[f"signal_detail_data_{signal_id}"] = api_request(
                        "GET", f"/api/v1/signals/{signal_id}"
                    )
                except ApiError as error:
                    st.error(f"Could not load signal details: {error}")
            detail = st.session_state.get(f"signal_detail_data_{signal_id}")
            if detail:
                _render_signal_evidence(detail)
                st.json({
                    "signal_id": detail.get("signal_id"),
                    "nct_id": detail.get("nct_id"),
                    "agent": detail.get("agent"),
                    "created_at": detail.get("created_at"),
                })


def _render_review_queue() -> None:
    st.subheader("Reviewer Workbench")
    try:
        response = api_request("GET", "/api/v1/review/queue")
    except ApiError as error:
        st.error(f"Could not load the review queue: {error}")
        return

    queue = response.get("queue", [])
    counts = st.columns(3)
    counts[0].metric("Pending", response.get("total_pending", 0))
    counts[1].metric("Approved", response.get("total_approved", 0))
    counts[2].metric("Rejected", response.get("total_rejected", 0))
    if not queue:
        st.info("There are no signals awaiting review.")
        return

    for item in queue:
        review_id = str(item.get("review_id", ""))
        signal_id = str(item.get("signal_id", ""))
        nct_id = str(item.get("nct_id", "NCT ID unavailable"))
        confidence = float(item.get("confidence", 0))
        with st.container(border=True):
            left, right = st.columns([0.75, 0.25])
            left.markdown(f"#### <span class='mono'>{_safe(nct_id)}</span>", unsafe_allow_html=True)
            left.write(f"{item.get('signal_type', 'Signal')} · {item.get('agent', 'Unknown agent')}")
            left.write(item.get("summary", "No summary provided."))
            right.markdown(
                _pill(_severity(confidence), _severity_kind(_severity(confidence))),
                unsafe_allow_html=True,
            )
            right.metric("Confidence", f"{confidence:.2f}")

            with st.expander("Evidence summary"):
                if st.button("Load source evidence", key=f"review_evidence_{review_id}"):
                    try:
                        st.session_state[f"review_detail_{review_id}"] = api_request(
                            "GET", f"/api/v1/signals/{signal_id}"
                        )
                    except ApiError as error:
                        st.error(f"Could not load source evidence: {error}")
                detail = st.session_state.get(f"review_detail_{review_id}")
                if detail:
                    _render_signal_evidence(detail)
                else:
                    st.caption("Source evidence is available on request.")

            with st.form(f"review_form_{review_id}"):
                reviewer = st.text_input(
                    "Reviewer",
                    value="analyst",
                    key=f"reviewer_{review_id}",
                )
                notes = st.text_area(
                    "Reviewer Notes",
                    key=f"review_notes_{review_id}",
                    help="Sent as rejection_reason when rejecting; the backend has no general notes field.",
                )
                approve_column, reject_column = st.columns(2)
                approve = approve_column.form_submit_button("Approve", width="stretch")
                reject = reject_column.form_submit_button("Reject", width="stretch")

            if approve or reject:
                decision = "approve" if approve else "reject"
                payload = {
                    "decision": decision,
                    "reviewer": reviewer.strip() or "analyst",
                    "rejection_reason": notes.strip() if decision == "reject" else "",
                    "edit_summary": "",
                }
                try:
                    result = api_request(
                        "PATCH",
                        f"/api/v1/review/{review_id}",
                        payload=payload,
                    )
                    st.success(result.get("message", "Review decision recorded."))
                    st.rerun()
                except ApiError as error:
                    st.error(f"Could not submit the review decision: {error}")


def _render_institutional_memory() -> None:
    st.subheader("Sponsor Credibility Index")
    try:
        sponsor_response = api_request("GET", "/api/v1/sponsors", params={"limit": 200})
        sponsors = sponsor_response.get("sponsors", [])
        if sponsors:
            sponsor_frame = pd.DataFrame(sponsors)
            st.dataframe(
                sponsor_frame,
                width="stretch",
                hide_index=True,
                column_config={
                    "credibility_score": st.column_config.NumberColumn(
                        "Credibility Score", format="%.2f"
                    ),
                    "avg_delay_days": st.column_config.NumberColumn(
                        "Average Delay (days)", format="%.1f"
                    ),
                },
            )
        else:
            st.info("No sponsor profiles are available yet.")
    except ApiError as error:
        st.error(f"Could not load sponsor profiles: {error}")

    st.divider()
    st.subheader("Active Agent Rules")
    selected_agent = st.selectbox("Specialist Agent", SPECIALIST_AGENTS)
    try:
        procedure_response = api_request(
            "GET",
            f"/api/v1/memory/procedures/{selected_agent}",
        )
        procedures = procedure_response.get("procedures", [])
        st.caption(
            f"{procedure_response.get('total_rules', len(procedures))} rules · "
            f"{procedure_response.get('default_rules', 0)} default · "
            f"{procedure_response.get('learned_rules', 0)} learned"
        )
        if procedures:
            for procedure in procedures:
                with st.container(border=True):
                    st.markdown(
                        _pill(
                            str(procedure.get("rule_type", "rule")).title(),
                            "sage" if procedure.get("rule_type") == "default" else "slate",
                        ),
                        unsafe_allow_html=True,
                    )
                    st.write(procedure.get("rule_text", ""))
        else:
            st.info("No reasoning rules were returned for this agent.")
    except ApiError as error:
        st.error(f"Could not load agent rules: {error}")

    st.divider()
    st.subheader("Audit Episode Log")
    with st.form("episode_search_form"):
        episode_query = st.text_input(
            "Search past reasoning episodes",
            placeholder="Search by topic, sponsor, or finding",
        )
        search_submitted = st.form_submit_button("Search Episodes")

    if search_submitted or "memory_episodes" not in st.session_state:
        params: dict[str, Any] = {"limit": 20}
        if episode_query.strip():
            params["query"] = episode_query.strip()
        try:
            episode_response = api_request(
                "GET",
                "/api/v1/memory/episodes",
                params=params,
            )
            st.session_state["memory_episodes"] = episode_response.get("episodes", [])
            st.session_state["memory_episode_error"] = None
        except ApiError as error:
            st.session_state["memory_episode_error"] = str(error)

    episode_error = st.session_state.get("memory_episode_error")
    if episode_error:
        st.error(f"Could not load episodes: {episode_error}")
    else:
        episodes = st.session_state.get("memory_episodes", [])
        if episodes:
            _render_episode_table(episodes)
        else:
            st.info("No matching episodes were found.")


def main() -> None:
    st.set_page_config(
        page_title="TrialGuard | Integrity Console",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    _inject_styles()

    try:
        health = api_request("GET", "/api/v1/health")
        health_error = None
    except ApiError as error:
        health = None
        health_error = str(error)

    _render_sidebar(health, health_error)

    title_column, status_column = st.columns([0.78, 0.22], vertical_alignment="bottom")
    title_column.markdown(
        """
        <div class="masthead">
          <div>
            <h1 class="brand">TrialGuard</h1>
            <div class="brand-subtitle">Clinical Trial Integrity &amp; Compliance Auditing Console</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    healthy = (
        health is not None
        and health.get("status") == "healthy"
        and health.get("database") == "connected"
    )
    live_label = "API Online" if healthy else "API Unavailable"
    status_column.markdown(
        f'<div class="live-status"><span class="live-dot '
        f'{" " if healthy else "offline"}"></span>{_safe(live_label)}</div>',
        unsafe_allow_html=True,
    )

    audit_tab, review_tab, memory_tab = st.tabs(
        ["Audit Console", "Review Queue", "Institutional Memory"]
    )
    with audit_tab:
        _render_audit_console()
    with review_tab:
        _render_review_queue()
    with memory_tab:
        _render_institutional_memory()


if __name__ == "__main__":
    main()
