"""Corre los benchmarks AT, BW y CM con cada configuración de MTSA y guarda los resultados en un CSV.

Uso:
    python run_benchmark.py --mtsa /ruta/a/mtsa [--java /ruta/a/java] [-n 15] [-k 15]

Si el CSV ya existe, retoma desde donde quedó: no vuelve a correr las instancias que ya están.
"""
import argparse
import csv
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path

import pandas as pd

# ── Configuración ──────────────────────────────────────────────────────────────
TIMEOUT_SECONDS = 30 * 60  # 30 minutos
# Heap máximo de la JVM. Por defecto es 1/4 de la RAM, y armar el director no compacto al final
# de PORGeneralizedController se queda sin memoria en casos grandes aunque la síntesis ya haya terminado.
JVM_MAX_HEAP = "-Xmx10g"
GENERALIZED_CLI_CLASS = ("MTSTools.ac.ic.doc.mtstools.model.operations.DCS.partialOrderReduction"
                         ".generalization.handMadeBenchmarks.PORGeneralizedCLI")
CSV_FILE = Path(__file__).parent / "resultados_experimentacion.csv"

# Se completan en main() a partir de los argumentos
JAVA = "java"
MTSA_JAR = None
FSP_BENCHMARK_DIR = None
# ──────────────────────────────────────────────────────────────────────────────

ALGORITHMS = [
    "MonolithicController",
    "DirectedController",
    "PORController",
    "PORGeneralizedController",
]

PROBLEMS = ["AT", "CM", "BW"]

FIELDNAMES = [
    "problema", "n", "k", "algoritmo", "status",
    "synthesis_time_ms", "max_memory_mb", "expanded_states", "used_states",
    "expanded_transitions", "used_transitions", "heuristic_time_ms",
]


def parse_output(output: str) -> dict:
    """Extrae las métricas que imprime MTSA al terminar la síntesis."""
    def extract_number(pattern, cast=None):
        m = re.search(pattern, output)
        if not m:
            return None
        return cast(m.group(1)) if cast else m.group(1)

    def extract_memory_mb():
        m = re.search(r"maxMemoryUsed:\s*([\d.]+)\s*(MB|KB|GB)?", output)
        if not m:
            return None
        value = float(m.group(1))
        unit = m.group(2)
        if unit == "KB":
            return value / 1024
        elif unit == "GB":
            return value * 1024
        return value  # MB o sin unidad

    def extract_time_ms(pattern):
        m = re.search(pattern + r"\s*(ms|s)?", output)
        if not m:
            return None
        value = float(m.group(1))
        unit = m.group(2)
        if unit == "s":
            return int(value * 1000)
        return int(value)  # ms o sin unidad

    return {
        "synthesis_time_ms":    extract_time_ms(r"Elapsed in Synthesis:\s*(\d+)"),
        "max_memory_mb":        extract_memory_mb(),
        "expanded_states":      extract_number(r"ExpandedStates:\s*(\d+)", int),
        "used_states":          extract_number(r"UsedStates:\s*(\d+)", int),
        "expanded_transitions": extract_number(r"ExpandedTransitions:\s*(\d+)", int),
        "used_transitions":     extract_number(r"UsedTransitions:\s*(\d+)", int),
        "heuristic_time_ms":    extract_time_ms(r"heuristicTime:\s*(\d+)"),
    }


def case_file(problem, n, k):
    return f"{FSP_BENCHMARK_DIR}/{problem}/{problem}-{n}-{k}.fsp"


def run_java(args) -> tuple:
    """Corre MTSA con los argumentos dados y devuelve (status, métricas)."""
    cmd = [
        JAVA, JVM_MAX_HEAP, "-cp", MTSA_JAR,
        "-Dfile.encoding=UTF-8",
        "-Dsun.stdout.encoding=UTF-8",
        "-Dsun.stderr.encoding=UTF-8",
        *args,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_SECONDS)
        output = proc.stdout + proc.stderr
        if proc.returncode != 0 or "OutOfMemoryError" in output:
            return "OM", None
        return "OK", parse_output(output)
    except subprocess.TimeoutExpired:
        return "TO", None


def run_case(problem, n, k, algorithm):
    return run_java(["ltsa.ui.LTSABatch", "-i", case_file(problem, n, k), "-c", algorithm])


# Corre PORController pero sin calcular el isomorfismo con IsomorphismCalculator: arma los LTSs y los
# grupos de isomorfismo directo con el generador a mano de cada problema (ver PORGeneralizedCLI), para
# poder comparar el tiempo de síntesis sin que el cálculo del isomorfismo lo infle.
def run_case_without_isomorphism(problem, n, k):
    return run_java([GENERALIZED_CLI_CLASS, problem, str(n), str(k)])


def append_row(row: dict):
    write_header = not CSV_FILE.exists()
    with open(CSV_FILE, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES, extrasaction="ignore", restval="")
        if write_header:
            writer.writeheader()
        writer.writerow(row)


def terminó_ok(rows, p, n, k, algo):
    return any(r["n"] == n and r["k"] == k and r["algoritmo"] == algo and r["problema"] == p
               and r["status"] == "OK" for r in rows)


# AT-n-k tiene solución sii k >= n (esa es la diagonal).
def tiene_solucion_AT(n, k):
    return k >= n


# Devuelve el caso más chico que tiene que haber terminado con OK para que valga la pena correr (p, n, k),
# o None si no hay ninguno (si ese caso no terminó, este tampoco lo va a hacer). En todos los problemas es
# (n, k-1), pero en AT tiene que estar del mismo lado de la diagonal (con o sin solución): si (n, k-1) queda
# del otro lado, se usa el anterior en la misma diagonal, (n-1, k-1).
def caso_anterior(p, n, k):
    if k == 1:
        return None
    if p == "AT" and tiene_solucion_AT(n, k - 1) != tiene_solucion_AT(n, k):
        return (n - 1, k - 1) if n > 1 else None
    return (n, k - 1)


# Corre run_fn(p, n, k) y lo guarda en la tabla bajo el nombre de algoritmo "algo", salvo que ese caso
# ya esté calculado (retomando desde el CSV) o que su caso_anterior no haya terminado con OK.
def run_and_record(rows, p, n, k, algo, run_fn):
    ya_calculado = any(r["n"] == n and r["k"] == k and r["algoritmo"] == algo and r["problema"] == p for r in rows)
    if ya_calculado:
        print(f"Ya calculado: {p}-{n}-{k} con {algo}")
        return
    anterior = caso_anterior(p, n, k)
    if anterior and not terminó_ok(rows, p, *anterior, algo):
        print(f"Salteando {p}-{n}-{k} con {algo}: {p}-{anterior[0]}-{anterior[1]} no terminó con OK")
        return
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Calculando {p}-{n}-{k} con {algo}")
    status, metrics = run_fn(p, n, k)
    new_row = {"problema": p, "n": n, "k": k, "algoritmo": algo, "status": status}
    print(f"Terminó con {status}")
    if metrics:
        new_row.update(metrics)
    rows.append(new_row)
    append_row(new_row)


def run_experiment(n_values, k_values):
    # Cargar resultados previos si existen
    if CSV_FILE.exists():
        rows = pd.read_csv(CSV_FILE).to_dict("records")
        print(f"Retomando desde {CSV_FILE} ({len(rows)} casos ya calculados)")
    else:
        rows = []

    for p in PROBLEMS:
        for n in n_values:
            for k in k_values:
                for algo in ALGORITHMS:
                    run_and_record(rows, p, n, k, algo, lambda p, n, k, algo=algo: run_case(p, n, k, algo))

                    # Además de PORController "normal", corro la misma síntesis pero sin calcular el
                    # isomorfismo (usando el generador a mano de cada problema), para poder comparar
                    # cuánto pesa ese cálculo por separado.
                    if algo == "PORController":
                        run_and_record(rows, p, n, k, "PORControllerGivenIsomorphisms", run_case_without_isomorphism)

    print("Listo.")


def main():
    global JAVA, MTSA_JAR, FSP_BENCHMARK_DIR

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mtsa", required=True, type=Path,
                        help="raíz del repositorio de MTSA (la carpeta que contiene maven-root/)")
    parser.add_argument("--java", default="java", help="ejecutable de Java 25 (por defecto, el del PATH)")
    parser.add_argument("-n", type=int, default=15, help="n máximo (por defecto 15)")
    parser.add_argument("-k", type=int, default=15, help="k máximo (por defecto 15)")
    args = parser.parse_args()

    mtsa_module = args.mtsa / "maven-root" / "mtsa"
    JAVA = args.java
    MTSA_JAR = str(mtsa_module / "target" / "mtsa-1.0-SNAPSHOT.jar")
    FSP_BENCHMARK_DIR = str(mtsa_module / "src" / "test" / "benchmarks" / "OTF-NonBlockingBenchmark" / "fsp")

    for ruta in (MTSA_JAR, FSP_BENCHMARK_DIR):
        if not os.path.exists(ruta):
            parser.error(f"no existe {ruta} (¿compilaste MTSA con mvn package?)")

    run_experiment(range(1, args.n + 1), range(1, args.k + 1))


if __name__ == "__main__":
    main()
