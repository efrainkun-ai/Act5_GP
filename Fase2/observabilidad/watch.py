"""Supervisa un endpoint mediante sondas sintéticas sin inyectar fallas."""
import argparse
from pathlib import Path
from time import sleep

from .execute import CONFIG, append_json, read_json, utc
from .monitor import AlertEngine, summarize
from .probes import measure


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', required=True)
    parser.add_argument('--latency-ms', required=True, type=float)
    parser.add_argument('--windows', type=int, default=5)
    parser.add_argument('--interval', type=float, default=60)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.latency_ms <= 0 or args.windows < 1 or args.interval < 0:
        parser.error('Los límites y el número de ventanas deben ser válidos.')
    if args.output.exists():
        parser.error('Indica un archivo nuevo para conservar la ejecución previa.')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    config = read_json(CONFIG)
    alerts = AlertEngine(config)
    for window in range(1, args.windows + 1):
        rows = measure(args.url)
        metrics = summarize(rows, config, args.latency_ms, 0.0)
        # La distribución de los canarios es fija. La deriva real requiere entradas autorizadas.
        metrics['jsd_bits'] = None
        entry = {'utc': utc(), 'window': window, 'latency_limit_ms': args.latency_ms,
                 'metrics': metrics, 'alerts': alerts.evaluate(metrics),
                 'model_versions': sorted({r['model_version'] for r in rows if r['model_version']})}
        append_json(args.output, entry)
        if window < args.windows:
            sleep(args.interval)


if __name__ == '__main__':
    main()
