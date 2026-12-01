# Scenario 1 and Scenario 2 comparison

Metric: GDS AUCPR. This analysis uses all 30 exported training runs.

| Scenario | Model | Validation mean ± SD | Test mean ± SD |
|---|---|---:|---:|
| s1 | LR | 0.763740 ± 0.015560 | 0.767325 ± 0.019879 |
| s1 | RF | 0.731966 ± 0.025881 | 0.737121 ± 0.056053 |
| s1 | MLP | 0.730507 ± 0.066541 | 0.742331 ± 0.054074 |
| s2_combined | LR | 0.762948 ± 0.015596 | 0.767258 ± 0.020056 |
| s2_combined | RF | 0.733675 ± 0.024536 | 0.741166 ± 0.058219 |
| s2_combined | MLP | 0.730610 ± 0.065555 | 0.741319 ± 0.055812 |

## Change after enrichment

| Model | S2 minus S1 mean test AUCPR |
|---|---:|
| LR | -0.000067 |
| RF | +0.004044 |
| MLP | -0.001011 |

LR is selected by highest mean validation AUCPR in both scenarios. RF has a small positive mean change; LR and MLP do not. These results do not establish a consistent enrichment benefit or statistical significance. Sample standard deviations describe run variability, not confidence intervals. Evaluation pairs were not exported; equal seeds across different graph projections do not prove paired test sets.

## Published reference versus initial seed-42 reconstruction

| Model | Paper S1 | Reconstruction S1 | Paper S2 | Reconstruction combined S2 |
|---|---:|---:|---:|---:|
| LR | 0.6971 | 0.796090 | 0.9236 | 0.798394 |
| RF | 0.5395 | 0.678773 | 0.7176 | 0.675922 |
| MLP | 0.6943 | 0.795566 | 0.9121 | 0.794132 |

Published reference: [Gulbay and Demirci, 2024, Table 6](https://doi.org/10.1016/j.jestch.2024.101791). Published results are not this project's results. The original S1 evidence and later multi-seed RF run differ slightly (0.678773 versus 0.678940); neither is substituted for the other.

The reconstruction uses different graph coverage, matching-restricted enrichment and embedding-only features. The paper describes an additional timestamp feature. Without controlled ablations, none of these differences is a proven cause of the result gap. Repeated MLP scores of exactly 0.75 require prediction-level diagnostics before interpretation.

## Audit

Run `python src/audit_multiseed.py`. It verifies the preserved archive entries against SHA-256 checksums, checks seed/split/graph consistency, and recomputes the six aggregate rows. The generated `analysis/multiseed-summary.csv` is suitable for plotting. The original evidence is under `evidence/multiseed/`.
