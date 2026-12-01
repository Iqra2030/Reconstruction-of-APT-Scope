"""Synthetic software checks only; never use these fixtures as research observations."""
import numpy as np
from extract import extract
from train import fit_predict,features,validate_splits,GRIDS

def test_stix_and_provenance():
    r=extract([{"page":1,"text":"ExampleMalware exploits CVE-2020-1234. ExampleMalware uses T1059. ExampleMalware communicates with example.net."}],
              {"T1059":{"name":"Command and Scripting Interpreter","tactics":["execution"]}},
              {"ExampleMalware":"malware"},["ExampleActor"])
    assert r["E1"]["entity:count:malware"]==1
    assert r["E2"]["rel:count:exploits"]==1
    assert r["E2"]["rel:count:uses"]==1
    assert r["E2"]["rel:count:communicates-with"]==1
    assert all(r["E2"][k]==v for k,v in r["E1"].items())
    assert all(r["provenance"][i] for ids in r["feature_refs"].values() for i in ids)
    assert not any(o["type"] in {"intrusion-set","threat-actor"} for o in r["bundle"]["objects"])
    assert not any("ExampleMalware" in k for k in features(r,"E4"))

def test_negation_no_relation():
    r=extract([{"page":1,"text":"ExampleMalware might exploit CVE-2020-1234."}],{},{"ExampleMalware":"malware"},[])
    assert r["E2"]["rel:count:exploits"]==0

def test_unseen_features():
    rows={str(i):{"E1":{"entity:count:tool":float(i%3),"entity:presence:tool:"+str(i):1},
                  "E2":{"entity:count:tool":float(i%3),"entity:presence:tool:"+str(i):1,"rel:count:uses":float(i%3)}} for i in range(12)}
    y={str(i):i%3 for i in range(12)}
    train=[str(i) for i in range(9)]
    valid=[str(i) for i in range(9,12)]
    for model,params in [("LR",{"C":1}),("SVM",{"C":1,"kernel":"linear"}),("RF",{"n_estimators":5}),("XGBoost",{"n_estimators":5,"max_depth":2})]:
        pred,bundle,_=fit_predict(model,params,"E2",rows,y,train,valid)
        assert len(pred)==3
        assert "entity:presence:tool:9" not in bundle["vectorizer"].vocabulary_
