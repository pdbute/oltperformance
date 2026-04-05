"""Generación de reportes para OLT Provision Performance Tester."""

from __future__ import annotations

import csv
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from olt_perf_tester.models import MigrationReport, TestReport


class ReportGenerator:
    """Genera reportes de consola y exporta CSV a partir de un TestReport."""

    def __init__(self, report: TestReport) -> None:
        self._report = report

    def generate_console_report(self) -> str:
        """Genera un reporte formateado para consola.

        Incluye: tiempo total, promedio/min/max por ONT, tiempo por puerto PON,
        conteo de errores, nivel de concurrencia y wall clock time.
        """
        r = self._report
        lines: list[str] = []

        lines.append("=" * 60)
        lines.append("  OLT Provision Performance Report")
        lines.append("=" * 60)
        lines.append("")

        # Resumen general
        lines.append(f"Total test time:    {r.total_duration_s:.2f} s")
        lines.append(f"Wall clock time:    {r.wall_clock_time_s:.2f} s")
        lines.append(f"Concurrency level:  {r.concurrency_level}")
        lines.append(f"Total ONTs:         {len(r.results)}")
        lines.append(f"Successful:         {r.success_count}")
        lines.append(f"Errors:             {r.error_count}")
        lines.append("")

        # Estadísticas por ONT
        lines.append("--- ONT Timing (ms) ---")
        lines.append(f"Average: {r.avg_ont_time_ms:.2f}")
        lines.append(f"Min:     {r.min_ont_time_ms:.2f}")
        lines.append(f"Max:     {r.max_ont_time_ms:.2f}")
        lines.append("")

        # Tiempo por puerto PON
        if r.port_summaries:
            lines.append("--- Per PON Port ---")
            for port_id in sorted(r.port_summaries):
                ps = r.port_summaries[port_id]
                lines.append(
                    f"Port {ps.port_id}: {ps.total_onts} ONTs, "
                    f"{ps.successful_onts} ok, {ps.failed_onts} err, "
                    f"{ps.total_duration_ms:.2f} ms"
                )
            lines.append("")

        lines.append("=" * 60)
        return "\n".join(lines)

    def export_csv(self, file_path: str) -> None:
        """Exporta el reporte a un archivo CSV con una fila por ONT.

        Columnas: pon_port, ont_id, ont_creation_ms, management_ms,
        hsi_ms, total_ms, status.
        """
        fieldnames = [
            "pon_port",
            "ont_id",
            "ont_creation_ms",
            "management_ms",
            "hsi_ms",
            "total_ms",
            "status",
        ]

        with open(file_path, "w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()

            for result in self._report.results:
                ops_by_name = _index_operations(result.operations)

                writer.writerow(
                    {
                        "pon_port": result.pon_port,
                        "ont_id": result.ont_id,
                        "ont_creation_ms": _op_duration(ops_by_name, "ont_creation"),
                        "management_ms": _op_duration(ops_by_name, "management"),
                        "hsi_ms": _op_duration(ops_by_name, "hsi"),
                        "total_ms": f"{result.total_duration_ms:.2f}",
                        "status": "success" if result.success else "error",
                    }
                )


class MigrationReportGenerator:
    """Genera reportes de consola y exporta CSV a partir de un MigrationReport."""

    def __init__(self, report: MigrationReport) -> None:
        self._report = report

    def generate_console_report(self) -> str:
        """Genera un reporte formateado para consola del flujo de migración.

        Incluye: tiempos de Fase 1, Fase 2, Fase 3, Tiempo_Ventana_Migración
        destacado como métrica principal, nivel de concurrencia, wall_clock_time
        por fase, estadísticas por fase (promedio, mínimo, máximo), conteo de
        errores por fase.
        """
        r = self._report
        lines: list[str] = []

        lines.append("=" * 60)
        lines.append("  OLT Migration Performance Report")
        lines.append("=" * 60)
        lines.append("")

        # Métrica principal destacada
        lines.append("*** MIGRATION WINDOW TIME: "
                      f"{r.migration_window_time_s:.2f} s ***")
        lines.append("")

        # Resumen general
        lines.append(f"Total time:         {r.total_time_s:.2f} s")
        lines.append(f"Concurrency level:  {r.concurrency_level}")
        lines.append(f"Total ONTs:         {r.total_onts}")
        lines.append("")

        # Detalle por fase
        for phase in (r.phase1_provision, r.phase2_deprovision,
                       r.phase3_reprovision):
            lines.append(f"--- Phase {phase.phase_number}: "
                          f"{phase.phase.capitalize()} ---")
            lines.append(f"Wall clock time:  {phase.wall_clock_time_s:.2f} s")
            lines.append(f"Total duration:   {phase.total_duration_s:.2f} s")
            lines.append(f"Successful:       {phase.success_count}")
            lines.append(f"Errors:           {phase.error_count}")
            if phase.results:
                lines.append(f"Avg ONT time:     {phase.avg_ont_time_ms:.2f} ms")
                lines.append(f"Min ONT time:     {phase.min_ont_time_ms:.2f} ms")
                lines.append(f"Max ONT time:     {phase.max_ont_time_ms:.2f} ms")
            lines.append("")

        lines.append("=" * 60)
        return "\n".join(lines)

    def export_csv(self, file_path: str) -> None:
        """Exporta el reporte de migración a un archivo CSV con una fila por ONT.

        Columnas: pon_port, ont_id, serial_number, phase1_total_ms,
        phase1_status, phase2_total_ms, phase2_status, phase3_total_ms,
        phase3_status, migration_window_ms.
        """
        fieldnames = [
            "pon_port",
            "ont_id",
            "serial_number",
            "phase1_total_ms",
            "phase1_status",
            "phase2_total_ms",
            "phase2_status",
            "phase3_total_ms",
            "phase3_status",
            "migration_window_ms",
        ]

        r = self._report

        # Index phase 2 and phase 3 results by (pon_port, ont_id)
        p2_by_key: dict[tuple[int, int], object] = {}
        for res in r.phase2_deprovision.results:
            p2_by_key[(res.pon_port, res.ont_id)] = res

        p3_by_key: dict[tuple[int, int], object] = {}
        for res in r.phase3_reprovision.results:
            p3_by_key[(res.pon_port, res.ont_id)] = res

        with open(file_path, "w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()

            for p1 in r.phase1_provision.results:
                key = (p1.pon_port, p1.ont_id)
                p2 = p2_by_key.get(key)
                p3 = p3_by_key.get(key)

                p1_ms = p1.total_duration_ms
                p2_ms = p2.total_duration_ms if p2 else 0.0
                p3_ms = p3.total_duration_ms if p3 else 0.0

                writer.writerow(
                    {
                        "pon_port": p1.pon_port,
                        "ont_id": p1.ont_id,
                        "serial_number": p1.serial_number,
                        "phase1_total_ms": f"{p1_ms:.2f}",
                        "phase1_status": "success" if p1.success else "error",
                        "phase2_total_ms": f"{p2_ms:.2f}" if p2 else "",
                        "phase2_status": (
                            ("success" if p2.success else "error") if p2 else ""
                        ),
                        "phase3_total_ms": f"{p3_ms:.2f}" if p3 else "",
                        "phase3_status": (
                            ("success" if p3.success else "error") if p3 else ""
                        ),
                        "migration_window_ms": f"{p2_ms + p3_ms:.2f}",
                    }
                )


def _index_operations(
    operations: list,
) -> dict[str, float]:
    """Agrupa duraciones de operaciones por nombre.

    Para operaciones HSI (hsi_bundle, hsi_port1, hsi_port2, etc.) se suman
    todas las duraciones bajo la clave 'hsi'.
    """
    durations: dict[str, float] = {}
    for op in operations:
        if op.operation.startswith("hsi"):
            durations["hsi"] = durations.get("hsi", 0.0) + op.duration_ms
        else:
            durations[op.operation] = durations.get(op.operation, 0.0) + op.duration_ms
    return durations


def _op_duration(ops: dict[str, float], key: str) -> str:
    """Retorna la duración formateada o cadena vacía si la operación no existe."""
    if key in ops:
        return f"{ops[key]:.2f}"
    return ""
