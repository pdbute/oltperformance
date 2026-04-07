"""Unit tests for OLTDeviceStore."""

from __future__ import annotations

import os
import sqlite3
import tempfile

import pytest

from olt_perf_tester.web.olt_store import OLTDevice, OLTDeviceStore


def _make_device(**overrides) -> OLTDevice:
    defaults = dict(
        id=None,
        name="test-olt",
        ip_address="192.168.1.1",
        snmp_community="public",
        snmp_port=161,
        model="huawei",
        shelf=0,
        slot=0,
        cli_username=None,
        cli_password=None,
        cli_protocol=None,
        cli_port=None,
        created_at="",
        updated_at="",
    )
    defaults.update(overrides)
    return OLTDevice(**defaults)


@pytest.fixture()
def store(tmp_path):
    db_path = str(tmp_path / "test.db")
    s = OLTDeviceStore(db_path=db_path)
    s.initialize()
    yield s
    s.close()


class TestCreateAndRetrieve:
    def test_create_returns_device_with_id(self, store):
        device = _make_device()
        created = store.create(device)
        assert created.id is not None
        assert created.name == "test-olt"
        assert created.ip_address == "192.168.1.1"
        assert created.model == "huawei"

    def test_get_by_id(self, store):
        created = store.create(_make_device())
        fetched = store.get_by_id(created.id)
        assert fetched is not None
        assert fetched.id == created.id
        assert fetched.name == created.name

    def test_get_by_name(self, store):
        store.create(_make_device(name="my-olt"))
        fetched = store.get_by_name("my-olt")
        assert fetched is not None
        assert fetched.name == "my-olt"

    def test_get_by_id_not_found(self, store):
        assert store.get_by_id(9999) is None

    def test_get_by_name_not_found(self, store):
        assert store.get_by_name("nonexistent") is None


class TestListAll:
    def test_empty(self, store):
        assert store.list_all() == []

    def test_multiple_devices(self, store):
        store.create(_make_device(name="olt-a", ip_address="10.0.0.1"))
        store.create(_make_device(name="olt-b", ip_address="10.0.0.2"))
        devices = store.list_all()
        assert len(devices) == 2
        assert devices[0].name == "olt-a"
        assert devices[1].name == "olt-b"


class TestUpdate:
    def test_update_fields(self, store):
        created = store.create(_make_device())
        created.ip_address = "10.0.0.99"
        created.snmp_community = "private"
        updated = store.update(created)
        assert updated.ip_address == "10.0.0.99"
        assert updated.snmp_community == "private"

    def test_update_nonexistent_raises(self, store):
        device = _make_device(id=9999)
        with pytest.raises(ValueError, match="no encontrado"):
            store.update(device)

    def test_update_without_id_raises(self, store):
        device = _make_device(id=None)
        with pytest.raises(ValueError, match="debe tener un ID"):
            store.update(device)


class TestDelete:
    def test_delete_existing(self, store):
        created = store.create(_make_device())
        assert store.delete(created.id) is True
        assert store.get_by_id(created.id) is None

    def test_delete_nonexistent(self, store):
        assert store.delete(9999) is False


class TestUniqueName:
    def test_duplicate_name_raises(self, store):
        store.create(_make_device(name="dup"))
        with pytest.raises(sqlite3.IntegrityError):
            store.create(_make_device(name="dup", ip_address="10.0.0.2"))


class TestModelConstraint:
    def test_invalid_model_raises(self, store):
        with pytest.raises(sqlite3.IntegrityError):
            store.create(_make_device(model="nokia"))


class TestValidateIP:
    def test_valid_ipv4(self, store):
        assert store.validate_ip("192.168.1.1") is True
        assert store.validate_ip("0.0.0.0") is True
        assert store.validate_ip("255.255.255.255") is True

    def test_invalid_ipv4(self, store):
        assert store.validate_ip("256.1.1.1") is False
        assert store.validate_ip("1.2.3") is False
        assert store.validate_ip("1.2.3.4.5") is False

    def test_valid_hostname(self, store):
        assert store.validate_ip("olt-huawei-01") is True
        assert store.validate_ip("myhost") is True

    def test_invalid_hostname(self, store):
        assert store.validate_ip("-invalid") is False
        assert store.validate_ip("123start") is False
        assert store.validate_ip("") is False

    def test_hostname_with_dots_is_not_valid_hostname(self, store):
        # Dots are not allowed in hostname pattern (only alphanumerics and hyphens)
        # But "a.b.c.d" could match IPv4 if valid octets
        assert store.validate_ip("host.example.com") is False


class TestCLIFields:
    def test_cli_fields_stored(self, store):
        device = _make_device(
            cli_username="admin",
            cli_password="secret",
            cli_protocol="ssh",
            cli_port=22,
        )
        created = store.create(device)
        fetched = store.get_by_id(created.id)
        assert fetched.cli_username == "admin"
        assert fetched.cli_password == "secret"
        assert fetched.cli_protocol == "ssh"
        assert fetched.cli_port == 22

    def test_cli_fields_nullable(self, store):
        created = store.create(_make_device())
        fetched = store.get_by_id(created.id)
        assert fetched.cli_username is None
        assert fetched.cli_password is None
        assert fetched.cli_protocol is None
        assert fetched.cli_port is None


class TestDegradedMode:
    def test_degraded_mode_on_bad_path(self):
        store = OLTDeviceStore(db_path="/nonexistent/path/db.sqlite")
        store.initialize()
        # In degraded mode, operations should not crash
        assert store.list_all() == []
        assert store.get_by_id(1) is None
        assert store.delete(1) is False
        with pytest.raises(RuntimeError, match="modo degradado"):
            store.create(_make_device())
