# FDM Service Element SNMP OID Reference

## ZTE OLT - Service Port C600 (ZteOltSrvPortC600Config) Creation

**JSON File:** `local/zte-management-teco.json`
**Service Element:** `ZteOltSrvPortC600ConfigElement`
**MIB Table:** `ZxAnSrvPortConfTable` (1.3.6.1.4.1.3902.1082.110.5.2.2.1)
**Table Indexes:**
- `ifIndex` = PON Interface Index (computed using `makeIfIndex(shelfId, slotId, portId)`)
- `srvPortIndex` = Service Port Index (computed from ONT ID + Service Port ID)

---

## SNMP SETs Executed on create()

**Index Computations:**

1. **ifIndex** = `makeIfIndex(shelfId, slotId, portId)`
   - Formula: `0x11 + hex(shelfId).zfill(2) + hex(slotId).zfill(2) + hex(portId).zfill(2)`
   - **Note:** In ZTE, minimum values are shelfId=1, slotId=1, portId=1 (unlike Huawei where 0 is allowed)
   - Example: shelfId=1, slotId=1, portId=1 → `0x11010101` → 285220097

2. **srvPortIndex** = `makeSrvPortIndex(onuId, srvPortId)`
   - Formula: `0x18 + hex(onuId).zfill(2) + hex(srvPortId).zfill(2) + 00`
   - Example: ontId=1, srvPortId=2 → `0x18010200` → 403395072

All OIDs follow the pattern: `1.3.6.1.4.1.3902.1082.110.5.2.2.1.<column>.<ifIndex>.<srvPortIndex>`

### Single SET - Service Port Creation + Configuration

| # | Parameter | OID Column | Full OID Pattern | Type | Source Value |
|---|-----------|------------|------------------|------|--------------|
| 1 | desc | .1 | 1.3.6.1.4.1.3902.1082.110.5.2.2.1.1.<ifIndex>.<srvPortIndex> | OctetString | JSON: desc |
| 2 | adminStatus | .2 | 1.3.6.1.4.1.3902.1082.110.5.2.2.1.2.<ifIndex>.<srvPortIndex> | Integer | 1 = up (default) |
| 3 | serviceMode | .4 | 1.3.6.1.4.1.3902.1082.110.5.2.2.1.4.<ifIndex>.<srvPortIndex> | Integer | 4 = tag (from JSON: serviceMode) |
| 4 | brgIfId | .5 | 1.3.6.1.4.1.3902.1082.110.5.2.2.1.5.<ifIndex>.<srvPortIndex> | Integer32 | JSON: brgIfId |
| 5 | userVid | .8 | 1.3.6.1.4.1.3902.1082.110.5.2.2.1.8.<ifIndex>.<srvPortIndex> | Integer32 | JSON: userVid (resolved) |
| 6 | cVid | .18 | 1.3.6.1.4.1.3902.1082.110.5.2.2.1.18.<ifIndex>.<srvPortIndex> | Integer32 | JSON: cVid (resolved) |
| 7 | **rowStatus** | **.50** | **1.3.6.1.4.1.3902.1082.110.5.2.2.1.50.<ifIndex>.<srvPortIndex>** | **Integer** | **6 = createAndGo** ← Triggers creation |

---

## Enum Values Reference

### serviceMode
- 1 = untag
- 2 = untagAndEtype
- 3 = cos
- 4 = tag ← (used in this template)
- 5 = tls
- 6 = tagAndEtype
- 7 = tagAndCos
- 8 = vlanRange
- 9 = vlanRangeAndEtype
- 10 = vlanRangeAndCos
- 11 = batchBindVlan
- 12 = doubleVlan
- 13 = doubleTlsVlan

### adminStatus
- 1 = up
- 2 = down

### rowStatus
- 6 = createAndGo ← (used to trigger creation)
- 5 = destroy (used to delete)
- 1 = active (read-only status)

---

## Example SNMP Command

**Assuming:**
- `ifIndex` = 285220097 (from makeIfIndex: shelfId=1, slotId=1, portId=1)
- `srvPortIndex` = 403395072 (from makeSrvPortIndex: ontId=1, srvPortId=2)
- `userVid` = 101, `cVid` = 100

### Creation SET (7 OIDs)
```bash
snmpset -v 2c -c public 192.168.1.100 \
  1.3.6.1.4.1.3902.1082.110.5.2.2.1.1.285220097.403395072 s "Gestion" \
  1.3.6.1.4.1.3902.1082.110.5.2.2.1.2.285220097.403395072 i 1 \
  1.3.6.1.4.1.3902.1082.110.5.2.2.1.4.285220097.403395072 i 4 \
  1.3.6.1.4.1.3902.1082.110.5.2.2.1.5.285220097.403395072 i 1 \
  1.3.6.1.4.1.3902.1082.110.5.2.2.1.8.285220097.403395072 i 101 \
  1.3.6.1.4.1.3902.1082.110.5.2.2.1.18.285220097.403395072 i 100 \
  1.3.6.1.4.1.3902.1082.110.5.2.2.1.50.285220097.403395072 i 6
```

---

## Code Path

```
JSON: local/zte-management-teco.json
  ↓
ZteOltSrvPortC600ConfigElement.create()
  ↓
ZteOlt.createSrvPort()
  ↓
ZteSnmpBase.setSrvPort()
  ↓
SNMP SET operations above
```

---

## Related Service Element

**ZteOltPerformanceCurrentStatus** (also in JSON)
- Enables performance statistics collection on the service port
- Performs **SNMP SET** on `ZxAnSrvPortCurrStatsTable` (OID 1.3.6.1.4.1.3902.1082.110.21.2.2.1)
- Sets `rowStatus=createAndGo` to enable monitoring
- After creation, performance metrics can be read via SNMP GET (read-only)
