# Feature: web-pro-enhancements
# Properties 3, 4, 5: OLTDeviceStore property tests
"""
Property tests for OLTDeviceStore covering:

- Property 3: Round-trip del OLT Device Store
- Property 4: Validación de dirección IP/hostname
- Property 5: Unicidad de nombre de OLT

Uses Hypothesis with at least 100 iterations per property.
"""

from __future__ import annotations

import re
import sqlite3

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.web.olt_store import OLTDevice, OLTDeviceStore


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

_name_st = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyz0123456789-_",
    min_size=1,
    max_size=30,
)

_valid_ipv4_st = st.tuples(
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=0, max_value=255),
).map(lambda t: f"{t[0]}.{t[1]}.{t[2]}.{t[3]}")

_snmp_community_st = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyz0123456789",
    min_size=1,
    max_size=20,
)

_model_st = st.sampled_from(["huawei", "zte"])

_snmp_port_st = st.integers(min_value=1, max_value=65535)

_shelf_st = st.integers(min_value=0, max_value=15)

_slot_st = st.integers(min_value=0, max_value=15)

_cli_username_st = st.one_of(
    st.none(),
    st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789", min_size=1, max_size=20),
)

_cli_password_st = st.one_of(
    st.none(),
    st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789", min_size=1, max_size=20),
)

_cli_protocol_st = st.one_of(st.none(), st.sampled_from(["telnet", "ssh"]))

_cli_port_st = st.one_of(
    st.none(),
    st.integers(min_value=1, max_value=65535),
)


def _olt_device_st(name: st.SearchStrategy[str] | None = None) -> st.SearchStrategy[OLTDevice]:
    """Strategy that generates a valid OLTDevice."""
    return st.builds(
        OLTDevice,
        id=st.none(),
        name=name or _name_st,
        ip_address=_valid_ipv4_st,
        snmp_community=_snmp_community_st,
        snmp_port=_snmp_port_st,
        model=_model_st,
        shelf=_shelf_st,
        slot=_slot_st,
        cli_username=_cli_username_st,
        cli_password=_cli_password_st,
        cli_protocol=_cli_protocol_st,
        cli_port=_cli_port_st,
        created_at=st.just(""),
        updated_at=st.just(""),
    )


# ---------------------------------------------------------------------------
# Strategies for Property 4 — IP/hostname validation
# ---------------------------------------------------------------------------

# Valid IPv4: 4 octets 0-255
_valid_ipv4_for_validation = st.tuples(
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=0, max_value=255),
).map(lambda t: f"{t[0]}.{t[1]}.{t[2]}.{t[3]}")

# Valid hostname: starts with letter, contains only alphanumerics and hyphens
_valid_hostname_st = st.from_regex(r"[a-zA-Z][a-zA-Z0-9\-]*", fullmatch=True).filter(
    lambda s: 1 <= len(s) <= 50
)

# Invalid IP/hostname: strings that are neither valid IPv4 nor valid hostname
_IPV4_RE = re.compile(
    r"^(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(?:25[0-5]|2[0-4]\d|[01]?\d\d?)$"
)
_HOSTNAME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9-]*$")


def _is_valid_ip_or_hostname(s: str) -> bool:
    if not s:
        return False
    return bool(_IPV4_RE.match(s)) or bool(_HOSTNAME_RE.match(s))


_invalid_ip_hostname_st = st.text(min_size=1, max_size=50).filter(
    lambda s: not _is_valid_ip_or_hostname(s)
)


# ---------------------------------------------------------------------------
# Property 3 — Round-trip del OLT Device Store
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(device=_olt_device_st())
def test_property_3_round_trip_olt_device_store(
    device: OLTDevice,
    tmp_path_factory,
) -> None:
    # Feature: web-pro-enhancements, Property 3: Round-trip del OLT Device Store
    """For any valid OLTDevice with arbitrary fields, creating it in the store
    and retrieving by ID should return identical fields.

    **Validates: Requirements 3.1, 3.2**
    """
    db_path = str(tmp_path_factory.mktemp("db") / "test.db")
    store = OLTDeviceStore(db_path=db_path)
    store.initialize()
    try:
        created = store.create(device)
        assert created.id is not None, "Created device must have an ID"

        fetched = store.get_by_id(created.id)
        assert fetched is not None, f"Device with ID {created.id} not found"

        # All user-provided fields must match
        assert fetched.name == device.name
        assert fetched.ip_address == device.ip_address
        assert fetched.snmp_community == device.snmp_community
        assert fetched.snmp_port == device.snmp_port
        assert fetched.model == device.model
        assert fetched.shelf == device.shelf
        assert fetched.slot == device.slot
        assert fetched.cli_username == device.cli_username
        assert fetched.cli_password == device.cli_password
        assert fetched.cli_protocol == device.cli_protocol
        assert fetched.cli_port == device.cli_port

        # Timestamps must be populated by the DB
        assert fetched.created_at != ""
        assert fetched.updated_at != ""
    finally:
        store.close()


# ---------------------------------------------------------------------------
# Property 4 — Validación de dirección IP/hostname
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(ip=_valid_ipv4_for_validation)
def test_property_4_valid_ipv4_accepted(ip: str) -> None:
    # Feature: web-pro-enhancements, Property 4: Validación de dirección IP/hostname
    """validate_ip must return True for any valid IPv4 address (4 octets 0-255).

    **Validates: Requirements 3.7**
    """
    store = OLTDeviceStore.__new__(OLTDeviceStore)
    assert store.validate_ip(ip) is True, f"Valid IPv4 {ip!r} was rejected"


@settings(max_examples=100)
@given(hostname=_valid_hostname_st)
def test_property_4_valid_hostname_accepted(hostname: str) -> None:
    # Feature: web-pro-enhancements, Property 4: Validación de dirección IP/hostname
    """validate_ip must return True for any valid hostname (starts with letter,
    contains only alphanumerics and hyphens).

    **Validates: Requirements 3.7**
    """
    store = OLTDeviceStore.__new__(OLTDeviceStore)
    assert store.validate_ip(hostname) is True, f"Valid hostname {hostname!r} was rejected"


@settings(max_examples=100)
@given(invalid=_invalid_ip_hostname_st)
def test_property_4_invalid_ip_hostname_rejected(invalid: str) -> None:
    # Feature: web-pro-enhancements, Property 4: Validación de dirección IP/hostname
    """validate_ip must return False for any string that is neither a valid IPv4
    nor a valid hostname.

    **Validates: Requirements 3.7**
    """
    store = OLTDeviceStore.__new__(OLTDeviceStore)
    assert store.validate_ip(invalid) is False, (
        f"Invalid IP/hostname {invalid!r} was accepted"
    )


# ---------------------------------------------------------------------------
# Property 5 — Unicidad de nombre de OLT
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(
    name=_name_st,
    device1=_olt_device_st(),
    device2=_olt_device_st(),
)
def test_property_5_unique_name_constraint(
    name: str,
    device1: OLTDevice,
    device2: OLTDevice,
    tmp_path_factory,
) -> None:
    # Feature: web-pro-enhancements, Property 5: Unicidad de nombre de OLT
    """For any pair of OLTDevices with the same name, the second creation must
    fail with IntegrityError, and the DB must contain exactly one record with
    that name.

    **Validates: Requirements 3.8**
    """
    db_path = str(tmp_path_factory.mktemp("db") / "test.db")
    store = OLTDeviceStore(db_path=db_path)
    store.initialize()
    try:
        # Force both devices to have the same name
        device1.name = name
        device2.name = name

        # First creation must succeed
        created = store.create(device1)
        assert created.id is not None

        # Second creation must fail with IntegrityError
        try:
            store.create(device2)
            raise AssertionError(
                f"Second create with name={name!r} should have raised IntegrityError"
            )
        except sqlite3.IntegrityError:
            pass  # Expected

        # DB must contain exactly one record with that name
        found = store.get_by_name(name)
        assert found is not None, f"No record found with name={name!r}"
        assert found.name == name

        # Verify only one record exists with that name via list_all
        all_devices = store.list_all()
        matching = [d for d in all_devices if d.name == name]
        assert len(matching) == 1, (
            f"Expected exactly 1 device with name={name!r}, found {len(matching)}"
        )
    finally:
        store.close()
