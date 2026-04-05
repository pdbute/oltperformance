"""CLI para OLT Provision Performance Tester.

Implementa el parser argparse y delega la ejecución a ProvisioningService
y MigrationService.
"""

from __future__ import annotations

import argparse
import sys

from olt_perf_tester.config import LoggingConfig, TestConfig
from olt_perf_tester.engines.snmp_client import SNMPError
from olt_perf_tester.events import EventEmitter
from olt_perf_tester.report import MigrationReportGenerator, ReportGenerator
from olt_perf_tester.service import MigrationService, ProvisioningService


def _build_parser() -> argparse.ArgumentParser:
    """Construye el parser argparse con todos los argumentos."""
    parser = argparse.ArgumentParser(
        prog="olt_perf_tester",
        description="OLT Provision Performance Tester – mide tiempos de "
        "aprovisionamiento SNMP sobre OLTs Huawei MA5800 y ZTE C600.",
    )

    # --- Obligatorios ---
    parser.add_argument(
        "--model",
        required=True,
        choices=["huawei", "zte"],
        help="Modelo de OLT: huawei o zte.",
    )
    parser.add_argument(
        "--host",
        required=True,
        help="Dirección IPv4 de la OLT.",
    )
    parser.add_argument(
        "--community",
        required=True,
        help="Comunidad SNMPv2c.",
    )

    # --- Modo de ejecución ---
    parser.add_argument(
        "--mode",
        default="provision",
        choices=["provision", "migration"],
        help="Modo de ejecución: provision (default) o migration.",
    )

    # --- Opcionales ---
    parser.add_argument("--shelf", type=int, default=0, help="Shelf (default: 0).")
    parser.add_argument("--slot", type=int, default=0, help="Slot (default: 0).")
    parser.add_argument(
        "--snmp-port",
        type=int,
        default=161,
        help="Puerto SNMP (default: 161).",
    )
    parser.add_argument(
        "--ports",
        default="0",
        help="Lista de puertos PON separados por coma (default: '0').",
    )
    parser.add_argument(
        "--onts-per-port",
        type=int,
        default=64,
        help="ONTs por puerto PON (default: 64).",
    )
    parser.add_argument(
        "--serial-prefix",
        default="TEST",
        help="Prefijo de 4 caracteres para seriales (default: TEST).",
    )
    parser.add_argument(
        "--line-profile",
        default="DEFAULT-LINE",
        help="Nombre del line profile (default: DEFAULT-LINE).",
    )
    parser.add_argument(
        "--service-profile",
        default="DEFAULT-SRV",
        help="Nombre del service profile (default: DEFAULT-SRV).",
    )
    parser.add_argument("--mgmt-vlan", type=int, default=100, help="VLAN de gestión (default: 100).")
    parser.add_argument("--hsi-vlan", type=int, default=200, help="VLAN HSI (default: 200).")
    parser.add_argument(
        "--snmp-timeout",
        type=float,
        default=15.0,
        help="Timeout SNMP en segundos (default: 15.0).",
    )
    parser.add_argument(
        "--snmp-retries",
        type=int,
        default=0,
        help="Reintentos SNMP (default: 0).",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=1,
        help="Nivel de concurrencia (default: 1 = secuencial).",
    )
    parser.add_argument(
        "--cpu-monitor",
        action="store_true",
        default=False,
        help="Habilitar monitoreo de CPU de la OLT.",
    )
    parser.add_argument(
        "--cpu-interval",
        type=float,
        default=5.0,
        help="Intervalo de muestreo de CPU en segundos (default: 5.0).",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Nivel mínimo de log (default: INFO).",
    )
    parser.add_argument(
        "--log-file",
        default="olt_perf_tester.log",
        help="Ruta del archivo de log (default: olt_perf_tester.log).",
    )
    parser.add_argument(
        "--csv-output",
        default=None,
        help="Ruta del archivo CSV de salida. Si no se especifica, no se exporta CSV.",
    )

    return parser


def _parse_ports(ports_str: str) -> list[int]:
    """Convierte cadena de puertos separados por coma a lista de enteros."""
    parts = [p.strip() for p in ports_str.split(",") if p.strip()]
    if not parts:
        raise argparse.ArgumentTypeError(
            "Se requiere al menos un puerto PON (ejemplo: --ports 0,1,2)."
        )
    result: list[int] = []
    for part in parts:
        try:
            result.append(int(part))
        except ValueError:
            raise argparse.ArgumentTypeError(
                f"Puerto inválido: '{part}'. Se esperan enteros separados por coma."
            )
    return result


def _build_config(args: argparse.Namespace) -> TestConfig:
    """Construye TestConfig a partir de los argumentos parseados."""
    pon_ports = _parse_ports(args.ports)

    logging_config = LoggingConfig(
        log_level=args.log_level,
        log_file_path=args.log_file,
    )

    config = TestConfig(
        olt_model=args.model,
        olt_host=args.host,
        snmp_community=args.community,
        snmp_port=args.snmp_port,
        shelf=args.shelf,
        slot=args.slot,
        pon_ports=pon_ports,
        onts_per_port=args.onts_per_port,
        serial_prefix=args.serial_prefix,
        line_profile=args.line_profile,
        service_profile=args.service_profile,
        mgmt_vlan=args.mgmt_vlan,
        hsi_vlan=args.hsi_vlan,
        snmp_timeout=args.snmp_timeout,
        snmp_retries=args.snmp_retries,
        concurrency_level=args.concurrency,
        cpu_monitor_enabled=args.cpu_monitor,
        cpu_sample_interval=args.cpu_interval,
        logging=logging_config,
        csv_output_path=args.csv_output or "provision_report.csv",
        mode=args.mode,
    )

    config.validate()
    return config


def _progress_handler(data: dict | None) -> None:
    """Imprime progreso en consola al recibir eventos test_progress."""
    if data is None:
        return
    completed = data.get("completed_onts", 0)
    total = data.get("total_onts", 0)
    percent = data.get("percent_complete", 0.0)
    sys.stdout.write(
        f"\r  Progreso: {completed}/{total} ONTs ({percent:.1f}%)"
    )
    sys.stdout.flush()


def _migration_phase_handler(data: dict | None) -> None:
    """Imprime inicio de fase de migración en consola."""
    if data is None:
        return
    phase = data.get("phase", "")
    phase_number = data.get("phase_number", 0)
    print(f"\n--- Fase {phase_number}: {phase.capitalize()} ---")


def _migration_phase_complete_handler(data: dict | None) -> None:
    """Imprime fin de fase de migración en consola."""
    if data is None:
        return
    phase = data.get("phase", "")
    phase_number = data.get("phase_number", 0)
    wall_clock = data.get("wall_clock_time_s", 0.0)
    success = data.get("success_count", 0)
    errors = data.get("error_count", 0)
    print(
        f"\n  Fase {phase_number} ({phase}) completada: "
        f"{wall_clock:.2f}s, {success} ok, {errors} errores"
    )


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada principal de la CLI.

    Args:
        argv: Lista de argumentos. Si es None, usa sys.argv[1:].

    Returns:
        Código de salida: 0 éxito, 1 error.
    """
    parser = _build_parser()
    args = parser.parse_args(argv)

    # --- Construir configuración ---
    try:
        config = _build_config(args)
    except (ValueError, argparse.ArgumentTypeError) as exc:
        print(f"Error de configuración: {exc}", file=sys.stderr)
        return 1

    # --- Preparar eventos y suscribir progreso ---
    emitter = EventEmitter()
    emitter.on("test_progress", _progress_handler)

    if config.mode == "migration":
        return _run_migration(config, emitter, args)
    return _run_provision(config, emitter, args)


def _run_provision(
    config: TestConfig, emitter: EventEmitter, args: argparse.Namespace
) -> int:
    """Ejecuta el modo provision (comportamiento original)."""
    try:
        service = ProvisioningService(config, emitter)
        report = service.run_test()
    except SNMPError as exc:
        print(f"\nError SNMP: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"\nError inesperado: {exc}", file=sys.stderr)
        return 1

    # Salto de línea tras la barra de progreso
    print()

    # --- Mostrar reporte en consola ---
    gen = ReportGenerator(report)
    print(gen.generate_console_report())

    # --- Exportar CSV si se solicitó ---
    if args.csv_output:
        try:
            gen.export_csv(args.csv_output)
            print(f"\nCSV exportado a: {args.csv_output}")
        except OSError as exc:
            print(f"\nError al exportar CSV: {exc}", file=sys.stderr)
            return 1

    return 0


def _run_migration(
    config: TestConfig, emitter: EventEmitter, args: argparse.Namespace
) -> int:
    """Ejecuta el modo migration (flujo completo de 3 fases)."""
    emitter.on("migration_phase_start", _migration_phase_handler)
    emitter.on("migration_phase_complete", _migration_phase_complete_handler)

    try:
        service = MigrationService(config, emitter)
        report = service.run_migration()
    except SNMPError as exc:
        print(f"\nError SNMP: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"\nError inesperado: {exc}", file=sys.stderr)
        return 1

    # Salto de línea tras la barra de progreso
    print()

    # --- Mostrar reporte en consola ---
    gen = MigrationReportGenerator(report)
    print(gen.generate_console_report())

    # --- Exportar CSV si se solicitó ---
    if args.csv_output:
        try:
            gen.export_csv(args.csv_output)
            print(f"\nCSV exportado a: {args.csv_output}")
        except OSError as exc:
            print(f"\nError al exportar CSV: {exc}", file=sys.stderr)
            return 1

    return 0
