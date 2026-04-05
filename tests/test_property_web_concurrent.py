# Feature: migration-workflow-enhancements, Property 14: Rechazo de pruebas concurrentes en el servidor web
"""
Property test for concurrent test rejection in the web server.

Property 14: For any state of the server where a test is running,
a request to start a new test must be rejected with HTTP 409 (Conflict)
and a descriptive message.

**Validates: Requirements 8.4**
"""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st
from starlette.testclient import TestClient

from olt_perf_tester.web.app import app
from olt_perf_tester.web.routes import TestStatus, _state


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

olt_models = st.sampled_from(["huawei", "zte"])
modes = st.sampled_from(["provision", "migration"])
olt_hosts = st.from_regex(r"\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}", fullmatch=True)
snmp_communities = st.text(
    alphabet=st.characters(whitelist_categories=("L", "N")),
    min_size=1,
    max_size=20,
)


def _build_request_body(
    olt_model: str,
    mode: str,
    olt_host: str,
    snmp_community: str,
) -> dict:
    """Build a valid TestConfigRequest body."""
    return {
        "olt_model": olt_model,
        "olt_host": olt_host,
        "snmp_community": snmp_community,
        "mode": mode,
    }


def _reset_state() -> None:
    """Reset the TestState singleton to IDLE between test iterations."""
    with _state._lock:
        _state.status = TestStatus.IDLE
        _state.progress = None
        _state.result = None
        _state.event_emitter = None
        _state.error = None


def _force_running_state() -> None:
    """Force the TestState singleton into RUNNING state."""
    with _state._lock:
        _state.status = TestStatus.RUNNING
        _state.progress = {"percent_complete": 0.0}
        _state.result = None
        _state.error = None


# ---------------------------------------------------------------------------
# Property 14 — Concurrent test rejection
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    olt_model=olt_models,
    mode=modes,
    olt_host=olt_hosts,
    snmp_community=snmp_communities,
)
def test_property_14_concurrent_test_rejection(
    olt_model: str,
    mode: str,
    olt_host: str,
    snmp_community: str,
) -> None:
    """When a test is already running, POST /api/test must return HTTP 409.

    **Validates: Requirements 8.4**
    """
    _force_running_state()
    try:
        client = TestClient(app, raise_server_exceptions=False)
        body = _build_request_body(olt_model, mode, olt_host, snmp_community)
        response = client.post("/api/test", json=body)

        assert response.status_code == 409, (
            f"Expected 409 Conflict, got {response.status_code}"
        )

        detail = response.json().get("detail", "")
        assert detail, "Response must include a descriptive error message"
    finally:
        _reset_state()
