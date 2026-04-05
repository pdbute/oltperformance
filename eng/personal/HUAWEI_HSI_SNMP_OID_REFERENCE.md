# FDM Service Element SNMP OID Reference

## Huawei OLT - Service Port Bundle (HwOltSrvPortBundle) Creation

**JSON File:** `local/huawei-hsi-teco.json`
**Service Element:** `HwOltSrvPortBundleElement` (Composite Element)
**Contains:**
1. Service Bundle (HwOltSrvPortBundleSimpleElement)
2. Multiple Service Ports (HwOltSrvPortConfigSimpleElement)

**MIB Tables:**
- Bundle: `hwExtSrvFlowBundleTable` (for bundle creation)
- Service Ports: `hwExtSrvFlowTable` (1.3.6.1.4.1.2011.5.14.5.2.1) (for each service port)

---

## Execution Flow

```
1. Create Service Bundle (HwSrvFlowBundleTable)
   ↓
2. Create Service Port 1 (gemPort: 1, tagTransform: translate)
   ↓
3. Create Service Port 2 (gemPort: 4, tagTransform: translate, custom traffic profiles)
```

---

## Service Bundle Creation

**MIB Table:** `HwSrvFlowBundleTable` (1.3.6.1.4.1.2011.5.14.5.6.1)
**Table Index:** `index` = Bundle ID (auto-assigned, returned from OLT)

### SNMP SET for Service Bundle Creation

| # | Parameter | OID Column | Full OID Pattern | Type | Value |
|---|-----------|------------|------------------|------|-------|
| 1 | **rowStatus** | **.3** | **1.3.6.1.4.1.2011.5.14.5.6.1.3.<index>** | **Integer** | **6 = createAndGo** ← Triggers creation |

**Optional Parameter (not used in this template):**
- type (.2): Bundle type (enum: by_pbit=1) - defaults to by_pbit

### Bundle Creation SNMP Example

**Assuming:**
- Bundle index auto-assigned to 1

```bash
snmpset -v 2c -c public 192.168.1.100 \
  1.3.6.1.4.1.2011.5.14.5.6.1.3.1 i 6
```

**Result:** Service bundle created with index=1, which will be referenced as `bundleIndex` in subsequent service port creations.

---

## Service Port 1: GEM Port 1 (HSI Main)

**Parameters from JSON:**
```json
{
  "gemPort": "1",
  "vlanId": "$teco-s-vlan-hsi",
  "multiServiceUserPara": "$teco-u-vlan-hsi",
  "tagTransform": "translate",
  "cos": 0
}
```

**Table Index:** `extSrvFlowIndex` = Service Port ID (auto-assigned)

### SNMP SETs for Service Port 1

| # | Parameter | OID Column | Full OID Pattern | Type | Value |
|---|-----------|------------|------------------|------|-------|
| 1 | para1 (Shelf) | .2 | 1.3.6.1.4.1.2011.5.14.5.2.1.2.<extSrvFlowIndex> | Integer32 | 0 |
| 2 | para2 (Slot) | .3 | 1.3.6.1.4.1.2011.5.14.5.2.1.3.<extSrvFlowIndex> | Integer32 | 0 |
| 3 | para3 (Port) | .4 | 1.3.6.1.4.1.2011.5.14.5.2.1.4.<extSrvFlowIndex> | Integer32 | 0 |
| 4 | para4 (OntId) | .5 | 1.3.6.1.4.1.2011.5.14.5.2.1.5.<extSrvFlowIndex> | Integer32 | <ont_id> |
| 5 | para5 (GemPort) | .6 | 1.3.6.1.4.1.2011.5.14.5.2.1.6.<extSrvFlowIndex> | Integer32 | 1 |
| 6 | paraType | .7 | 1.3.6.1.4.1.2011.5.14.5.2.1.7.<extSrvFlowIndex> | Integer | 4 = gpon |
| 7 | vlanId | .8 | 1.3.6.1.4.1.2011.5.14.5.2.1.8.<extSrvFlowIndex> | Integer32 | <resolved_vlan> |
| 8 | receiveTrafficDescrIndex | .9 | 1.3.6.1.4.1.2011.5.14.5.2.1.9.<extSrvFlowIndex> | Integer32 | <traffic_idx> |
| 9 | transmitTrafficDescrIndex | .10 | 1.3.6.1.4.1.2011.5.14.5.2.1.10.<extSrvFlowIndex> | Integer32 | <traffic_idx> |
| 10 | multiServiceType | .11 | 1.3.6.1.4.1.2011.5.14.5.2.1.11.<extSrvFlowIndex> | Integer | 1 = byUserVlan |
| 11 | multiServiceUserPara | .12 | 1.3.6.1.4.1.2011.5.14.5.2.1.12.<extSrvFlowIndex> | Integer32 | <resolved_user_vlan> |
| 12 | bundleIndex | .27 | 1.3.6.1.4.1.2011.5.14.5.2.1.27.<extSrvFlowIndex> | Integer32 | <bundle_id> |
| 13 | cos | .28 | 1.3.6.1.4.1.2011.5.14.5.2.1.28.<extSrvFlowIndex> | Integer32 | 0 |
| 14 | tagTransform | .18 | 1.3.6.1.4.1.2011.5.14.5.2.1.18.<extSrvFlowIndex> | Integer | 2 = translate |
| 15 | **rowStatus** | **.15** | **1.3.6.1.4.1.2011.5.14.5.2.1.15.<extSrvFlowIndex>** | **Integer** | **6 = createAndGo** |

---

## Service Port 2: GEM Port 4 (IPTV)

**Parameters from JSON:**
```json
{
  "gemPort": "4",
  "vlanId": "$teco-s-vlan-hsi",
  "multiServiceUserPara": "$teco-u-vlan-hsi",
  "tagTransform": "translate",
  "outboundTrafficTableName": "$ttIPTV-down",
  "inboundTrafficTableName": "$ttIPTV-up",
  "cos": 2
}
```

**Table Index:** `extSrvFlowIndex` = Service Port ID (auto-assigned, different from Port 1)

### SNMP SETs for Service Port 2

| # | Parameter | OID Column | Full OID Pattern | Type | Value |
|---|-----------|------------|------------------|------|-------|
| 1 | para1 (Shelf) | .2 | 1.3.6.1.4.1.2011.5.14.5.2.1.2.<extSrvFlowIndex> | Integer32 | 0 |
| 2 | para2 (Slot) | .3 | 1.3.6.1.4.1.2011.5.14.5.2.1.3.<extSrvFlowIndex> | Integer32 | 0 |
| 3 | para3 (Port) | .4 | 1.3.6.1.4.1.2011.5.14.5.2.1.4.<extSrvFlowIndex> | Integer32 | 0 |
| 4 | para4 (OntId) | .5 | 1.3.6.1.4.1.2011.5.14.5.2.1.5.<extSrvFlowIndex> | Integer32 | <ont_id> |
| 5 | para5 (GemPort) | .6 | 1.3.6.1.4.1.2011.5.14.5.2.1.6.<extSrvFlowIndex> | Integer32 | 4 |
| 6 | paraType | .7 | 1.3.6.1.4.1.2011.5.14.5.2.1.7.<extSrvFlowIndex> | Integer | 4 = gpon |
| 7 | vlanId | .8 | 1.3.6.1.4.1.2011.5.14.5.2.1.8.<extSrvFlowIndex> | Integer32 | <resolved_vlan> |
| 8 | receiveTrafficDescrIndex | .9 | 1.3.6.1.4.1.2011.5.14.5.2.1.9.<extSrvFlowIndex> | Integer32 | <IPTV_US_idx> |
| 9 | transmitTrafficDescrIndex | .10 | 1.3.6.1.4.1.2011.5.14.5.2.1.10.<extSrvFlowIndex> | Integer32 | <IPTV_DS_idx> |
| 10 | multiServiceType | .11 | 1.3.6.1.4.1.2011.5.14.5.2.1.11.<extSrvFlowIndex> | Integer | 1 = byUserVlan |
| 11 | multiServiceUserPara | .12 | 1.3.6.1.4.1.2011.5.14.5.2.1.12.<extSrvFlowIndex> | Integer32 | <resolved_user_vlan> |
| 12 | bundleIndex | .27 | 1.3.6.1.4.1.2011.5.14.5.2.1.27.<extSrvFlowIndex> | Integer32 | <bundle_id> |
| 13 | cos | .28 | 1.3.6.1.4.1.2011.5.14.5.2.1.28.<extSrvFlowIndex> | Integer32 | 2 |
| 14 | tagTransform | .18 | 1.3.6.1.4.1.2011.5.14.5.2.1.18.<extSrvFlowIndex> | Integer | 2 = translate |
| 15 | **rowStatus** | **.15** | **1.3.6.1.4.1.2011.5.14.5.2.1.15.<extSrvFlowIndex>** | **Integer** | **6 = createAndGo** |

---

## Key Differences from Single Service Port

| Feature | Single Port (Management) | Bundle (HSI) |
|---------|------------------------|-------------|
| Element Type | Single | Composite |
| Service Ports | 1 | Multiple (2 in this case) |
| Bundle Creation | Not used | 1st operation creates bundle |
| Bundle Index | Not set | Set in each port (.27) |
| CoS Priority | Not set | Set per port (.28) |
| Traffic Profiles | Default | Custom per port |
| Index Variable | `extSrvFlowIndex` | `extSrvFlowIndex` (one per port) |

---

## Example SNMP Commands

**Assuming:**
- `extSrvFlowIndex` Port 1 = 100
- `extSrvFlowIndex` Port 2 = 101
- `bundleIndex` = 1
- `vlanId` = 150, `userVlanId` = 151

### Service Port 1 Creation SET
```bash
snmpset -v 2c -c public 192.168.1.100 \
  1.3.6.1.4.1.2011.5.14.5.2.1.2.100 i 0 \
  1.3.6.1.4.1.2011.5.14.5.2.1.3.100 i 0 \
  1.3.6.1.4.1.2011.5.14.5.2.1.4.100 i 0 \
  1.3.6.1.4.1.2011.5.14.5.2.1.5.100 i 3 \
  1.3.6.1.4.1.2011.5.14.5.2.1.6.100 i 1 \
  1.3.6.1.4.1.2011.5.14.5.2.1.7.100 i 4 \
  1.3.6.1.4.1.2011.5.14.5.2.1.8.100 i 150 \
  1.3.6.1.4.1.2011.5.14.5.2.1.9.100 i 1 \
  1.3.6.1.4.1.2011.5.14.5.2.1.10.100 i 1 \
  1.3.6.1.4.1.2011.5.14.5.2.1.11.100 i 1 \
  1.3.6.1.4.1.2011.5.14.5.2.1.12.100 i 151 \
  1.3.6.1.4.1.2011.5.14.5.2.1.27.100 i 1 \
  1.3.6.1.4.1.2011.5.14.5.2.1.28.100 i 0 \
  1.3.6.1.4.1.2011.5.14.5.2.1.18.100 i 2 \
  1.3.6.1.4.1.2011.5.14.5.2.1.15.100 i 6
```

### Service Port 2 Creation SET (IPTV with custom profiles)
```bash
snmpset -v 2c -c public 192.168.1.100 \
  1.3.6.1.4.1.2011.5.14.5.2.1.2.101 i 0 \
  1.3.6.1.4.1.2011.5.14.5.2.1.3.101 i 0 \
  1.3.6.1.4.1.2011.5.14.5.2.1.4.101 i 0 \
  1.3.6.1.4.1.2011.5.14.5.2.1.5.101 i 3 \
  1.3.6.1.4.1.2011.5.14.5.2.1.6.101 i 4 \
  1.3.6.1.4.1.2011.5.14.5.2.1.7.101 i 4 \
  1.3.6.1.4.1.2011.5.14.5.2.1.8.101 i 150 \
  1.3.6.1.4.1.2011.5.14.5.2.1.9.101 i 2 \
  1.3.6.1.4.1.2011.5.14.5.2.1.10.101 i 3 \
  1.3.6.1.4.1.2011.5.14.5.2.1.11.101 i 1 \
  1.3.6.1.4.1.2011.5.14.5.2.1.12.101 i 151 \
  1.3.6.1.4.1.2011.5.14.5.2.1.27.101 i 1 \
  1.3.6.1.4.1.2011.5.14.5.2.1.28.101 i 2 \
  1.3.6.1.4.1.2011.5.14.5.2.1.18.101 i 2 \
  1.3.6.1.4.1.2011.5.14.5.2.1.15.101 i 6
```

---

## Code Path

```
JSON: local/huawei-hsi-teco.json
  ↓
HwOltSrvPortBundleElement.create()
  ├─ HwOltSrvPortBundleSimpleElement.create()  [Create bundle]
  │   ↓
  │   HuaweiOlt.createSrvPortBundle()
  │   ↓
  │   SNMP SET (bundle OIDs)
  │
  └─ For each srv_port in srv_port_list:
      HwOltSrvPortConfigSimpleElement.create()  [Create service port]
        ↓
        HuaweiOlt.createSrvPort()
        ↓
        HuaweiBaseSnmpv2.setSrvPort()
        ↓
        SNMP SET operations above
```

---

## Service Port Parameter Notes

1. **Auto-assigned Service Ports**: Both ports have `autoAssignServicePort: true`
   - OLT automatically selects available port IDs if not explicitly specified

2. **Traffic Profile Customization**: Service Port 2 has custom traffic profiles
   - `outboundTrafficTableName`: "$ttIPTV-down" (resolved at runtime)
   - `inboundTrafficTableName`: "$ttIPTV-up" (resolved at runtime)

3. **CoS Differentiation**: Ports have different CoS values
   - Port 1: cos = 0 (best effort)
   - Port 2: cos = 2 (video priority)

4. **Bundle Association**: Both ports reference the same `bundleIndex`
   - Allows coordinated management of related services
   - Supports bundle-level operations (disable/enable entire bundle)
