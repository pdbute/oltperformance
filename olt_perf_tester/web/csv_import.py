"""Servicio de importación CSV para aprovisionamiento batch de ONTs."""

from __future__ import annotations

import csv
import io
import uuid
from dataclasses import dataclass, field

from olt_perf_tester.config import TestConfig
from olt_perf_tester.events import EventEmitter
from olt_perf_tester.models import OntParams, ProvisionResult
from olt_perf_tester.serial_generator import SerialNumberGenerator


REQUIRED_COLUMNS = ["serial_number", "pon_port", "ont_id", "shelf", "slot"]
OPTIONAL_COLUMNS = [
    "line_profile",
    "service_profile",
    "mgmt_vlan",
    "hsi_vlan",
    "description",
]


@dataclass
class CSVValidationResult:
    """Resultado de la validación de un archivo CSV."""

    valid: bool
    total_rows: int
    errors: list[dict] = field(default_factory=list)  # [{row, field, message}]
    preview: list[dict] = field(default_factory=list)  # Primeras 10 filas
    columns_found: list[str] = field(default_factory=list)
    optional_columns_present: list[str] = field(default_factory=list)


@dataclass
class CSVImportResult:
    """Resultado de la ejecución de importación CSV."""

    total: int
    success_count: int
    error_count: int
    results: list[ProvisionResult] = field(default_factory=list)


class CSVImportService:
    """Servicio para validar e importar archivos CSV de ONTs."""

    def validate(self, csv_content: str) -> CSVValidationResult:
        """Valida el contenido CSV sin ejecutar aprovisionamiento.

        Verifica:
        - Columnas requeridas presentes
        - ont_id en rango 0-127
        - Campos requeridos no vacíos
        - serial_number sin duplicados dentro del CSV
        - Vista previa de las primeras 10 filas
        """
        errors: list[dict] = []
        preview: list[dict] = []
        rows: list[dict] = []

        try:
            reader = csv.DictReader(io.StringIO(csv_content))
            columns_found = list(reader.fieldnames or [])
        except Exception:
            return CSVValidationResult(
                valid=False,
                total_rows=0,
                errors=[{"row": 0, "field": "", "message": "CSV inválido"}],
                columns_found=[],
            )

        if not columns_found:
            return CSVValidationResult(
                valid=False,
                total_rows=0,
                errors=[{"row": 0, "field": "", "message": "CSV sin columnas"}],
                columns_found=[],
            )

        # Strip whitespace from column names
        columns_found = [c.strip() for c in columns_found]

        # Check required columns
        missing = [c for c in REQUIRED_COLUMNS if c not in columns_found]
        if missing:
            for col in missing:
                errors.append({
                    "row": 0,
                    "field": col,
                    "message": f"Columna requerida faltante: {col}",
                })
            return CSVValidationResult(
                valid=False,
                total_rows=0,
                errors=errors,
                columns_found=columns_found,
            )

        optional_present = [c for c in OPTIONAL_COLUMNS if c in columns_found]

        # Parse all rows
        reader = csv.DictReader(io.StringIO(csv_content))
        for row in reader:
            # Normalize keys
            normalized = {k.strip(): v.strip() if v else "" for k, v in row.items()}
            rows.append(normalized)

        total_rows = len(rows)

        # Build preview (first 10 rows)
        preview = [dict(r) for r in rows[:10]]

        # Validate each row
        seen_serials: set[str] = set()

        for idx, row in enumerate(rows):
            row_num = idx + 2  # 1-based, header is row 1

            # Check empty required fields
            for col in REQUIRED_COLUMNS:
                val = row.get(col, "").strip()
                if not val:
                    errors.append({
                        "row": row_num,
                        "field": col,
                        "message": f"Campo vacío: {col}",
                    })

            # Validate ont_id range 0-127
            ont_id_str = row.get("ont_id", "").strip()
            if ont_id_str:
                try:
                    ont_id_val = int(ont_id_str)
                    if ont_id_val < 0 or ont_id_val > 127:
                        errors.append({
                            "row": row_num,
                            "field": "ont_id",
                            "message": f"ont_id fuera de rango (0-127): {ont_id_val}",
                        })
                except ValueError:
                    errors.append({
                        "row": row_num,
                        "field": "ont_id",
                        "message": f"ont_id no es un número válido: {ont_id_str}",
                    })

            # Check duplicate serial_number
            serial = row.get("serial_number", "").strip()
            if serial:
                if serial in seen_serials:
                    errors.append({
                        "row": row_num,
                        "field": "serial_number",
                        "message": f"serial_number duplicado: {serial}",
                    })
                else:
                    seen_serials.add(serial)

        valid = len(errors) == 0
        return CSVValidationResult(
            valid=valid,
            total_rows=total_rows,
            errors=errors,
            preview=preview,
            columns_found=columns_found,
            optional_columns_present=optional_present,
        )

    def execute(
        self, csv_content: str, config: TestConfig, emitter: EventEmitter
    ) -> CSVImportResult:
        """Valida y ejecuta el aprovisionamiento batch desde CSV.

        Genera OntParams usando valores del CSV para columnas presentes
        y defaults de la config activa para columnas opcionales ausentes.
        """
        from olt_perf_tester.service import ProvisioningService

        validation = self.validate(csv_content)
        if not validation.valid:
            return CSVImportResult(
                total=0,
                success_count=0,
                error_count=0,
                results=[],
            )

        # Parse rows again
        reader = csv.DictReader(io.StringIO(csv_content))
        rows = []
        for row in reader:
            normalized = {k.strip(): v.strip() if v else "" for k, v in row.items()}
            rows.append(normalized)

        columns_found = [c.strip() for c in (reader.fieldnames or [])]

        # Build OntParams list
        ont_params_list = self._build_ont_params(rows, columns_found, config)

        # Execute provisioning
        svc = ProvisioningService(config, emitter)
        results = svc.run_provision(ont_params_list)

        success_count = sum(1 for r in results if r.success)
        error_count = sum(1 for r in results if not r.success)

        return CSVImportResult(
            total=len(results),
            success_count=success_count,
            error_count=error_count,
            results=results,
        )

    def _build_ont_params(
        self,
        rows: list[dict],
        columns_found: list[str],
        config: TestConfig,
    ) -> list[OntParams]:
        """Construye lista de OntParams desde filas CSV con defaults de config."""
        params_list: list[OntParams] = []

        for row in rows:
            serial = row["serial_number"].strip()

            # Convert serial to hex - handle non-standard length serials
            try:
                serial_hex = SerialNumberGenerator.to_snmp_hex(serial)
            except ValueError:
                serial_hex = serial  # fallback

            # Required fields
            pon_port = int(row["pon_port"])
            ont_id = int(row["ont_id"])
            shelf = int(row["shelf"])
            slot = int(row["slot"])

            # Optional fields: use CSV value if column present, else config default
            line_profile = (
                row.get("line_profile", "").strip()
                if "line_profile" in columns_found
                else ""
            )
            if not line_profile:
                line_profile = config.line_profile

            service_profile = (
                row.get("service_profile", "").strip()
                if "service_profile" in columns_found
                else ""
            )
            if not service_profile:
                service_profile = config.service_profile

            mgmt_vlan_str = (
                row.get("mgmt_vlan", "").strip()
                if "mgmt_vlan" in columns_found
                else ""
            )
            mgmt_vlan = int(mgmt_vlan_str) if mgmt_vlan_str else config.mgmt_vlan

            hsi_vlan_str = (
                row.get("hsi_vlan", "").strip()
                if "hsi_vlan" in columns_found
                else ""
            )
            hsi_vlan = int(hsi_vlan_str) if hsi_vlan_str else config.hsi_vlan

            description_val = (
                row.get("description", "").strip()
                if "description" in columns_found
                else ""
            )
            if not description_val:
                description_val = f"PERF-{serial}"

            trace_id = str(uuid.uuid4())

            params_list.append(
                OntParams(
                    pon_port=pon_port,
                    ont_id=ont_id,
                    serial_number=serial,
                    serial_hex=serial_hex,
                    shelf=shelf,
                    slot=slot,
                    line_profile=line_profile,
                    service_profile=service_profile,
                    description=description_val,
                    mgmt_vlan=mgmt_vlan,
                    mgmt_user_vlan=config.mgmt_user_vlan,
                    hsi_vlan=hsi_vlan,
                    hsi_user_vlan=config.hsi_user_vlan,
                    traffic_profile_index=config.traffic_profile_index,
                    iptv_us_traffic_index=config.iptv_us_traffic_index,
                    iptv_ds_traffic_index=config.iptv_ds_traffic_index,
                    trace_id=trace_id,
                )
            )

        return params_list
