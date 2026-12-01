"""Matched E0–E4 report-level experiments. Never train from unreviewed filename labels."""
import argparse
import hashlib
import json
import platform
import sys
import time
from pathlib import Path
from importlib.metadata import version
import numpy as np
import pandas as pd
import joblib
from sklearn.feature_extraction import DictVectorizer
from sklearn.preprocessing import StandardScaler
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.svm import SVC
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (f1_score, accuracy_score, balanced_accuracy_score,
                             classification_report, confusion_matrix)
from sklearn.model_selection import ParameterGrid
from sklearn.utils.class_weight import compute_sample_weight
from xgboost import XGBClassifier

SEED=42
GRIDS={
    "LR": {"C":[.1,1,10]},
    "SVM":{"C":[.1,1,10],"kernel":["linear","rbf"]},
    "RF":{"n_estimators":[100,300],"max_depth":[10,20,None],"min_samples_leaf":[1,2]},
    "XGBoost":{"n_estimators":[100,300],"max_depth":[3,5,7],"learning_rate":[.05,.1]},
}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def family(k):
    if k.startswith("rel:"): return "relational"
    if "attack-pattern" in k or k.startswith("entity:tactic"): return "behavioural"
    if k.startswith(("entity:count:malware","entity:count:tool","entity:presence:malware:","entity:presence:tool:")): return "software"
    if "vulnerability" in k: return "vulnerability"
    return "infrastructure"

def features(record, representation):
    if representation=="E1": return record["E1"]
    if representation=="E2": return record["E2"]
    if representation=="E4":
        # Current relation features are identity-free typed counts and graph topology.
        return {k:v for k,v in record["E2"].items() if not k.startswith(("entity:presence:malware:","entity:presence:tool:"))}
    if representation.startswith("E3-"):
        omitted=representation[3:]
        return {k:v for k,v in record["E2"].items() if family(k)!=omitted}
    raise ValueError(representation)

def make_model(name,p):
    if name=="LR": return LogisticRegression(max_iter=5000,class_weight="balanced",random_state=SEED,**p)
    if name=="SVM": return SVC(class_weight="balanced",gamma="scale",decision_function_shape="ovr",random_state=SEED,**p)
    if name=="RF": return RandomForestClassifier(class_weight="balanced",random_state=SEED,n_jobs=1,**p)
    if name=="XGBoost": return XGBClassifier(objective="multi:softprob",eval_metric="mlogloss",random_state=SEED,n_jobs=1,**p)
    if name=="E0": return DummyClassifier(strategy="most_frequent")
    raise ValueError(name)

def fit_predict(name,params,rep,records,y,train,valid):
    t=time.perf_counter()
    vector=DictVectorizer(sparse=False)
    x=vector.fit_transform([features(records[i],rep) for i in train])
    xv=vector.transform([features(records[i],rep) for i in valid])
    # Unseen validation identities are ignored, rather than extending the vocabulary.
    scaler=StandardScaler() if name in {"LR","SVM"} else None
    if scaler is not None:
        x=scaler.fit_transform(x)
        xv=scaler.transform(xv)
    prep=time.perf_counter()-t
    model=make_model(name,params)
    yt=np.array([y[i] for i in train])
    kw={"sample_weight":compute_sample_weight("balanced",yt)} if name=="XGBoost" else {}
    t=time.perf_counter()
    model.fit(x,yt,**kw)
    fit_s=time.perf_counter()-t
    t=time.perf_counter()
    prediction=model.predict(xv).astype(int)
    batch_s=time.perf_counter()-t
    individual=[]
    for row in xv:
        t=time.perf_counter()
        model.predict(row.reshape(1,-1))
        individual.append(time.perf_counter()-t)
    return prediction, {"vectorizer":vector,"scaler":scaler,"model":model,"representation":rep,
                        "background":x[np.random.default_rng(SEED).choice(len(x),min(20,len(x)),replace=False)]}, {
                        "preprocessing_s":prep,"training_s":fit_s,"prediction_batch_s":batch_s,
                        "prediction_median_s":float(np.median(individual))}

def metrics(truth,pred,labels):
    idx=list(range(len(labels)))
    return {"macro_f1":float(f1_score(truth,pred,labels=idx,average="macro",zero_division=0)),
            "accuracy":float(accuracy_score(truth,pred)),
            "balanced_accuracy":float(balanced_accuracy_score(truth,pred)),
            "per_group":classification_report(truth,pred,labels=idx,target_names=labels,output_dict=True,zero_division=0),
            "confusion_matrix":confusion_matrix(truth,pred,labels=idx).tolist()}

def validate_splits(split):
    records=split["records"]
    dev,test,pilot=(set(split[k]) for k in ("development","test","pilot"))
    campaigns=lambda ids:{records[i]["campaign"] for i in ids}
    if dev&test or dev&pilot or test&pilot or campaigns(dev)&campaigns(test) or campaigns(dev)&campaigns(pilot) or campaigns(test)&campaigns(pilot):
        raise ValueError("Partition overlap")
    seen=set()
    for fold in split["folds"]:
        t,v=set(fold["train"]),set(fold["validation"])
        if t&v or t|v!=dev or campaigns(t)&campaigns(v) or seen&v:
            raise ValueError("Fold leakage or invalid coverage")
        if {records[i]["label"] for i in t}!=set(split["labels"]) or {records[i]["label"] for i in v}!=set(split["labels"]):
            raise ValueError("Missing class in fold")
        seen|=v
    if seen!=dev or len(split["folds"])!=3: raise ValueError("Invalid three-fold allocation")

def run(data,out,quick=False):
    split=json.loads((data/"splits.json").read_text(encoding="utf-8"))
    validate_splits(split)
    if sha(data/"manifest.csv")!=split["manifest_sha256"]: raise ValueError("Manifest changed")
    ids=split["development"]+split["test"]
    records={i:json.loads((data/"evidence"/f"{i}.json").read_text(encoding="utf-8")) for i in ids}
    for i,r in records.items():
        if r["report_id"]!=i or any(r["E2"].get(k)!=v for k,v in r["E1"].items()) or any(not k.startswith("rel:") for k in set(r["E2"])-set(r["E1"])):
            raise ValueError("E1/E2 mismatch")
    rules={r["rules_sha256"] for r in records.values()}
    if len(rules)!=1: raise ValueError("Extraction rules changed")
    labels=split["labels"]
    y={i:labels.index(split["records"][i]["label"]) for i in ids}
    out.mkdir(parents=True,exist_ok=False)
    cv,holdout,predictions,selected=[],[],[],{}
    def evaluate_cv(name,p,rep,stage):
        scores=[]
        for f,fold in enumerate(split["folds"]):
            train,valid=fold["train"],fold["validation"]
            pred,_,timing=fit_predict(name,p,rep,records,y,train,valid)
            m=metrics([y[i] for i in valid],pred,labels)
            scores.append(m["macro_f1"])
            cv.append(dict(model=name,representation=rep,params=json.dumps(p,sort_keys=True),stage=stage,fold=f,**m,**timing))
        return float(np.mean(scores))
    def final(name,p,rep):
        if not split["test"]: return
        pred,bundle,timing=fit_predict(name,p,rep,records,y,split["development"],split["test"])
        m=metrics([y[i] for i in split["test"]],pred,labels)
        holdout.append(dict(model=name,representation=rep,params=p,**m,**timing))
        for i,pr in zip(split["test"],pred):
            predictions.append(dict(report_id=i,campaign=split["records"][i]["campaign"],true=labels[y[i]],predicted=labels[pr],model=name,representation=rep))
        if rep in {"E1","E2"}:
            bundle.update(labels=labels,params=p,rules_sha256=next(iter(rules)))
            joblib.dump(bundle,out/f"{name}_{rep}.joblib")
    evaluate_cv("E0",{},"E1","majority")
    final("E0",{},"E1")
    e2scores={}
    for name,grid in GRIDS.items():
        candidates=list(ParameterGrid(grid))
        if quick: candidates=candidates[:1]
        # Fixed deterministic tie breaker: first setting in declared grid.
        scored=[(evaluate_cv(name,p,"E1","E1_selection"),p) for p in candidates]
        best=max(range(len(scored)),key=lambda i:(round(scored[i][0],6),-i))
        score,p=scored[best]
        selected[name]=p
        e2scores[name]=evaluate_cv(name,p,"E2","matched_E2")
        final(name,p,"E1")
        final(name,p,"E2")
    # Select the ablation/explanation model on development scores only.
    winner=max(e2scores,key=e2scores.get)
    for rep in ["E3-behavioural","E3-software","E3-relational","E3-infrastructure","E3-vulnerability","E4"]:
        evaluate_cv(winner,selected[winner],rep,"prespecified_ablation")
        final(winner,selected[winner],rep)
    pd.DataFrame(cv).to_csv(out/"development_folds.csv",index=False)
    (out/"holdout_metrics.json").write_text(json.dumps(holdout,indent=2),encoding="utf-8")
    pd.DataFrame(predictions).to_csv(out/"predictions.csv",index=False)
    comparison=[]
    for name in GRIDS:
        if split["test"]:
            a,b=[next(r for r in holdout if r["model"]==name and r["representation"]==rep) for rep in ("E1","E2")]
            e1,e2=a["macro_f1"],b["macro_f1"]
        else:
            e1=float(np.mean([r["macro_f1"] for r in cv if r["model"]==name and r["stage"]=="E1_selection" and r["params"]==json.dumps(selected[name],sort_keys=True)]))
            e2=e2scores[name]
        comparison.append({"model":name,"E1_macro_f1":e1,"E2_macro_f1":e2,"delta_macro_f1":e2-e1,
                           "evaluation":"heldout" if split["test"] else "development_only_tuned"})
    pd.DataFrame(comparison).to_csv(out/"comparison.csv",index=False)
    meta={"seed":SEED,"quick_smoke_only":quick,"has_holdout":split["holdout"],
          "labels":labels,"selected":selected,"explanation_model":winner,
          "split_sha256":sha(data/"splits.json"),"rules_sha256":next(iter(rules)),
          "evidence_sha256":{i:sha(data/"evidence"/f"{i}.json") for i in ids},
          "python":sys.version,"platform":platform.platform(),
          "dependencies":{p:version(p) for p in ("numpy","pandas","scikit-learn","xgboost","shap","stix2","networkx")},
          "omissions":["optional infrastructure reuse","independently tuned E2"],
          "warning":"Development-only scores are tuning estimates, not independent test performance." if not split["test"] else "Publisher-label classification, not proof of actor identity."}
    (out/"run.json").write_text(json.dumps(meta,indent=2),encoding="utf-8")
    print(pd.DataFrame(comparison).to_string(index=False))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--data",type=Path,default=Path("data"))
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--quick",action="store_true",help="Smoke only: one candidate per model; not paper results")
    a=p.parse_args()
    run(a.data,a.out,a.quick)
