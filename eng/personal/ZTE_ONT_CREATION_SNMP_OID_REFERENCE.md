# FDM ONT Creation SNMP OID Reference

## ZTE OLT - ONT (Optical Network Terminal) Creation with Profile Mode

**File:** `lib/Devices/Olt/Zte/ZteC600/ZteC600Olt.py:42-88`
**SNMP Model:** `ZteC600SnmpBase`
**Auth Method:** SN (Serial Number)
**Profile Mode:** Line Profile + Service Profile (separate SNMP operations)

---

## MIB Tables

### Primary: ZxAnGponSrvOnuMgmtTable

**Base OID:** `1.3.6.1.4.1.3902.1082.500.10.2.3.3`

**Table Indexes:**
- `ifIndex` = PON Port Interface Index (computed via `makeIfIndex(shelfId, slotId, portId)`)
- `onuIndex` = ONT Identifier on PON

**Full OID Pattern:** `1.3.6.1.4.1.3902.1082.500.10.2.3.3.{ifIndex}.{onuIndex}`

### Secondary (Profile Mode Only): ZxAnPonSrvOnuSepPrfConfTable

**Base OID:** `1.3.6.1.4.1.3902.1082.500.2.2.1.5.1`

**Table Indexes:**
- `ifIndex` = PON Port Interface Index
- `onuIndex` = ONT Identifier
- `prfType` = Profile Type (1=line, 2=service)

**Full OID Pattern:** `1.3.6.1.4.1.3902.1082.500.2.2.1.5.1.{column}.{ifIndex}.{onuIndex}.{prfType}`

---

## Index Computations

### ifIndex Calculation

**Formula:** `makeIfIndex(shelfId, slotId, portId)`

```
ifIndex = 0x11 + hex(shelfId).zfill(2) + hex(slotId).zfill(2) + hex(portId).zfill(2)
```

**Note:** In ZTE, minimum values are shelfId=1, slotId=1, portId=1 (NOT 0)

**Example:** shelfId=1, slotId=1, portId=1 → `0x11010101` → 285220097

### onuIndex

Direct ONT ID from `ont.getOntId()`

---

## SNMP SET Operations for ONT Creation

### Phase 1: ONT Management Table (ZxAnGponSrvOnuMgmtTable)

Creates ONT with authentication method and optional configuration.

**Timeout:** 5 seconds

| # | Parameter | OID Column | Full OID | Type | Value/Source | Enum Value |
|---|-----------|------------|----------|------|-------------|-----------|
| 1 | typeName | .1 | 1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.1.<ifIndex>.<onuIndex> | OctetString | ont.getOnuType() | - |
| 2 | regMode | .5 | 1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.5.<ifIndex>.<onuIndex> | Integer | "regModeSn" | 1 (RegModeEnum.regModeSn) |
| 3 | sn | .6 | 1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.6.<ifIndex>.<onuIndex> | OctetString (Hex) | sn_hexa_format(serialNumber) | - |
| 4 | desc | .3 | 1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.3.<ifIndex>.<onuIndex> | OctetString | description (optional) | - |
| 5 | **rowStatus** | **.50** | **1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.50.<ifIndex>.<onuIndex>** | **Integer** | **createAndGo** | **6 (RowStatus)** |

**When Profile Mode is NOT used**, also set:

| # | Parameter | OID Column | Full OID | Type | Value |
|---|-----------|------------|----------|------|-------|
| 6 | vportMode | .11 | 1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.11.<ifIndex>.<onuIndex> | Integer | ont.getVportMode() |
| 7 | dbaMode | .12 | 1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.12.<ifIndex>.<onuIndex> | Integer | ont.getDbaMode() |
| 8 | usFecEnable | .16 | 1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.16.<ifIndex>.<onuIndex> | Integer | ont.getFecEnable() |

---

### Phase 2: ONT Profile Configuration (Profile Mode Only)

**Applies only when both lineProfile and serviceProfile are provided**

#### Call 1: Line Profile (prfType=1)

| # | Parameter | OID Column | Full OID | Type | Value |
|---|-----------|------------|----------|------|-------|
| 1 | prfName | .1 | 1.3.6.1.4.1.3902.1082.500.2.2.1.5.1.1.<ifIndex>.<onuIndex>.1 | OctetString | lineProfile |
| 2 | **rowStatus** | **.50** | **1.3.6.1.4.1.3902.1082.500.2.2.1.5.1.50.<ifIndex>.<onuIndex>.1** | **Integer** | **createAndGo** |

#### Call 2: Service Profile (prfType=2)

| # | Parameter | OID Column | Full OID | Type | Value |
|---|-----------|------------|----------|------|-------|
| 1 | prfName | .1 | 1.3.6.1.4.1.3902.1082.500.2.2.1.5.1.1.<ifIndex>.<onuIndex>.2 | OctetString | serviceProfile |
| 2 | **rowStatus** | **.50** | **1.3.6.1.4.1.3902.1082.500.2.2.1.5.1.50.<ifIndex>.<onuIndex>.2** | **Integer** | **createAndGo** |

---

## Enum Values Reference

### RegModeEnum
```
1 = regModeSn              ← Used in this template
2 = regModePwd
3 = regModeSnPlusPwd
4 = regModeRegisterId
5 = regModeRegisterIdPlus8021x
6 = regModeRegisterIdPlusMutual
7 = regModeHexPwd
8 = regModeSnPlusHexPwd
9 = regModeLoid
10 = regModeLoidPlusPwd
11 = regModeSnPlusRegisterId
12 = regModePsk
```

### VportModeEnum
```
1 = gemPort
2 = onu
3 = manual
```

### DbaModeEnum
```
1 = sr
2 = nsr
3 = hybrid
```

### UsFecEnum
```
1 = enabled
2 = disabled
3 = auto
```

### RowStatus
```
1 = active
2 = notInService
3 = notReady
6 = createAndGo      ← Used for ONT creation
5 = destroy          ← Used for ONT removal
```

---

## Serial Number Formatting (SN)

**Function:** `sn_hexa_format()`

**Transformation:**
- Input (12-char): `HWTC12345678`
- Process: Convert first 4 ASCII chars to hex, keep last 8 as-is
- Output (16-char hex): `4857544331323334`
  - `48575443` = hex-encoded "HWTC"
  - `31323334` = "1234"
  - `5678` = "5678"

**SNMP Format:** Binary hex-string (OctetString)

---

## Parameter Resolution

### Registration Mode
- Always set to `regModeSn` (Serial Number based)
- Enum value: 1
- SN converted from ASCII to hex format

### ONU Type
- Must exist on OLT
- Validation: `validateOnuModelExists(typeName)`
- Retrieved from `ont.getOnuType()`

### Description (Optional)
- Can be NULL or empty string
- Only set if `ont.getDescription()` is not None

### Vport Mode (Non-Profile Mode Only)
- Retrieved from `ont.getVportMode()`
- Enum values: 1=gemPort, 2=onu, 3=manual

### DBA Mode (Non-Profile Mode Only)
- Retrieved from `ont.getDbaMode()`
- Enum values: 1=sr, 2=nsr, 3=hybrid

### US FEC Enable (Non-Profile Mode Only)
- Retrieved from `ont.getFecEnable()`
- Enum values: 1=enabled, 2=disabled, 3=auto

### Profile Names (Profile Mode Only)
- Line Profile: Must exist on OLT
  - Validation: `validateLineProfileExists(lineProfile)`
- Service Profile: Must exist on OLT
  - Validation: `validateServiceProfileExists(serviceProfile)`

---

## Example SNMP Commands

### Example 1: ONT Creation with Profile Mode

**Assuming:**
- `ifIndex` = 285220097 (from makeIfIndex: shelf=1, slot=1, port=1)
- `onuIndex` = 1 (ONT ID on PON)
- `sn` = "HWTC12345678" → hex: "4857544331323334"
- `typeName` = "HWTC-680"
- `lineProfile` = "DEFAULT-LINE"
- `serviceProfile` = "DEFAULT-SRV"
- `description` = "ONT Test"

#### Step 1: Create ONT Management Entry (5 OIDs)
```bash
snmpset -v 2c -c private 192.168.1.100 \
  1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.1.285220097.1 s "HWTC-680" \
  1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.5.285220097.1 i 1 \
  1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.6.285220097.1 x 4857544331323334 \
  1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.3.285220097.1 s "ONT Test" \
  1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.50.285220097.1 i 6
```

#### Step 2: Apply Line Profile (2 OIDs)
```bash
snmpset -v 2c -c private 192.168.1.100 \
  1.3.6.1.4.1.3902.1082.500.2.2.1.5.1.1.285220097.1.1 s "DEFAULT-LINE" \
  1.3.6.1.4.1.3902.1082.500.2.2.1.5.1.50.285220097.1.1 i 6
```

#### Step 3: Apply Service Profile (2 OIDs)
```bash
snmpset -v 2c -c private 192.168.1.100 \
  1.3.6.1.4.1.3902.1082.500.2.2.1.5.1.1.285220097.1.2 s "DEFAULT-SRV" \
  1.3.6.1.4.1.3902.1082.500.2.2.1.5.1.50.285220097.1.2 i 6
```

### Example 2: ONT Creation without Profile Mode

**Assuming:**
- `ifIndex` = 285220097
- `onuIndex` = 2
- `sn` = "HWTC12345679" → hex: "4857544331323335"
- `typeName` = "HWTC-680"
- `vportMode` = 1 (gemPort)
- `dbaMode` = 1 (sr)
- `usFecEnable` = 2 (disabled)
- `description` = "ONT Manual Mode"

#### Create ONT with Non-Profile Parameters (8 OIDs)
```bash
snmpset -v 2c -c private 192.168.1.100 \
  1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.1.285220097.2 s "HWTC-680" \
  1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.5.285220097.2 i 1 \
  1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.6.285220097.2 x 4857544331323335 \
  1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.3.285220097.2 s "ONT Manual Mode" \
  1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.11.285220097.2 i 1 \
  1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.12.285220097.2 i 1 \
  1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.16.285220097.2 i 2 \
  1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.50.285220097.2 i 6
```

---

## Code Path

```
ZteC600Olt.addOnt(ont)
  ├─ Collect parameters (typeName, regMode, sn, vportMode, dbaMode, usFecEnable, desc)
  ├─ Validate ONU type exists
  ├─ Format SN with sn_hexa_format()
  │
  ├─ Profile Mode Detected? (lineProfile AND serviceProfile provided)
  │  ├─ YES:
  │  │   ├─ Validate line profile exists
  │  │   ├─ Validate service profile exists
  │  │   ├─ ZteC600SnmpBase.setOnuMgmtTable()
  │  │   │   ├─ SNMP SET: typeName, regMode, sn, desc, rowStatus
  │  │   │   └─ Timeout: 5 seconds
  │  │   │
  │  │   ├─ ZteC600SnmpBase.setOnuProfile(ifIndex, onuIndex, 1)  [Line Profile]
  │  │   │   └─ SNMP SET: prfName (lineProfile), rowStatus
  │  │   │
  │  │   └─ ZteC600SnmpBase.setOnuProfile(ifIndex, onuIndex, 2)  [Service Profile]
  │  │       └─ SNMP SET: prfName (serviceProfile), rowStatus
  │  │
  │  └─ NO:
  │      └─ ZteC600SnmpBase.setOnuMgmtTable()
  │          ├─ SNMP SET: typeName, regMode, sn, desc
  │          ├─ SNMP SET: vportMode, dbaMode, usFecEnable, rowStatus
  │          └─ Timeout: 5 seconds
```

---

## Key Implementation Details

### Atomic Operations

**Profile Mode:**
- ONT creation (Phase 1) is atomic: all parameters in single SNMP SET
- Profile assignments (Phase 2) are separate: one SNMP SET per profile

**Non-Profile Mode:**
- Single atomic SNMP SET with all parameters

### Timeout Handling
- ONT Management Table (setOnuMgmtTable): 5 seconds
- Profile Configuration (setOnuProfile): Default timeout

### Dual Registration Modes

The code supports both modes:

1. **Profile Mode** (if lineProfile AND serviceProfile provided):
   - ONT created with minimal parameters
   - Profiles applied separately for enhanced control
   - Best for standardized configurations

2. **Non-Profile Mode** (if profiles NOT provided):
   - All vport/dba/fec parameters set during ONT creation
   - Single atomic operation
   - Best for custom per-ONT configurations

### Validation Sequence

1. **ONU Type Check** → `validateOnuModelExists()`
   - Must exist on OLT

2. **Line Profile Check** (Profile Mode Only) → `validateLineProfileExists()`
   - Must exist on OLT

3. **Service Profile Check** (Profile Mode Only) → `validateServiceProfileExists()`
   - Must exist on OLT

---

## Important Notes

1. **SN Format is Critical**: Must be properly converted to hex or ONT registration will fail
2. **Profile Mode vs Non-Profile Mode**: User must choose by providing (or not) profiles
3. **Atomic Creation**: All Phase 1 parameters must be valid - failure on any parameter causes entire operation to fail
4. **Timeout is Short**: 5 seconds allows ONT to initialize on ZTE
5. **Index Formula Uses Hex**: ifIndex calculation must use proper hex encoding for shelf/slot/port
6. **RegMode is Fixed**: Always regModeSn (1) - other auth methods require different parameters

---

## Related Enum Classes

Located in: `lib/Devices/Olt/Zte/ZteSnmpBase.py` and related imports

- **RegModeEnum**: Registration modes (SN, password, LOID, etc.)
- **VportModeEnum**: Virtual port type (GEM port, ONU, manual)
- **DbaModeEnum**: DBA allocation mode (static, non-static, hybrid)
- **UsFecEnum**: US FEC enable state (enabled, disabled, auto)

---

## Differences from Huawei ONT Creation

| Aspect | Huawei | ZTE |
|--------|--------|-----|
| MIB Table | hwGponDeviceOntConfigInfoTable | ZxAnGponSrvOnuMgmtTable |
| Base OID | 1.3.6.1.4.1.2011.6.128.1.1.2.43 | 1.3.6.1.4.1.3902.1082.500.10.2.3.3 |
| Auth Methods | sn, snpassword, alwayson, loid, etc. | regModeSn, regModePwd, regModeLoid, etc. |
| Profile Mode | Single atomic operation with 2 profiles | 3 separate operations (mgmt + 2 profiles) |
| Timeout | 15 seconds | 5 seconds |
| Management Mode | omci, snmp | implicit in ONU type |
| Index Min Values | 0 allowed | 1 is minimum |
| SN Format | 12-char → 16-char hex | 12-char → 16-char hex (same function) |
