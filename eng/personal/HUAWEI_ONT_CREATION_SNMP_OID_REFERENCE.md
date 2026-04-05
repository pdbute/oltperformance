# FDM ONT Creation SNMP OID Reference

## Huawei OLT - ONT (Optical Network Terminal) Creation

**File:** `lib/Devices/Olt/Huawei/HuaweiOlt.py:281-342`
**SNMP Model:** `HuaweiBaseSnmp`
**Auth Method:** SN (Serial Number)
**Profile Mode:** Line Profile + Service Profile

---

## MIB Table: hwGponDeviceOntConfigInfoTable

**Base OID:** `1.3.6.1.4.1.2011.6.128.1.1.2.43`

**Table Indexes:**
- `ifIndex` = PON Port Interface Index
- `ontId` = ONT Identifier on PON

**Full OID Pattern:** `1.3.6.1.4.1.2011.6.128.1.1.2.43.{ifIndex}.{ontId}`

---

## SNMP SET Operations for ONT Creation

When creating ONT with auth method=SN and both lineProfile and serviceProfile:

### Single SNMP SET - ONT Configuration

All parameters are set in a single SNMP operation with atomic execution.

| # | Parameter | OID Suffix | Full OID | Type | Value/Source | Enum Value |
|---|-----------|------------|----------|------|-------------|-----------|
| 1 | authMethod | .1.2 | 1.3.6.1.4.1.2011.6.128.1.1.2.43.1.2.<ifIndex>.<ontId> | Integer | "sn" | 1 (AuthMethodEnum.sn) |
| 2 | sn | .1.3 | 1.3.6.1.4.1.2011.6.128.1.1.2.43.1.3.<ifIndex>.<ontId> | OctetString (Hex) | sn_hexa_format(serialNumber) | - |
| 3 | mgntMode | .1.6 | 1.3.6.1.4.1.2011.6.128.1.1.2.43.1.6.<ifIndex>.<ontId> | Integer | "omci" | 1 (ManageModeEnum.omci) |
| 4 | linePrfName | .1.7 | 1.3.6.1.4.1.2011.6.128.1.1.2.43.1.7.<ifIndex>.<ontId> | OctetString | lineProfileName | - |
| 5 | srvPrfName | .1.8 | 1.3.6.1.4.1.2011.6.128.1.1.2.43.1.8.<ifIndex>.<ontId> | OctetString | serviceProfileName | - |
| 6 | despt | .1.9 | 1.3.6.1.4.1.2011.6.128.1.1.2.43.1.9.<ifIndex>.<ontId> | OctetString | description | - |
| 7 | nniType | .1.17 | 1.3.6.1.4.1.2011.6.128.1.1.2.43.1.17.<ifIndex>.<ontId> | Integer | resolved from port mode | 4 (NniTypeEnum.auto) |
| 8 | **rowStatus** | **.1.10** | **1.3.6.1.4.1.2011.6.128.1.1.2.43.1.10.<ifIndex>.<ontId>** | **Integer** | **createAndGo** | **4 (RowStatus)** |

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

## Enum Values Reference

### AuthMethodEnum
```
1 = sn              ← Used in this template
2 = snpassword
3 = alwayson
4 = onceon
5 = loidalwayson
6 = loidonceon
7 = loidcheckcodealwayson
8 = loidcheckcodeonceon
```

### ManageModeEnum
```
1 = omci            ← Used in this template
2 = snmp
```

### NniTypeEnum
```
1 = rate2dot5G1dot25G
2 = rate10G2dot5G
3 = rate10G10G
4 = auto            ← Resolved based on port mode
```

### RowStatus
```
1 = active
2 = notInService
3 = notReady
4 = createAndWait
5 = destroy
4 = createAndGo    ← Used for ONT creation
```

---

## Parameter Resolution

### Management Mode
- Always set to `omci` (OMCI management)
- Enum value: 1

### Authentication Method
- Set to `sn` (Serial Number based)
- SN converted from ASCII to hex format
- Enum value: 1

### Line Profile Name
- Must exist on OLT
- Validation: `validateLineProfileName(linePrfName)`
- Checks if profile status is 'active'

### Service Profile Name (Optional)
- If provided, must exist on OLT
- Validation: `validateSrvProfileName(srvPrfName)`

### NNI Type
- Resolved from PON port mode
- Methods determine mapping: `_resolve_nni_type_by_portmode(nniType, port_mode)`
- Usually defaults to `auto` (4) if not explicitly resolved

### Description (Optional)
- Can be NULL or empty string
- Only set if `ont.getDescription()` is not None

---

## Example SNMP SET Command

**Assuming:**
- `ifIndex` = 285220097 (from makeIfIndex: shelf=1, slot=1, port=1)
- `ontId` = 1 (ONT ID on PON)
- `sn` = "HWTC12345678" → hex: "4857544331323334"
- `lineProfile` = "DEFAULT-LINE"
- `serviceProfile` = "DEFAULT-SRV"
- `description` = "ONT Test"
- `nniType` = auto (4)

### Creation SET (8 OIDs)

```bash
snmpset -v 2c -c private 192.168.1.100 \
  1.3.6.1.4.1.2011.6.128.1.1.2.43.1.2.285220097.1 i 1 \
  1.3.6.1.4.1.2011.6.128.1.1.2.43.1.3.285220097.1 x 4857544331323334 \
  1.3.6.1.4.1.2011.6.128.1.1.2.43.1.6.285220097.1 i 1 \
  1.3.6.1.4.1.2011.6.128.1.1.2.43.1.7.285220097.1 s "DEFAULT-LINE" \
  1.3.6.1.4.1.2011.6.128.1.1.2.43.1.8.285220097.1 s "DEFAULT-SRV" \
  1.3.6.1.4.1.2011.6.128.1.1.2.43.1.9.285220097.1 s "ONT Test" \
  1.3.6.1.4.1.2011.6.128.1.1.2.43.1.17.285220097.1 i 4 \
  1.3.6.1.4.1.2011.6.128.1.1.2.43.1.10.285220097.1 i 4
```

**Timeout:** 15 seconds (for ONT initialization)

---

## Code Path

```
HuaweiOlt.addOnt(ont)
  ├─ Collect parameters (mgntMode, authMethod, sn, linePrfName, srvPrfName, despt, nniType)
  ├─ Validate line profile exists
  ├─ Validate service profile exists (if provided)
  ├─ Validate available bandwidth
  ├─ Resolve NNI type from port mode
  ├─ Format SN with sn_hexa_format()
  │
  ├─ HuaweiBaseSnmp.addOnt()
  │  ├─ Convert SN hex string to binary: binascii.a2b_hex()
  │  ├─ Translate enums to MIB numeric values
  │  ├─ Set rowStatus = 'createAndGo'
  │  └─ SNMP SET all OIDs (atomic operation)
  │
  └─ Try to set OMCC encryption (post-creation, non-critical)
```

---

## Key Implementation Details

### Atomic Operation
All 8 parameters are set in a **single SNMP SET operation**, ensuring atomic creation at OLT level.

### Timeout Handling
- SET operation timeout: 15 seconds
- ONT requires time to initialize after profile assignment
- Service profile application may take several seconds

### Post-Creation Configuration
After successful ONT creation, additional operations may follow:
- OMCC Encryption configuration (non-critical, wrapped in try-catch)
- Service port creation
- VoIP/WiFi/IPTV configuration

### Profile Validation
- Line profile must be active before ONT creation
- Service profile (if provided) must also be active
- Bandwidth validation prevents over-subscription

---

## Validation Sequence

1. **Line Profile Check** → `validateLineProfileName()`
   - Must exist and be active

2. **Service Profile Check** → `validateSrvProfileName()`
   - Only if `srvPrfName` is provided
   - Must exist and be active

3. **Bandwidth Check** → `validateAvailableBandwidth()`
   - Ensures PON has sufficient capacity

4. **Port Mode Resolution**
   - Determines NNI type from PON configuration

---

## Related MIB Tables

### hwGponDeviceLineProfileTable
- **Base OID:** 1.3.6.1.4.1.2011.6.128.1.1.3.61
- **Index:** {infoNameIndex} (profile name)
- **Used for:** Profile validation and properties

### hwGponDeviceServiceProfTable (if used)
- Configured separately
- Referenced by name in ONT creation

---

## Important Notes

1. **SN Format is Critical**: Must be properly converted to hex or ONT registration will fail
2. **Profile Names are Strings**: Not indexes - passed as OctetString in SNMP
3. **Atomic Creation**: All parameters must be valid - failure on any parameter causes entire operation to fail
4. **Timeout is Long**: 15 seconds allows ONT to initialize and apply profiles
5. **OMCC Encryption is Optional**: Set post-creation and errors are logged but don't fail ONT creation
