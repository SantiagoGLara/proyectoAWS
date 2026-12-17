#!/usr/bin/env python3
"""Mide indicador de disponibilidad (/health) y tiempo de recuperación hacia v1."""

import argparse
import time
import urllib.error
import urllib.request


def probe_health(url: str, count: int, interval: float) -> None:
    ok = 0
    latencies: list[float] = []
    for i in range(1, count + 1):
        t0 = time.perf_counter()
        status_code = 0
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                status_code = resp.status
                if status_code == 200:
                    ok += 1
        except urllib.error.HTTPError as exc:
            status_code = exc.code
        except Exception:
            status_code = 0
        ms = round((time.perf_counter() - t0) * 1000, 2)
        latencies.append(ms)
        print(f"[{i}/{count}] GET {url} -> HTTP {status_code} ({ms} ms)")
        if i < count:
            time.sleep(interval)

    pct = round((ok / count) * 100, 2) if count else 0.0
    avg_ms = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    print(f"\nDisponibilidad medida: {ok}/{count} ({pct}%) | Latencia promedio: {avg_ms} ms")


def wait_for_version(base_url: str, expected_version: str, timeout: int = 300) -> None:
    start = time.perf_counter()
    print(f"Midiendo recuperación hacia {expected_version} en {base_url}...")
    while time.perf_counter() - start < timeout:
        try:
            req = urllib.request.Request(f"{base_url.rstrip('/')}/health")
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status == 200 and resp.headers.get("X-App-Version") == expected_version:
                    elapsed = round(time.perf_counter() - start, 2)
                    print(f"Versión {expected_version} activa y saludable en {elapsed} s.")
                    return
        except Exception:
            pass
        time.sleep(2)
    raise SystemExit(f"Tiempo agotado esperando versión {expected_version}.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Medición de disponibilidad y recuperación PaaS.")
    parser.add_argument("--url", required=True, help="URL base de la aplicación (ej. https://mi-env.elasticbeanstalk.com)")
    parser.add_argument("--count", type=int, default=10, help="Número de sondeos a /health")
    parser.add_argument("--interval", type=float, default=1.0, help="Segundos entre sondeos")
    parser.add_argument("--wait-version", default="", help="Si se especifica (ej. v1.0.0), mide tiempo hasta restaurar esa versión")
    args = parser.parse_args()

    if args.wait_version:
        wait_for_version(args.url, args.wait_version)
    probe_health(f"{args.url.rstrip('/')}/health", args.count, args.interval)


if __name__ == "__main__":
    main()
