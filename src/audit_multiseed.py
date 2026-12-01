"""Verify original 30-run evidence and regenerate the five-seed comparison."""
import csv
import hashlib
import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def audit(root=ROOT):
    evidence = root / 'evidence/multiseed'
    manifest = json.loads((root/'evidence/multiseed-SHA256.json').read_text())
    for name, digest in manifest.items():
        if hashlib.sha256((evidence/name).read_bytes()).hexdigest() != digest:
            raise ValueError('Evidence checksum mismatch: '+name)
    plan = json.loads((evidence/'experiment-plan.json').read_text())
    saved = json.loads((evidence/'summary.json').read_text())
    rows = []
    for scenario in plan['scenarios']:
        graph=json.loads((evidence/(scenario+'-graph.json')).read_text())
        expected=plan['scenarios'][scenario]
        if (graph['nodeCount'],graph['relationshipCount']) != (expected['nodes'],expected['edges']):
            raise ValueError('Graph metadata mismatch')
        for model in plan['candidates']:
            values=[]
            for seed in plan['seeds']:
                run=json.loads((evidence/f'{scenario}-{model}-seed-{seed}.json').read_text())
                if run['requestedConfiguration']['randomSeed'] != seed or run['embeddingConfiguration']['randomSeed'] != seed:
                    raise ValueError('Seed mismatch')
                if run['splitConfiguration'] != plan['split']:
                    raise ValueError('Split mismatch')
                metrics=run['modelInfo']['metrics']['AUCPR']
                values.append((metrics['validation']['avg'],metrics['test']))
            row={'scenario':scenario,'model':model.upper(),'runs':len(values)}
            for i,key in enumerate(('validation','test')):
                numbers=[v[i] for v in values]
                row[key+'_mean']=statistics.mean(numbers)
                row[key+'_sd']=statistics.stdev(numbers)
            original=next(x for x in saved if x['scenario']==scenario and x['model']==model.upper())
            for key in ('validation_mean','validation_sd','test_mean','test_sd'):
                if not math.isclose(row[key],original[key],abs_tol=1e-12):
                    raise ValueError('Summary mismatch: '+key)
            rows.append(row)
    return rows

def main():
    rows=audit()
    output=ROOT/'analysis/multiseed-summary.csv'
    with output.open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    for row in rows:
        print(f"{row['scenario']:12} {row['model']:3} test {row['test_mean']:.6f} +/- {row['test_sd']:.6f}")
    print('PASS: 30 runs, checksums, seeds, splits, graph totals and six summary rows verified.')

if __name__=='__main__':main()
