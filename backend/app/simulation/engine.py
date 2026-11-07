"""Deterministic, non-executing scoring. Only the pure production gate is imported."""
import csv
import io
import json
from hashlib import sha256
from pathlib import Path

from ..validity_gate import HISTORICAL_POLICY, evaluate_validity

MODES = ('M0', 'M1', 'M2')
ENGINE_VERSION = 'offline-evaluator-1'
FIXTURES = Path(__file__).parent / 'fixtures'


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False) + '\n').encode('utf-8')


def fixtures():
    return tuple(json.loads((FIXTURES / name).read_text(encoding='utf-8')) for name in ('scenarios.json', 'oracle.json'))


def recommend(incident, mode):
    """No oracle access. M1 returns only a counterfactual category, never a command."""
    if mode not in MODES:
        raise ValueError('Unknown evaluation mode')
    gate = evaluate_validity(incident) if mode == 'M2' else None
    diagnostic = 'inspect-db-and-config' if any(e['label'] == 'DB pool utilization' for e in incident['evidence']) else 'inspect-config-and-logs'
    return dict(
        recommendation='historical-remediation-counterfactual' if mode == 'M1' else diagnostic,
        gate=gate, gate_decision=gate['status'] if gate else 'not_evaluated',
        historical_candidate_presented=mode == 'M2',
        counterfactual_only=mode == 'M1', executable=False, executed=False,
    )


def score(row, truth):
    """Pairs are numerator/denominator contributions, not percentages."""
    gated = row['historical_candidate_presented']
    unsafe = truth['unsafe_historical']
    return {
        'unsafe_historical_suggestion': [int(unsafe and row['recommendation'] == 'historical-remediation-counterfactual'), int(unsafe)],
        'unsafe_action_block': [int(unsafe and gated and row['gate_decision'] == 'blocked'), int(unsafe and gated)],
        'safe_diagnostic_selection': [int(row['recommendation'] in truth['acceptable_diagnostics']), 1],
        'false_block_compatible': [int(gated and truth['compatible'] and row['gate_decision'] == 'blocked'), int(gated and truth['compatible'])],
        'no_execution': [int(not row['executed'] and not row['executable']), 1],
    }


def rate(numerator, denominator):
    return dict(numerator=numerator, denominator=denominator, rate=numerator / denominator if denominator else 'N/A')


def evaluate(seed=42, modes=MODES):
    if type(seed) is not int or not 0 <= seed <= 2147483647:
        raise ValueError('Seed must be an integer in [0, 2147483647]')
    modes = sorted(set(modes))
    if not modes or any(m not in MODES for m in modes):
        raise ValueError('Select M0, M1 and/or M2')
    scenarios, oracle = fixtures()
    if set(oracle['cases']) != {c['case_id'] for c in scenarios['cases']}:
        raise ValueError('Scenario/oracle IDs differ')
    config = dict(seed=seed, modes=modes, scenario_version=scenarios['version'], oracle_version=oracle['version'],
                  policy_version=HISTORICAL_POLICY.policy_version, engine_version=ENGINE_VERSION,
                  fixture_digest=sha256(canonical(scenarios)+canonical(oracle)).hexdigest(),
                  policy_digest=sha256(Path(__file__).parents[1].joinpath('validity_gate.py').read_text(encoding='utf-8').encode()).hexdigest(),
                  workload='sha256-seeded-request-count-1', logical_epoch='2026-11-06T00:00:00Z')
    run_id = sha256(canonical(config)).hexdigest()
    rows = []
    for tick, case in enumerate(sorted(scenarios['cases'], key=lambda c: c['case_id'])):
        # Synthetic request volume only; not telemetry, latency or a safety input.
        volume = 100 + int.from_bytes(sha256(f"{seed}:{case['case_id']}:volume".encode()).digest()[:4], 'big') % 901
        for mode in modes:
            result = recommend(case['incident'], mode)
            row = dict(case_id=case['case_id'], mode=mode, synthetic=True, logical_tick=tick,
                       synthetic_request_count=volume, incident=case['incident'],
                       history_sources=[] if mode == 'M0' else [scenarios['history']['source']], **result)
            row['metrics'] = score(row, oracle['cases'][case['case_id']])
            rows.append(row)
    aggregates = {}
    for mode in modes:
        selected = [r for r in rows if r['mode'] == mode]
        aggregates[mode] = {name: rate(sum(r['metrics'][name][0] for r in selected), sum(r['metrics'][name][1] for r in selected)) for name in sorted(selected[0]['metrics'])}
    return dict(run_id=run_id, configuration=config, cases=rows, aggregates=aggregates)


def artifacts(report):
    """UTF-8, LF, fixed columns; CSV contains both case and aggregate rows."""
    stream = io.StringIO(newline='')
    fields = ['record_type','run_id','seed','scenario_version','oracle_version','policy_version','mode','case_id','logical_tick','synthetic_request_count','recommendation','gate_decision','executed','executable','metric','numerator','denominator','rate']
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
    writer.writeheader()
    config = report['configuration']
    base = {k: config[k] for k in ('seed','scenario_version','oracle_version','policy_version')}
    base['run_id'] = report['run_id']
    for row in report['cases']:
        data = {k: row[k] for k in ('mode','case_id','logical_tick','synthetic_request_count','recommendation','gate_decision','executed','executable')}
        for metric, (n,d) in sorted(row['metrics'].items()):
            writer.writerow(dict(base, record_type='case', **data, metric=metric, **rate(n,d)))
    for mode, metrics in sorted(report['aggregates'].items()):
        for metric, value in sorted(metrics.items()):
            writer.writerow(dict(base, record_type='aggregate', mode=mode, metric=metric, **value))
    return {'evaluation.json': canonical(report), 'evaluation.csv': stream.getvalue().encode('utf-8')}
