"""Class-specific model-agnostic SHAP with source provenance; not a human audit."""
import argparse
import json
import time
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import shap
from train import features, sha, SEED

def run(data,out):
    meta=json.loads((out/"run.json").read_text())
    if not meta["has_holdout"]: raise ValueError("Independent test unavailable")
    if sha(data/"splits.json")!=meta["split_sha256"]: raise ValueError("Split changed")
    split=json.loads((data/"splits.json").read_text())
    model_name=meta["explanation_model"]
    fitted=joblib.load(out/f"{model_name}_E2.joblib")
    vector,scaler,model=fitted["vectorizer"],fitted["scaler"],fitted["model"]
    names=vector.get_feature_names_out()
    def transform(r):
        x=vector.transform([features(r,"E2")])
        return scaler.transform(x) if scaler is not None else x
    # SVM decision scores are not probabilities. Other models explain predicted-class probability.
    fn=model.decision_function if model_name=="SVM" else model.predict_proba
    explainer=shap.Explainer(fn,fitted["background"],algorithm="permutation",seed=SEED)
    pred=pd.read_csv(out/"predictions.csv",dtype=str)
    pred=pred[(pred.model==model_name)&(pred.representation=="E2")].copy()
    pred["correct"]=pred.true==pred.predicted
    rng=np.random.default_rng(SEED)
    strata=[list(rng.permutation(g.report_id.to_numpy())) for _,g in pred.groupby(["true","correct"],sort=True)]
    selected=[]
    while any(strata) and len(selected)<30:
        for g in strata:
            if g and len(selected)<30: selected.append(g.pop())
    result=[]
    for rid in selected:
        path=data/"evidence"/f"{rid}.json"
        if sha(path)!=meta["evidence_sha256"][rid]: raise ValueError("Evidence changed")
        r=json.loads(path.read_text())
        x=transform(r)
        k=int(model.predict(x)[0])
        t=time.perf_counter()
        sv=explainer(x,max_evals=max(2*len(names)+1,5*(2*len(names)+1)),silent=True)
        elapsed=time.perf_counter()-t
        values=np.asarray(sv.values)
        if values.shape!=(1,len(names),len(fitted["labels"])): raise ValueError(f"Unexpected SHAP shape {values.shape}")
        v=values[0,:,k]
        objects={o["id"]:o for o in r["bundle"].get("objects", [])}
        items=[]
        for j in np.argsort(-np.abs(v),kind="stable")[:5]:
            name=str(names[j])
            value=r["E2"].get(name,0)
            refs=r["feature_refs"].get(name,[])
            evidence=[{"record":objects[s],"passages":r["provenance"].get(s,[])} for s in refs if s in objects]
            items.append({"feature":name,"value":value,"shap":float(v[j]),"direction":"positive" if v[j]>0 else "negative" if v[j]<0 else "zero",
                          "absence_based":value==0,"evidence":evidence if value!=0 else [],
                          "retrieved":bool(evidence) and all(e["passages"] for e in evidence) if value!=0 else None,
                          "manual_correctness":"pending"})
        result.append({"report_id":rid,"predicted":fitted["labels"][k],"true":split["records"][rid]["label"],
                       "output_type":"decision_score" if model_name=="SVM" else "uncalibrated_probability",
                       "explanation_s":elapsed,"features":items})
    (out/"explanations.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    rows=[{"report_id":r["report_id"],**{k:v for k,v in f.items() if k!="evidence"}} for r in result for f in r["features"]]
    pd.DataFrame(rows).to_csv(out/"evidence_audit.csv",index=False)
    present=[f for r in result for f in r["features"] if not f["absence_based"]]
    print({"reports":len(result),"nonzero_features":len(present),"retrieved":sum(bool(f["retrieved"]) for f in present),"manual_correctness":"pending"})
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--data",type=Path,default=Path("data"))
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.data,a.out)
