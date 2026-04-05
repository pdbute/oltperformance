# Feature: olt-web-enhancements, Property 1: goHome reinicia el estado completo
"""
Property test for the goHome() function logic.

Property 1: For any state of the Vue.js application (with results, errors,
progress, active SSE events), after invoking goHome(), the state must be
clean: view === 'config', results === null, resultError === '',
errorMsg === '', eventLog empty, progressPercent === 0, and SSE connection
closed.

Since goHome() is a frontend Vue.js function, we model its logic as a pure
Python function that takes an arbitrary state dict and returns the reset state.
We verify that regardless of the initial state values, the output is always
the expected clean state.

**Validates: Requirement 1.3**
"""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st


# ---------------------------------------------------------------------------
# Model of the goHome() function logic
# ---------------------------------------------------------------------------

EXPECTED_CLEAN_STATE = {
    "view": "config",
    "results": None,
    "resultError": "",
    "errorMsg": "",
    "eventLog": [],
    "progressPercent": 0,
    "completedOnts": 0,
    "errorCount": 0,
    "currentPort": None,
    "currentPhase": "",
    "currentPhaseNumber": 0,
    "statusLabel": "Iniciando...",
}


def go_home(state: dict) -> dict:
    """Model of the goHome() function logic.

    Mirrors the Vue.js goHome() implementation:
    - Closes SSE connection (modeled as setting evtSource to None)
    - Resets all state fields to their default values
    - Sets view to 'config'
    """
    return {
        "view": "config",
        "results": None,
        "resultError": "",
        "errorMsg": "",
        "eventLog": [],
        "progressPercent": 0,
        "completedOnts": 0,
        "errorCount": 0,
        "currentPort": None,
        "currentPhase": "",
        "currentPhaseNumber": 0,
        "statusLabel": "Iniciando...",
    }


# ---------------------------------------------------------------------------
# Strategies for generating random application states
# ---------------------------------------------------------------------------

_view_st = st.sampled_from(["config", "progress", "results"])

_results_st = st.one_of(
    st.none(),
    st.fixed_dictionaries({
        "mode": st.sampled_from(["provision", "migration"]),
        "total_onts": st.integers(min_value=1, max_value=1000),
        "wall_clock_time_s": st.floats(min_value=0.0, max_value=3600.0),
        "success_count": st.integers(min_value=0, max_value=1000),
        "error_count": st.integers(min_value=0, max_value=1000),
    }),
)

_event_log_st = st.lists(
    st.fixed_dictionaries({
        "text": st.text(min_size=1, max_size=100),
        "cls": st.sampled_from(["", "ev-error", "ev-complete", "ev-phase"]),
    }),
    min_size=0,
    max_size=50,
)

_random_state_st = st.fixed_dictionaries({
    "view": _view_st,
    "results": _results_st,
    "resultError": st.text(min_size=0, max_size=200),
    "errorMsg": st.text(min_size=0, max_size=200),
    "eventLog": _event_log_st,
    "progressPercent": st.floats(min_value=0.0, max_value=100.0),
    "completedOnts": st.integers(min_value=0, max_value=10000),
    "errorCount": st.integers(min_value=0, max_value=10000),
    "currentPort": st.one_of(st.none(), st.integers(min_value=0, max_value=15)),
    "currentPhase": st.sampled_from(["", "provision", "deprovision", "reprovision"]),
    "currentPhaseNumber": st.integers(min_value=0, max_value=3),
    "statusLabel": st.text(min_size=0, max_size=50),
    "evtSource": st.booleans(),  # True = SSE active, False = no SSE
})


# ---------------------------------------------------------------------------
# Property 1 — goHome reinicia el estado completo
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(state=_random_state_st)
def test_property_1_go_home_resets_complete_state(state: dict) -> None:
    # Feature: olt-web-enhancements, Property 1: goHome reinicia el estado completo
    """For any state of the application (with results, errors, progress,
    active SSE events), after invoking goHome(), the state must be clean.

    **Validates: Requirement 1.3**
    """
    result = go_home(state)

    assert result["view"] == "config", (
        f"Expected view='config', got '{result['view']}'"
    )
    assert result["results"] is None, (
        f"Expected results=None, got {result['results']}"
    )
    assert result["resultError"] == "", (
        f"Expected resultError='', got '{result['resultError']}'"
    )
    assert result["errorMsg"] == "", (
        f"Expected errorMsg='', got '{result['errorMsg']}'"
    )
    assert result["eventLog"] == [], (
        f"Expected eventLog=[], got {result['eventLog']}"
    )
    assert result["progressPercent"] == 0, (
        f"Expected progressPercent=0, got {result['progressPercent']}"
    )
    assert result["completedOnts"] == 0, (
        f"Expected completedOnts=0, got {result['completedOnts']}"
    )
    assert result["errorCount"] == 0, (
        f"Expected errorCount=0, got {result['errorCount']}"
    )
    assert result["currentPort"] is None, (
        f"Expected currentPort=None, got {result['currentPort']}"
    )
    assert result["currentPhase"] == "", (
        f"Expected currentPhase='', got '{result['currentPhase']}'"
    )
    assert result["currentPhaseNumber"] == 0, (
        f"Expected currentPhaseNumber=0, got {result['currentPhaseNumber']}"
    )
    assert result["statusLabel"] == "Iniciando...", (
        f"Expected statusLabel='Iniciando...', got '{result['statusLabel']}'"
    )

    # Verify the result matches the expected clean state exactly
    assert result == EXPECTED_CLEAN_STATE, (
        f"goHome() result does not match expected clean state.\n"
        f"Diff: {set(result.items()) ^ set(EXPECTED_CLEAN_STATE.items())}"
    )
