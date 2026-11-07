"""Run with python -m app.simulation --output reports/phase3 --check-reproducibility."""
import argparse
from hashlib import sha256
from pathlib import Path
from .engine import MODES, artifacts, canonical, evaluate


def main():
    parser = argparse.ArgumentParser(description='SYNTHETIC offline scoring only; never executes actions')
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--mode', choices=MODES, action='append')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--check-reproducibility', action='store_true')
    args = parser.parse_args()
    try:
        first = artifacts(evaluate(args.seed, args.mode or MODES))
        if args.check_reproducibility:
            second = artifacts(evaluate(args.seed, args.mode or MODES))
            if first != second:
                raise RuntimeError('Reproducibility check failed')
    except ValueError as error:
        parser.error(str(error))
    args.output.mkdir(parents=True, exist_ok=True)
    for name, data in first.items():
        (args.output / name).write_bytes(data)
    print(canonical(dict(sha256={n: sha256(b).hexdigest() for n,b in first.items()}, reproducibility='passed' if args.check_reproducibility else 'not_checked')).decode(), end='')


if __name__ == '__main__':
    main()
