# FDM Service Element SNMP OID Reference

## ZTE OLT - Service Port C600 + Max CPE Configuration

**JSON File:** `local/zte-hsi-teco.json`
**Service Elements:**
1. `ZteOltSrvPortC600ConfigElement` - Service Port Creation
2. `ZteOltMaxCpeConfigElement` - CPE Count Limiting
3. `ZteOltPerformanceCurrentStatusElement` - Performance Monitoring (read-only)

---

## 1. Service Port Creation (ZteOltSrvPortC600Config)

**MIB Table:** `ZxAnSrvPortConfTable` (1.3.6.1.4.1.3902.1082.110.5.2.2.1)
**Table Indexes:**
- `ifIndex` = PON Interface Index (computed using `makeIfIndex(shelfId, slotId, portId)`)
- `srvPortIndex` = Service Port Index (computed from ONT ID + Service Port ID)

**JSON Configuration:**
```json
{
  "srvPortId": 1,
  "brgIfId": 1,
  "desc": "Datos",
  "serviceMode": "tag",
  "userVid": "$teco-u-vlan-hsi",
  "cVid": "$teco-s-vlan-hsi",
  "qinqStatus": "disabled"
}
```

**Index Computations:**

1. **ifIndex** = `makeIfIndex(shelfId, slotId, portId)`
   - Formula: `0x11 + hex(shelfId).zfill(2) + hex(slotId).zfill(2) + hex(portId).zfill(2)`
   - **Note:** In ZTE, minimum values are shelfId=1, slotId=1, portId=1 (unlike Huawei where 0 is allowed)
   - Example: shelfId=1, slotId=1, portId=1 → `0x11010101` → 285220097

2. **srvPortIndex** = `makeSrvPortIndex(onuId, srvPortId)`
   - Formula: `0x18 + hex(onuId).zfill(2) + hex(srvPortId).zfill(2) + 00`
   - Example: ontId=1, srvPortId=1 → `0x18010100` → 403394816

### SNMP SETs for Service Port

| # | Parameter | OID Column | Full OID Pattern | Type | Value |
|---|-----------|------------|------------------|------|-------|
| 1 | desc | .1 | 1.3.6.1.4.1.3902.1082.110.5.2.2.1.1.<ifIndex>.<srvPortIndex> | OctetString | "Datos" |
| 2 | adminStatus | .2 | 1.3.6.1.4.1.3902.1082.110.5.2.2.1.2.<ifIndex>.<srvPortIndex> | Integer | 1 = up |
| 3 | serviceMode | .4 | 1.3.6.1.4.1.3902.1082.110.5.2.2.1.4.<ifIndex>.<srvPortIndex> | Integer | 4 = tag |
| 4 | brgIfId | .5 | 1.3.6.1.4.1.3902.1082.110.5.2.2.1.5.<ifIndex>.<srvPortIndex> | Integer32 | 1 |
| 5 | userVid | .8 | 1.3.6.1.4.1.3902.1082.110.5.2.2.1.8.<ifIndex>.<srvPortIndex> | Integer32 | <resolved_user_vlan> |
| 6 | cVid | .18 | 1.3.6.1.4.1.3902.1082.110.5.2.2.1.18.<ifIndex>.<srvPortIndex> | Integer32 | <resolved_cvlan> |
| 7 | **rowStatus** | **.50** | **1.3.6.1.4.1.3902.1082.110.5.2.2.1.50.<ifIndex>.<srvPortIndex>** | **Integer** | **6 = createAndGo** |

### Service Port SNMP Example

**Assuming:**
- `ifIndex` = 285220097 (from makeIfIndex: shelfId=1, slotId=1, portId=1)
- `srvPortIndex` = 403394816 (from makeSrvPortIndex: ontId=1, srvPortId=1)
- `userVid` = 101, `cVid` = 100

```bash
snmpset -v 2c -c public 192.168.1.100 \
  1.3.6.1.4.1.3902.1082.110.5.2.2.1.1.285220097.403394816 s "Datos" \
  1.3.6.1.4.1.3902.1082.110.5.2.2.1.2.285220097.403394816 i 1 \
  1.3.6.1.4.1.3902.1082.110.5.2.2.1.4.285220097.403394816 i 4 \
  1.3.6.1.4.1.3902.1082.110.5.2.2.1.5.285220097.403394816 i 1 \
  1.3.6.1.4.1.3902.1082.110.5.2.2.1.8.285220097.403394816 i 101 \
  1.3.6.1.4.1.3902.1082.110.5.2.2.1.18.285220097.403394816 i 100 \
  1.3.6.1.4.1.3902.1082.110.5.2.2.1.50.285220097.403394816 i 6
```

---

## 2. Max CPE Configuration (ZteOltMaxCpe)

**Service Element:** `ZteOltMaxCpeConfigElement`
**Execution Order:** Runs after `ZteOltPerformanceCurrentStatus` (has `preElement` dependency)

**JSON Configuration:**
```json
{
  "preElement": "ZteOltPerformanceCurrentStatus",
  "gdStatus": "disabled",
  "maxLearnedMacs": 4,
  "vport": 1
}
```

**Purpose:** Limit number of MACs (CPE devices) that can learn on the service port

### SNMP Table and OIDs

**MIB Table:** `ZxAnSrvPortCurrentMaxMacLearn` (ZTE custom table)
**Functionality:** Sets maximum number of MAC addresses that can be learned on the service port

**Note:** Exact OIDs for ZteOltMaxCpe depend on the ZTE MIB definition for max MAC learning configuration. This is typically set via:
- Service port vport parameter
- Learning limit threshold
- Anti-spoofing configuration

### Execution Flow for Max CPE

```
ZteOltMaxCpeConfigElement.create()
  ↓
ZteOlt.setServiceFlowMaxMacLearn() OR equivalent
  ↓
SNMP SET on service port learning table
  ↓
Maximum MACs = 4
```

---

## 3. Performance Status (ZteOltPerformanceCurrentStatus)

**Service Element:** `ZteOltPerformanceCurrentStatusElement`
**Execution Order:** Runs after service port creation

**JSON Configuration:**
```json
{
  "preElement": "ZteOltSrvPortC600Config",
  "srvPortId": 1
}
```

**MIB Table:** `ZxAnSrvPortCurrStatsTable` (1.3.6.1.4.1.3902.1082.110.21.2.2.1)
**Table Indexes:**
- `ifIndex` = PON Port ID
- `zxAnSubIfIndex` = Service Port Index (computed using `makeSrvPortIndex(onuId, srvPortId)`)

### SNMP SET for Performance Current Status

| # | Parameter | OID Column | Full OID Pattern | Type | Value |
|---|-----------|------------|------------------|------|-------|
| 1 | **rowStatus** | **.50** | **1.3.6.1.4.1.3902.1082.110.21.2.2.1.50.<ifIndex>.<zxAnSubIfIndex>** | **Integer** | **6 = createAndGo** |

**Purpose:** Enables performance statistics collection/monitoring on the service port

### Performance Status SNMP Example

**Assuming:**
- `ifIndex` = 285220097 (from makeIfIndex: shelfId=1, slotId=1, portId=1)
- `zxAnSubIfIndex` = 403394816 (from makeSrvPortIndex: ontId=1, srvPortId=1)

```bash
snmpset -v 2c -c public 192.168.1.100 \
  1.3.6.1.4.1.3902.1082.110.21.2.2.1.50.285220097.403394816 i 6
```

**Note:** Once created with rowStatus=createAndGo, the OLT begins collecting performance statistics on this service port. The collected metrics can be read via SNMP GET:
- inOctets (.2), outOctets (.3) - byte counters
- inOctetRate (.4), outOctetRate (.5) - byte rates
- inPkts (.6), outPkts (.7) - packet counters

---

## Execution Order Summary

```
1. Create Service Port (ZteOltSrvPortC600Config)
   ├─ 7 SNMP SETs (service port configuration)
   └─ Result: Service port active

2. Enable Performance Statistics (ZteOltPerformanceCurrentStatus)
   ├─ 1 SNMP SET (rowStatus=createAndGo on stats table)
   └─ Result: Performance monitoring enabled

3. Set Max CPE (ZteOltMaxCpe)
   ├─ SNMP SETs (CPE limit configuration)
   └─ Result: Max 4 devices per service port
```

---

## Key Configuration Parameters

| Parameter | Source | Purpose | Value |
|-----------|--------|---------|-------|
| srvPortId | JSON | Service port identifier | 1 |
| brgIfId | JSON | Bridge/GEM port | 1 |
| serviceMode | JSON | VLAN processing | tag (4) |
| userVid | JSON | User VLAN | resolved from $teco-u-vlan-hsi |
| cVid | JSON | Service VLAN | resolved from $teco-s-vlan-hsi |
| gdStatus | JSON | Guard band status | disabled |
| maxLearnedMacs | JSON | Max CPE devices | 4 |
| vport | JSON | Virtual port | 1 |

---

## Code Path

```
JSON: local/zte-hsi-teco.json
  ↓
1. ZteOltSrvPortC600ConfigElement.create()
   └─ ZteOlt.createSrvPort()
      └─ ZteSnmpBase.setSrvPort()
         └─ SNMP SET (7 OIDs on ZxAnSrvPortConfTable)

2. ZteOltPerformanceCurrentStatusElement.create()
   └─ ZteOlt.createPerformanceCurrentStatus()
      └─ ZteSnmpBase.setSrvPortCurrStats()
         └─ SNMP SET (1 OID: rowStatus=6 on ZxAnSrvPortCurrStatsTable)

3. ZteOltMaxCpeConfigElement.create()
   └─ ZteOlt.setServiceFlowMaxMacLearn() [OR equivalent]
      └─ SNMP SET (CPE limit OIDs)
```

---

## Differences from Management Configuration

| Aspect | Management (zte-management-teco.json) | HSI (zte-hsi-teco.json) |
|--------|--------------------------------------|------------------------|
| Service Type | Management/Gestion | Data/HSI |
| Description | "Gestion" | "Datos" |
| Elements | 2 (Service Port + Performance) | 3 (+ Max CPE) |
| CPE Limiting | Not configured | Limited to 4 devices |
| srvPortId | 2 | 1 |

---

## serviceMode Enum Reference

- 1 = untag
- 2 = untagAndEtype
- 3 = cos
- 4 = tag ← (used in both management and HSI)
- 5 = tls
- 6 = tagAndEtype
- 7 = tagAndCos
- 8 = vlanRange
- 9 = vlanRangeAndEtype
- 10 = vlanRangeAndCos
- 11 = batchBindVlan
- 12 = doubleVlan
- 13 = doubleTlsVlan
