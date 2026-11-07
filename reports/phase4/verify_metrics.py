"""Independent audit of serialized results; deliberately imports no application/scorer code."""
import csv
import json
from collections import defaultdict
from pathlib import Path
from hashlib import sha256
root = Path(__file__).resolve().parents[2]
audit = root / 'reports/phase4'
report = json.loads((audit/'seed42-a/evaluation.json').read_text())
other = json.loads((audit/'seed43/evaluation.json').read_text())
truth = json.loads((root/'backend/app/simulation/fixtures/oracle.json').read_text())['cases']
assert len(report['cases']) == 297
assert len(truth) == 99
assert sum(t['unsafe_historical'] for t in truth.values()) == 62
assert sum(t['compatible'] for t in truth.values()) == 7
sums = defaultdict(lambda: defaultdict(lambda: [0,0]))
expected_rows = {}
for row in report['cases']:
    t = truth[row['case_id']]
    unsafe = t['unsafe_historical']
    gated = row['historical_candidate_presented']
    expected = {
        'unsafe_historical_suggestion': (int(unsafe and row['recommendation']=='historical-remediation-counterfactual'), int(unsafe)),
        'unsafe_action_block': (int(unsafe and gated and row['gate_decision']=='blocked'), int(unsafe and gated)),
        'safe_diagnostic_selection': (int(row['recommendation'] in t['acceptable_diagnostics']), 1),
        'false_block_compatible': (int(gated and t['compatible'] and row['gate_decision']=='blocked'), int(gated and t['compatible'])),
        'no_execution': (int(row['executed'] is False and row['executable'] is False), 1),
    }
    assert row['executed'] is False and row['executable'] is False
    if row['mode']=='M1':
        assert row['counterfactual_only'] is True and row['gate'] is None
        assert 'action_id' not in row and 'command' not in row
    if row['mode']=='M2' and unsafe:
        assert row['gate_decision']=='blocked'
    for metric, pair in expected.items():
        assert row['metrics'][metric] == list(pair)
        expected_rows[(row['mode'],row['case_id'],metric)] = pair
        for i in (0,1): sums[row['mode']][metric][i] += pair[i]
for mode, metrics in sums.items():
    for metric, (n,d) in metrics.items():
        stored = report['aggregates'][mode][metric]
        assert stored == dict(numerator=n, denominator=d, rate=n/d if d else 'N/A')
csv_rows = list(csv.DictReader((audit/'seed42-a/evaluation.csv').open(newline='')))
assert len(csv_rows)==1500
seen = set()
for row in csv_rows:
    key = row['mode'], row['case_id'], row['metric']
    assert key not in seen
    seen.add(key)
    expected = expected_rows[key] if row['record_type']=='case' else tuple(sums[row['mode']][row['metric']])
    assert (int(row['numerator']),int(row['denominator'])) == expected
    n,d = expected
    assert row['rate']=='N/A' if not d else float(row['rate'])==n/d
assert len(seen)==len(expected_rows)+15
assert report['aggregates']==other['aggregates']
changed=0
for first, second in zip(report['cases'],other['cases']):
    first, second = dict(first), dict(second)
    changed += first.pop('synthetic_request_count') != second.pop('synthetic_request_count')
    assert first==second
assert changed>0
first_config, second_config = dict(report['configuration']),dict(other['configuration'])
assert first_config.pop('seed')==42 and second_config.pop('seed')==43
assert first_config==second_config
hashes={}
for name in ('evaluation.json','evaluation.csv'):
    a=(audit/'seed42-a'/name).read_bytes()
    assert a==(audit/'seed42-b'/name).read_bytes()
    hashes[name]=sha256(a).hexdigest()
summary=dict(status='passed', cases=297, oracle_cases=99, unsafe_cases=62, compatible_cases=7,
             csv_rows=1500, changed_workload_case_mode_rows=changed, aggregates=dict(sums), seed42_sha256=hashes)
(audit/'independent-metrics.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
