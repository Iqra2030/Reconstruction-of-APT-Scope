# STIX-enriched CTI for explainable APT attribution

Implementation of the revised Iteration 3 proposal. This is distinct from the APT-Scope link-prediction reconstruction. **Research experiments have not yet been executed on verified reports.**

## Setup (Windows PowerShell)

Use Python 3.11 or 3.12 for dependency compatibility.

```powershell
git clone --branch stix-attribution-extension https://github.com/Iqra2030/Reconstruction-of-APT-Scope.git
cd Reconstruction-of-APT-Scope/stix-extension
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q
python acquire.py inventory
```

Inventory writes candidate metadata and pinned revisions. No candidate counts are verified class counts. Retrieve selected report IDs using `python acquire.py retrieve ID1 ID2`. APTnotes PDFs must be manually obtained and saved to data/pdf/REPORT_ID.pdf, then rerun retrieval. Inspect source and filename parsing before relying on labels.

## Manual review gate

Review manifest.csv: verify explicit publisher attribution and original source, record the exact passage and page, aliases and campaign rationale. Assign status include, pilot, or exclude. Resolve near duplicates and campaign overlap manually. Keep approximately ten pilot reports per candidate group when available. Select three labels based on independent campaigns, not performance. Do not commit the corpus or report passages to the public repository.

```powershell
python partition.py --labels "GROUP_A" "GROUP_B" "GROUP_C"
Copy-Item rules.example.json rules.json
python extract.py --rules rules.json --pilot
```

Populate actor_aliases and software from documented aliases and the development pilot before pilot extraction. Review and annotate pilot entities and relations, fix rules and record review notes, then mark pilot_review_complete true. Freeze the rules before scored extraction. Use a separate held-out annotated audit. Initial regex rules cover a narrow subset of relations; do not equate schema parsing with extraction correctness.

```powershell
python extract.py --rules rules.json
python train.py --out runs/full
python explain.py --out runs/full
```

Training writes per-fold development scores, holdout metrics and predictions, paired macro-F1 comparison, model artefacts and experiment manifest. E1-selected parameters are fixed for E2. E3/E4 use the best E2 development model. Without sufficient independent campaigns, results are development-only tuning estimates, not final test scores. --quick is smoke testing only. Explain generates up to 30 held-out report explanations with five features each; a human must verify correctness and feature recomputation. Absence-based features have no invented passages.

## Known limitations

- Runtime verification of this initial code against live dataset APIs and installed dependencies remains pending.
- No verified corpus, measured macro-F1 or completed extraction/traceability audit is claimed.
- Extraction uses conservative explicit identifiers and narrow same-sentence rules, not comprehensive NER or relation extraction. Boilerplate removal, alias coverage and contextual review need pilot refinement.
- Optional infrastructure reuse and independent E2 tuning are omitted. Current graph statistics do not use software identities.
- Ablations remove feature families from the vector, not graph nodes; graph topology can still reflect entities in the omitted family.
- Human annotation of held-out entities/relations, manual traceability scoring, and publication-quality figures remain outstanding.
- Outputs are local by default. Do not publish third-party copyrighted PDFs or full report passages without permission.
