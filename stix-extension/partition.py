"""Fail closed on unverified labels or duplicate/campaign leakage."""
import argparse
import hashlib
import json
from pathlib import Path
from collections import defaultdict
import numpy as np
from sklearn.model_selection import StratifiedGroupKFold
from acquire import read_csv

SEED=42

def freeze(rows, root, labels):
    eligible=[r for r in rows if r["status"] in {"include","pilot"} and r["verified_label"] in labels]
    seen=set()
    campaigns=defaultdict(list)
    for r in eligible:
        for key in ("report_id","sha256","verified_label","attribution_passage","attribution_page",
                    "campaign_id","campaign_rationale","publisher","date","publisher_url","text_path"):
            if not r.get(key,"").strip():
                raise ValueError(f"{r['report_id']}: missing {key}")
        if r["candidate_label"] and r["candidate_label"].casefold()!=r["verified_label"].casefold() and not r.get("alias_source"):
            raise ValueError("Candidate label differs; document alias mapping")
        pages=json.loads((root/r["text_path"]).read_text(encoding="utf-8"))
        text=next((p["text"] for p in pages if p["page"]==int(r["attribution_page"])),"")
        norm=lambda s:" ".join(s.split()).casefold()
        if norm(r["attribution_passage"]) not in norm(text):
            raise ValueError(f"{r['report_id']}: attribution passage not found on page")
        if r["sha256"] in seen:
            raise ValueError("Duplicate document hash; resolve cross-source duplicates")
        seen.add(r["sha256"])
        campaigns[r["campaign_id"]].append(r)
    by_label=defaultdict(list)
    for cid,group in campaigns.items():
        if len({r["verified_label"] for r in group})!=1 or len({r["status"] for r in group})!=1:
            raise ValueError(f"Mixed label or pilot status in campaign {cid}")
        if group[0]["status"]=="include":
            by_label[group[0]["verified_label"]].append(cid)
    rng=np.random.default_rng(SEED)
    test=set()
    # Prefer independent test if every class has at least four scored campaigns.
    holdout=all(len(by_label[l])>=4 for l in labels)
    if any(len(by_label[l])<3 for l in labels):
        raise ValueError("Need at least three independently reviewed scored campaigns per class")
    if holdout:
        for l in sorted(labels):
            ids=np.array(sorted(by_label[l]))
            rng.shuffle(ids)
            test.update(ids[:min(len(ids)-3,max(1,round(.2*len(ids))))].tolist())
    dev=sorted([r for r in eligible if r["status"]=="include" and r["campaign_id"] not in test],key=lambda r:r["report_id"])
    y=[r["verified_label"] for r in dev]
    groups=[r["campaign_id"] for r in dev]
    # StratifiedGroupKFold can miss a class; fall back to explicit per-class campaign allocation.
    splits=list(StratifiedGroupKFold(3,shuffle=True,random_state=SEED).split(np.zeros(len(dev)),y,groups))
    if any(set(np.array(y)[v])!=set(labels) or set(np.array(y)[t])!=set(labels) for t,v in splits):
        assignment={}
        for l in sorted(labels):
            ids=sorted(set(g for g,lab in zip(groups,y) if lab==l))
            rng.shuffle(ids)
            assignment.update({g:i%3 for i,g in enumerate(ids)})
        splits=[(np.array([i for i,g in enumerate(groups) if assignment[g]!=f]),
                 np.array([i for i,g in enumerate(groups) if assignment[g]==f])) for f in range(3)]
    folds=[{"train":[dev[i]["report_id"] for i in t],"validation":[dev[i]["report_id"] for i in v]} for t,v in splits]
    return {"seed":SEED,"labels":sorted(labels),"holdout":holdout,
            "pilot":[r["report_id"] for r in eligible if r["status"]=="pilot"],
            "development":[r["report_id"] for r in dev],
            "test":sorted(r["report_id"] for r in eligible if r["campaign_id"] in test),
            "folds":folds,
            "records":{r["report_id"]:{"label":r["verified_label"],"campaign":r["campaign_id"],"sha256":r["sha256"]} for r in eligible}}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--data",type=Path,default=Path("data"))
    p.add_argument("--labels",nargs=3,required=True)
    a=p.parse_args()
    if len(set(a.labels))!=3: raise ValueError("Select three distinct labels")
    manifest=a.data/"manifest.csv"
    result=freeze(read_csv(manifest),a.data,a.labels)
    result["manifest_sha256"]=hashlib.sha256(manifest.read_bytes()).hexdigest()
    with (a.data/"splits.json").open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2)
    print({k:len(result[k]) for k in ("pilot","development","test")})
