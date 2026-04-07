"""Cálculo de ifIndex y srvPortIndex por vendor (Huawei / ZTE)."""

from __future__ import annotations


def huawei_if_index(shelf: int, slot: int, port: int) -> int:
    """Calcula el ifIndex para Huawei MA5800 (interfaces GPON).

    Formato MA5800: 0xFA00 + byte(slot * 32 + port) + 0x00
    El prefijo 0xFA identifica interfaces GPON en la MIB hwGponDeviceOntTable.

    Ejemplo:
        huawei_if_index(0, 4, 0)  → 4194336768  (0xFA008000)
        huawei_if_index(0, 4, 2)  → 4194337280  (0xFA008200)
        huawei_if_index(0, 4, 14) → 4194340352  (0xFA008E00)
    """
    if shelf < 0:
        raise ValueError(f"shelf debe ser >= 0, recibido: {shelf}")
    if slot < 0:
        raise ValueError(f"slot debe ser >= 0, recibido: {slot}")
    if port < 0:
        raise ValueError(f"port debe ser >= 0, recibido: {port}")

    slot_port_byte = slot * 32 + port
    return (0xFA << 24) | (shelf << 16) | (slot_port_byte << 8)


def zte_if_index(shelf: int, slot: int, port: int) -> int:
    """Calcula el ifIndex para ZTE C600.

    Fórmula: 0x11 + hex(shelf).zfill(2) + hex(slot).zfill(2) + hex(port).zfill(2)
    Mínimos: shelf=1, slot=1, port=1.

    Ejemplo:
        zte_if_index(1, 1, 1) → 285220097  (0x11010101)
    """
    if shelf < 1:
        raise ValueError(f"shelf debe ser >= 1, recibido: {shelf}")
    if slot < 1:
        raise ValueError(f"slot debe ser >= 1, recibido: {slot}")
    if port < 1:
        raise ValueError(f"port debe ser >= 1, recibido: {port}")

    return int(f"11{shelf:02x}{slot:02x}{port:02x}", 16)


def zte_srv_port_index(onu_id: int, srv_port_id: int) -> int:
    """Calcula el srvPortIndex para ZTE C600.

    Fórmula: 0x18 + hex(onuId).zfill(2) + hex(srvPortId).zfill(2) + 00
    Mínimos: onu_id=1, srv_port_id=1.

    Ejemplo:
        zte_srv_port_index(1, 2) → 403395072  (0x18010200)
    """
    if onu_id < 1:
        raise ValueError(f"onu_id debe ser >= 1, recibido: {onu_id}")
    if srv_port_id < 1:
        raise ValueError(f"srv_port_id debe ser >= 1, recibido: {srv_port_id}")

    return int(f"18{onu_id:02x}{srv_port_id:02x}00", 16)
