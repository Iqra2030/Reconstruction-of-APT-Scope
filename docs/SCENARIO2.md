# Scenario 2: implementation and reproduction

## Completed processing

1. Preserve the Scenario 1 database and source dumps.
2. Restore each PostgreSQL source into its own database; remove source-dump database-creation/reconnection directives for the Windows target.
3. Export normalized existing indicator keys from Neo4j. Hold malformed records for review rather than silently changing identifiers.
4. Match external evidence to baseline and previously added external endpoints. Preserve source IDs, observation counts, timestamps, and source-file digests.
5. Import enrichment with separate S2 labels and relationships. Retain baseline nodes and report–group associations.
6. Build a fresh combined GDS graph; existing projections do not automatically receive database changes.
7. Train the same three classifier families with fixed split settings, then repeat both scenarios with five seeds.
8. Export per-run evidence before removing temporary model catalogue entries, avoiding the unlicensed three-model catalogue limit.

This describes the executed workflow from session outputs and exports. The original Windows ingestion scripts are not part of the supplied source package. The replay below starts from an already populated graph.

## Enrichment coverage

Counts below were verified by import manifests shown in the implementation session; the complete import manifests are not bundled in the multi-seed archive.

| Source category | Imported evidence |
|---|---|
| IOC transformations | 45,250 connections; 43,094 additional endpoint keys; 1,779 baseline candidates matched |
| SSL | 45 endpoint–certificate links; 38 certificates; 47 accepted observations |
| WHOIS / ASN | 105 WHOIS records; 8 ASN links |
| Scan | 159 scan records; 1,621 port observations |
| Blocklists | 42,052 links; 25 source-list nodes; 39,103 graph endpoints |
| Twitter | 17,756 indicator–post links; 16,927 posts; 10,516 users |

Certificate SHA-1 matching against the SSL blacklist produced zero matches. No links were manufactured. Blocklist membership and social mentions do not prove maliciousness. Scan vulnerability text does not prove exploitation. Raw texts and property values are not automatically used by topology-only FastRP.

## Configuration used

- Neo4j Community 5.13.0 and GDS 2.6.0.
- Target: `BaselineReport -[HAS_APT_GROUP]-> BaselineGroup`.
- Graph: undirected, baseline plus applicable context relationships. Old `AptReport`/`AptGroup` nodes are excluded.
- FastRP: 128 dimensions, iteration weights `[0,1,1]`, normalization strength 0, node self influence 0, concurrency 1.
- Pair feature: Hadamard product of embeddings. No timestamp feature.
- Split: test fraction 0.2; training fraction 0.25 of the remainder; 7 validation folds; negative sampling ratio 1.0.
- Seeds: 42, 7, 21, 84, 123; each seed applied to embeddings and training.
- LR: maximum 100 epochs, learning rate 0.001, batch size 100, patience 1, tolerance 0.001, penalty 0.
- RF: 100 trees, GINI, maximum depth 2147483647, minimum split 2, minimum leaf 1, sample ratio 1.
- MLP: one hidden layer of 100 units; optimizer settings as LR.

Exact requested parameters are preserved in `evidence/multiseed/experiment-plan.json` and each run JSON. These are reconstruction settings, not a claim of verified author settings.

## Replay commands

First run the offline audits from the README. To inspect all 30 planned training jobs without connecting:

```powershell
python src/replay_multiseed.py
```

To execute, first restore your own populated reconstruction database and install GDS 2.6.0. Source data and a restorable snapshot must be supplied separately. Ensure at least one model catalogue slot is free; the script never drops pre-existing models.

```powershell
python -m venv replay-env
.\replay-env\Scripts\python.exe -m pip install -r requirements.txt
.\replay-env\Scripts\python.exe src/replay_multiseed.py --execute --uri bolt://localhost:7687 --database neo4j --user neo4j
```

The password is prompted locally. Each run saves results before dropping its own temporary catalogue model. New projections and pipelines use unique names and are cleaned up. Stored Neo4j nodes and relationships are unchanged. Results go to `runs/`; archived evidence is never overwritten. The replay utility is newly assembled from metadata and offline-tested, not live-validated in this submission environment. Graph totals are a preflight check, not proof of identical graph contents or exact score reproducibility.

## Interpretation and fidelity

This is transductive link prediction, not campaign-disjoint classification of unseen reports. Same random seeds across different graph projections do not establish identical evaluation pairs. The seed changes both embeddings and training, so their separate effects are not isolated. Five seeds are a sensitivity analysis, not five independent datasets.

The original importer expands the graph more broadly. This reconstruction restricts enrichment matches, uses a composite SSL issuer node, and omits the paper's timestamp feature. These are plausible contributors to different results, but their causal effects have not been isolated. Exact 0.75 MLP results for seeds 7 and 123 warrant prediction-level diagnostics; available metadata cannot establish the cause.

The STIX 2.1, campaign-disjoint E1/E2, macro-F1, and SHAP study remains a proposed extension.
