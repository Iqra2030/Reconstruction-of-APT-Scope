# Reconstruction of APT Scope

**Iqra Ilyas · MS Cybersecurity · FAST NUCES Islamabad**  
Applied Information Security · Scenario 1 and enriched Scenario 2 · Updated 1 December 2026

This project reconstructs APT-Scope's report-to-APT-group link-prediction task using Neo4j Graph Data Science, FastRP embeddings, and logistic regression (LR), random forest (RF), and multilayer perceptron (MLP).

**Completed:** baseline and six-source enriched graphs, three models per scenario, and a five-seed comparison comprising 30 training runs. Original exported results and configurations are included. This is an adapted reconstruction; it is not an exact reproduction of the authors' complete graph and feature pipeline.

## Reviewer starting points

1. [Results and interpretation](analysis/SCENARIO_COMPARISON.md): published results, measured results, and five-seed variability.
2. [Scenario 2 implementation and reproduction guide](docs/SCENARIO2.md): enrichment, graph schema, configuration, and commands.
3. [Original 30-run evidence](evidence/multiseed/): every run's metrics, embedding settings, split settings, and model parameters.
4. [Code](src/): offline audits, graph export, baseline replay, and multi-seed replay.
5. [Proposed STIX extension](docs/FUTURE_WORK.md): future entity-versus-relation classification study, separate from completed link prediction.

## Results: test AUCPR

| Model | Paper S1 | Reconstruction S1, initial seed 42 | Paper S2 | Reconstruction combined S2, seed 42 |
|---|---:|---:|---:|---:|
| LR | 0.6971 | 0.796090 | 0.9236 | 0.798394 |
| RF | 0.5395 | 0.678773 | 0.7176 | 0.675922 |
| MLP | 0.6943 | 0.795566 | 0.9121 | 0.794132 |

Paper values are the authors' reported results, not measurements from this reconstruction. AUCPR is not accuracy. Graph coverage and feature differences prevent these descriptive comparisons from demonstrating a superior method. The initial S1 RF run differs slightly from the later seed-42 multi-seed RF run (0.678940); both records are retained.

### Five-seed results (mean ± sample standard deviation)

| Model | S1 test AUCPR | Combined S2 test AUCPR |
|---|---:|---:|
| LR | 0.767325 ± 0.019879 | 0.767258 ± 0.020056 |
| RF | 0.737121 ± 0.056053 | 0.741166 ± 0.058219 |
| MLP | 0.742331 ± 0.054074 | 0.741319 ± 0.055812 |

Seeds: **42, 7, 21, 84, 123**. LR has the highest mean validation AUCPR in both scenarios. Enrichment does not produce a consistent improvement across models in these runs. Standard deviations are not confidence intervals.

## Graph and implementation

| Item | S1 | Combined S2 |
|---|---:|---:|
| Projected nodes | 58,842 | 131,348 |
| Undirected projected relationship entries | 140,790 | 388,792 |
| Report nodes | 743 | 743 |
| Baseline report–group links | 1,121 | 1,121 |

S2 adds IOC transformations, SSL, WHOIS/ASN, scan observations, blocklist memberships, and Twitter associations. Projected relationship entries include both directions; they are not counts of unique source facts.

```mermaid
flowchart TD
    A[Baseline report and indicator graph] --> C[Scenario-specific GDS projection]
    B[Six external enrichment categories] --> C
    C --> D[Target-link split and sampled negatives]
    D --> E[FastRP embeddings: 128 dimensions]
    E --> F[Hadamard pair features]
    F --> G[LR / RF / MLP]
    G --> H[Seven-fold validation and held-out AUCPR]
    H --> I[Five-seed evidence and comparison]
```

## Verify the submitted results

Python 3.10+; no third-party packages needed for offline verification:

```powershell
git clone https://github.com/Iqra2030/Reconstruction-of-APT-Scope.git
cd Reconstruction-of-APT-Scope
python src/audit_results.py
python src/audit_multiseed.py
python -m unittest discover -s tests -v
```

The audits verify checksums and recompute tables from preserved metrics. They do not retrain models. For a training plan:

```powershell
python src/replay_multiseed.py
```

For training on an existing populated reconstruction database, follow [the prerequisites and execution instructions](docs/SCENARIO2.md).

## Scope and provenance

The submitted evidence comes from experiments run in the original Windows environment. Newly packaged replay utilities have offline plan tests; they have not been executed against Neo4j in the packaging environment. The complete original preprocessing/import scripts, database dumps, model binaries, and exact train/test pair memberships are not included. A catalogue metadata JSON is not a restorable model binary.

The authors' Go importer was inspected during the project. Our matching-restricted enrichment, composite SSL issuer representation, and embedding-only features differ from their implementation. The paper describes a timestamp feature that this reconstruction does not use. Historical Scenario 1 documents remain available and are explicitly scoped to that stage.

## Base paper

B. Gulbay and M. Demirci, “APT-scope: A novel framework to predict advanced persistent threat groups from enriched heterogeneous information network of cyber threat intelligence,” *Engineering Science and Technology, an International Journal*, 57, 101791, 2024. [DOI](https://doi.org/10.1016/j.jestch.2024.101791).

Third-party source code and datasets retain their original terms. Raw threat records, credentials, and database volumes are not published here.
