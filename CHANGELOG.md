# Changelog

## v0.3.0 - Web Enhancements

### New Features
- ONT Query: look up provisioned ONTs by serial number via SNMP GET (Huawei + ZTE)
- Two-Step Migration: separate provisioning (Step 1) from migration (Step 2) with CSV intermediate
- SQLite ONT Store for persisting provisioned ONT records across sessions
- Extended CSV export with per-ONT configuration details (serial, profiles, VLANs)
- Home button in results and progress views to reset state and return to configuration
- Traffic profile configuration fields in the web form (Traffic Profile Index, IPTV US/DS)
- Simulator GET support: ONT query now works against the local simulator after provisioning

### Improvements
- Frontend fully translated to English
- Removed duplicate SNMP Port field from configuration form
- Added `python-multipart` dependency for multipart/form-data support (migration Step 2 CSV upload)

### API Endpoints
- `GET /api/ont/query` — Query ONT configuration by serial number
- `POST /api/migration/step2` — Execute migration Step 2 with CSV upload
- `GET /api/ont/store` — List ONT Store records with optional filtering
- `POST /api/test` with `mode: "migration_step1"` — Execute migration Step 1

## v0.2.0 - Migration & Concurrency

- Full migration workflow (provision → deprovision → reprovision)
- Migration Window Time calculation
- Concurrent provisioning and deprovisioning
- Web GUI with real-time SSE progress
- CSV export for provision and migration reports
- Deprovision engines for Huawei and ZTE

## v0.1.0 - Initial Release

- Project scaffolding and package structure
- Support for Huawei MA5800 and ZTE C600 OLT models
- SNMP provisioning engine (ONT + Management + HSI)
- Serial number generation with configurable prefix
- CSV and console report generation
- Local OLT simulator for development
- Configurable logging with rotation
- CPU monitoring (optional)
