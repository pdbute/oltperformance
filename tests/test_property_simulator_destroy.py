# Feature: migration-workflow-enhancements, Property 17: Respuesta del simulador a operaciones destroy
"""
Propiedad 17: Respuesta del simulador a operaciones destroy.

Para cualquier operación SNMP SET válida que contenga rowStatus=destroy(6)
(o rowStatus=5 para ONT Huawei) y OIDs pertenecientes a las tablas reconocidas
(Huawei o ZTE), cuando el escenario del simulador es "success", la respuesta
debe ser un acknowledgment exitoso. Cuando el escenario es "error", la respuesta
debe contener el código de error SNMP configurado. Cuando el escenario es
"timeout", la respuesta debe indicar timeout.

**Validates: Requirements 11.1, 11.2**
"""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.config import SimulatorConfig
from olt_perf_tester.simulator.server import OLTSimulator


# --- OID base constants ---

# Huawei tables
HW_ONT_TABLE = "1.3.6.1.4.1.2011.6.128.1.1.2.43.1"
HW_SRV_FLOW_TABLE = "1.3.6.1.4.1.2011.5.14.5.2.1"
HW_BUNDLE_TABLE = "1.3.6.1.4.1.2011.5.14.5.6.1"

# ZTE tables
ZTE_ONT_MGMT_TABLE = "1.3.6.1.4.1.3902.1082.500.10.2.3.3.1"
ZTE_PROFILE_TABLE = "1.3.6.1.4.1.3902.1082.500.2.2.1.5.1"
ZTE_SRV_PORT_TABLE = "1.3.6.1.4.1.3902.1082.110.5.2.2.1"
ZTE_PERF_STATS_TABLE = "1.3.6.1.4.1.3902.1082.110.21.2.2.1"

HUAWEI_TABLES = [HW_ONT_TABLE, HW_SRV_FLOW_TABLE, HW_BUNDLE_TABLE]
ZTE_TABLES = [ZTE_ONT_MGMT_TABLE, ZTE_PROFILE_TABLE, ZTE_SRV_PORT_TABLE, ZTE_PERF_STATS_TABLE]

# rowStatus values for destroy
ROW_STATUS_DESTROY_STANDARD = 6
ROW_STATUS_DESTROY_HUAWEI_ONT = 5

# Valid SNMP error codes for error scenario testing
SNMP_ERROR_CODES = [
    "genErr",
    "noAccess",
    "wrongType",
    "wrongValue",
    "noCreation",
    "inconsistentValue",
    "resourceUnavailable",
]


# --- Strategies ---

oid_suffix = st.integers(min_value=1, max_value=999).map(lambda n: f".{n}.{n + 1}")

snmp_value = st.one_of(
    st.integers(min_value=0, max_value=65535),
    st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=("L", "N"))),
)

snmp_type = st.sampled_from(["integer", "octetstring", "integer32"])


def _destroy_oid_value_list(tables: list[str], row_status_value: int) -> st.SearchStrategy:
    """Build a strategy for a list of (oid, value, type) with rowStatus=destroy."""
    extra_oids = st.lists(
        st.tuples(
            st.sampled_from(tables).flatmap(lambda base: oid_suffix.map(lambda s: base + s)),
            snmp_value,
            snmp_type,
        ),
        min_size=0,
        max_size=5,
    )

    row_status_oid = st.sampled_from(tables).flatmap(
        lambda base: oid_suffix.map(lambda s: base + s)
    )

    @st.composite
    def build(draw):
        extras = draw(extra_oids)
        rs_oid = draw(row_status_oid)
        rs_entry = (rs_oid, row_status_value, "integer")
        return extras + [rs_entry]

    return build()


# Huawei destroy with standard rowStatus=6 (for service flow / bundle tables)
huawei_destroy_std = _destroy_oid_value_list(HUAWEI_TABLES, ROW_STATUS_DESTROY_STANDARD)
# Huawei destroy with rowStatus=5 (for ONT table)
huawei_destroy_ont = _destroy_oid_value_list(HUAWEI_TABLES, ROW_STATUS_DESTROY_HUAWEI_ONT)
# ZTE destroy with standard rowStatus=6
zte_destroy = _destroy_oid_value_list(ZTE_TABLES, ROW_STATUS_DESTROY_STANDARD)

error_code_strategy = st.sampled_from(SNMP_ERROR_CODES)


# --- Tests: Success scenario ---


@settings(max_examples=100)
@given(oid_values=huawei_destroy_std)
def test_success_destroy_huawei_std(oid_values: list) -> None:
    """Success scenario: Huawei destroy with rowStatus=6 returns ACK.

    **Validates: Requirements 11.1, 11.2**
    """
    sim = OLTSimulator(SimulatorConfig(olt_model="huawei", scenario="success"))
    resp = sim.handle_set(oid_values)

    assert resp.success is True, f"Expected success but got error: {resp.error_message}"
    assert resp.oid_values == oid_values, "OID values should be echoed back"


@settings(max_examples=100)
@given(oid_values=huawei_destroy_ont)
def test_success_destroy_huawei_ont_rowstatus5(oid_values: list) -> None:
    """Success scenario: Huawei ONT destroy with rowStatus=5 returns ACK.

    **Validates: Requirements 11.1, 11.2**
    """
    sim = OLTSimulator(SimulatorConfig(olt_model="huawei", scenario="success"))
    resp = sim.handle_set(oid_values)

    assert resp.success is True, f"Expected success but got error: {resp.error_message}"
    assert resp.oid_values == oid_values, "OID values should be echoed back"


@settings(max_examples=100)
@given(oid_values=zte_destroy)
def test_success_destroy_zte(oid_values: list) -> None:
    """Success scenario: ZTE destroy with rowStatus=6 returns ACK.

    **Validates: Requirements 11.1, 11.2**
    """
    sim = OLTSimulator(SimulatorConfig(olt_model="zte", scenario="success"))
    resp = sim.handle_set(oid_values)

    assert resp.success is True, f"Expected success but got error: {resp.error_message}"
    assert resp.oid_values == oid_values, "OID values should be echoed back"


# --- Tests: Error scenario ---


@settings(max_examples=100)
@given(oid_values=huawei_destroy_std, error_code=error_code_strategy)
def test_error_destroy_huawei(oid_values: list, error_code: str) -> None:
    """Error scenario: Huawei destroy returns configured error code.

    **Validates: Requirements 11.1, 11.2**
    """
    sim = OLTSimulator(
        SimulatorConfig(olt_model="huawei", scenario="error", error_code=error_code)
    )
    resp = sim.handle_set(oid_values)

    assert resp.success is False
    assert resp.error_code == error_code, (
        f"Expected error_code={error_code!r}, got {resp.error_code!r}"
    )


@settings(max_examples=100)
@given(oid_values=zte_destroy, error_code=error_code_strategy)
def test_error_destroy_zte(oid_values: list, error_code: str) -> None:
    """Error scenario: ZTE destroy returns configured error code.

    **Validates: Requirements 11.1, 11.2**
    """
    sim = OLTSimulator(
        SimulatorConfig(olt_model="zte", scenario="error", error_code=error_code)
    )
    resp = sim.handle_set(oid_values)

    assert resp.success is False
    assert resp.error_code == error_code, (
        f"Expected error_code={error_code!r}, got {resp.error_code!r}"
    )


# --- Tests: Timeout scenario ---


@settings(max_examples=100)
@given(oid_values=huawei_destroy_std)
def test_timeout_destroy_huawei(oid_values: list) -> None:
    """Timeout scenario: Huawei destroy returns timeout indication.

    **Validates: Requirements 11.1, 11.2**
    """
    sim = OLTSimulator(SimulatorConfig(olt_model="huawei", scenario="timeout"))
    resp = sim.handle_set(oid_values)

    assert resp.success is False
    assert resp.error_code == "timeout", (
        f"Expected error_code='timeout', got {resp.error_code!r}"
    )
    assert "timeout" in resp.error_message.lower(), (
        f"Expected timeout in error_message, got {resp.error_message!r}"
    )


@settings(max_examples=100)
@given(oid_values=zte_destroy)
def test_timeout_destroy_zte(oid_values: list) -> None:
    """Timeout scenario: ZTE destroy returns timeout indication.

    **Validates: Requirements 11.1, 11.2**
    """
    sim = OLTSimulator(SimulatorConfig(olt_model="zte", scenario="timeout"))
    resp = sim.handle_set(oid_values)

    assert resp.success is False
    assert resp.error_code == "timeout", (
        f"Expected error_code='timeout', got {resp.error_code!r}"
    )
    assert "timeout" in resp.error_message.lower(), (
        f"Expected timeout in error_message, got {resp.error_message!r}"
    )
