# FDM Service Element SNMP OID Reference

## Huawei OLT - Service Port (srv-port) Creation

**JSON File:** `local/huawei-management-teco.json`
**Service Element:** `HwOltSrvPortConfigElement`
**MIB Table:** `hwExtSrvFlowTable` (1.3.6.1.4.1.2011.5.14.5.2.1)
**Table Index:** `extSrvFlowIndex` = Service Port ID (generated or auto-assigned)

---

## SNMP SETs Executed on create()

**Table Index Variable:** `<extSrvFlowIndex>` = Service Port ID (auto-generated or assigned)

All OIDs follow the pattern: `1.3.6.1.4.1.2011.5.14.5.2.1.<column>.<extSrvFlowIndex>`

### 1st SET - Service Flow Creation + Configuration

| # | Parameter | OID Column | Full OID Pattern | Type | Source Value |
|---|-----------|------------|------------------|------|--------------|
| 1 | para1 (Shelf) | .2 | 1.3.6.1.4.1.2011.5.14.5.2.1.2.<extSrvFlowIndex> | Integer32 | ont.getShelfId() |
| 2 | para2 (Slot) | .3 | 1.3.6.1.4.1.2011.5.14.5.2.1.3.<extSrvFlowIndex> | Integer32 | ont.getSlotId() |
| 3 | para3 (Port) | .4 | 1.3.6.1.4.1.2011.5.14.5.2.1.4.<extSrvFlowIndex> | Integer32 | ont.getPortId() |
| 4 | para4 (OntId) | .5 | 1.3.6.1.4.1.2011.5.14.5.2.1.5.<extSrvFlowIndex> | Integer32 | ont.getOntId() |
| 5 | para5 (GemPort) | .6 | 1.3.6.1.4.1.2011.5.14.5.2.1.6.<extSrvFlowIndex> | Integer32 | JSON: gemPort |
| 6 | paraType | .7 | 1.3.6.1.4.1.2011.5.14.5.2.1.7.<extSrvFlowIndex> | Integer | 4 = gpon (from JSON: type) |
| 7 | vlanId | .8 | 1.3.6.1.4.1.2011.5.14.5.2.1.8.<extSrvFlowIndex> | Integer32 | JSON: vlanId (resolved) |
| 8 | receiveTrafficDescrIndex | .9 | 1.3.6.1.4.1.2011.5.14.5.2.1.9.<extSrvFlowIndex> | Integer32 | Traffic profile index (US) |
| 9 | transmitTrafficDescrIndex | .10 | 1.3.6.1.4.1.2011.5.14.5.2.1.10.<extSrvFlowIndex> | Integer32 | Traffic profile index (DS) |
| 10 | multiServiceType | .11 | 1.3.6.1.4.1.2011.5.14.5.2.1.11.<extSrvFlowIndex> | Integer | 1 = byUserVlan (from JSON: multiServiceType) |
| 11 | multiServiceUserPara | .12 | 1.3.6.1.4.1.2011.5.14.5.2.1.12.<extSrvFlowIndex> | Integer32 | JSON: multiServiceUserPara (resolved) |
| 12 | tagTransform | .18 | 1.3.6.1.4.1.2011.5.14.5.2.1.18.<extSrvFlowIndex> | Integer | 2 = translate (from JSON: tagTransform) |
| 13 | **rowStatus** | **.15** | **1.3.6.1.4.1.2011.5.14.5.2.1.15.<extSrvFlowIndex>** | **Integer** | **6 = createAndGo** ← Triggers creation |

### 2nd SET - Description (if descInfo provided)

| Parameter | OID Column | Full OID Pattern | Type | Source Value |
|-----------|------------|------------------|------|--------------|
| descInfo | .17 | 1.3.6.1.4.1.2011.5.14.5.2.1.17.<extSrvFlowIndex> | OctetString | JSON: descInfo |

---

## Optional OIDs (conditionally set)

Set only if `tagTransform` = `translateAndAdd` (enum value 3):

| Parameter | OID Column | Full OID Pattern | Type | Source |
|-----------|------------|------------------|------|--------|
| nNIInnerVlanId | .25 | 1.3.6.1.4.1.2011.5.14.5.2.1.25.<extSrvFlowIndex> | Integer32 | JSON: nNIInnerVlanId |

---

## Enum Values Reference

### paraType
- 4 = gpon (used in this template)

### multiServiceType
- 1 = byUserVlan (used in this template)

### tagTransform
- 0 = add
- 1 = transparent
- 2 = translate ← (used in this template)
- 3 = translateAndAdd
- 4 = addDouble
- 5 = translateDouble
- 6 = translateAndRemove
- 7 = remove
- 8 = removeDouble

### rowStatus
- 6 = createAndGo ← (used to trigger creation)
- 5 = destroy (used to delete)
- 1 = active (read-only status)

---

## Example SNMP Commands

**Assuming:** `extSrvFlowIndex` = 123 (Service Port ID assigned by OLT)

### Creation SET (13 OIDs)
```bash
snmpset -v 2c -c public 192.168.1.100 \
  1.3.6.1.4.1.2011.5.14.5.2.1.2.123 i 0 \
  1.3.6.1.4.1.2011.5.14.5.2.1.3.123 i 0 \
  1.3.6.1.4.1.2011.5.14.5.2.1.4.123 i 0 \
  1.3.6.1.4.1.2011.5.14.5.2.1.5.123 i 3 \
  1.3.6.1.4.1.2011.5.14.5.2.1.6.123 i 2 \
  1.3.6.1.4.1.2011.5.14.5.2.1.7.123 i 4 \
  1.3.6.1.4.1.2011.5.14.5.2.1.8.123 i 100 \
  1.3.6.1.4.1.2011.5.14.5.2.1.9.123 i 1 \
  1.3.6.1.4.1.2011.5.14.5.2.1.10.123 i 1 \
  1.3.6.1.4.1.2011.5.14.5.2.1.11.123 i 1 \
  1.3.6.1.4.1.2011.5.14.5.2.1.12.123 i 101 \
  1.3.6.1.4.1.2011.5.14.5.2.1.18.123 i 2 \
  1.3.6.1.4.1.2011.5.14.5.2.1.15.123 i 6
```

### Description SET
```bash
snmpset -v 2c -c public 192.168.1.100 \
  1.3.6.1.4.1.2011.5.14.5.2.1.17.123 s "NO_DESCRIPTION"
```

---

## Code Path

```
JSON: local/huawei-management-teco.json
  ↓
HwOltSrvPortConfigElement.create()
  ↓
HuaweiOlt.createSrvPort()
  ↓
HuaweiBaseSnmpv2.setSrvPort()
  ↓
SNMP SET operations above
```
