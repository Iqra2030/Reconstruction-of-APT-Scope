"""Initial conservative report-local extractor. Requires pilot review before scored use."""
import argparse
import hashlib
import ipaddress
import json
import re
from pathlib import Path
import networkx as nx
import stix2
from acquire import read_csv

PATTERNS={
    "attack-pattern":r"\bT\d{4}(?:\.\d{3})?\b",
    "vulnerability":r"\bCVE-\d{4}-\d{4,}\b",
    "ipv4-addr":r"\b(?:\d{1,3}\.){3}\d{1,3}\b",
    "ipv6-addr":r"(?<![\w:])(?:[0-9a-fA-F]{0,4}:){2,7}[0-9a-fA-F]{0,4}(?![\w:])",
    "file":r"\b(?:[a-fA-F0-9]{64}|[a-fA-F0-9]{40}|[a-fA-F0-9]{32})\b",
    "domain-name":r"\b(?:[a-z0-9](?:[a-z0-9-]{0,62})\.)+(?:com|net|org|io|ru|cn|info|xyz|co|gov|edu|biz|top)\b",
}
NEGATION=re.compile(r"\b(?:not|never|may|might|could|possibly|suspected|potentially|hypothetical|unrelated)\b",re.I)
ILLUSTRATIVE=re.compile(r"\b(?:for example|example of|example (?:domain|address|indicator|value)|e\.g\.)\b",re.I)
ATTRIBUTION=re.compile(r"\b(?:attribut\w*|threat actor|actor group|responsible for|linked to the group)\b",re.I)
RULES=[
    ("malware", "uses", "attack-pattern", r"\s+(?:uses?|used|implements?|implemented)\s+"),
    ("tool", "uses", "attack-pattern", r"\s+(?:uses?|used|implements?|implemented)\s+"),
    ("malware", "exploits", "vulnerability", r"\s+exploit(?:s|ed)?\s+"),
    ("tool", "exploits", "vulnerability", r"\s+exploit(?:s|ed)?\s+"),
    ("malware", "communicates-with", "domain-name", r"\s+(?:communicates? with|connected to|connects? to)\s+"),
    ("malware", "communicates-with", "ipv4-addr", r"\s+(?:communicates? with|connected to|connects? to)\s+"),
]

def extract(pages, techniques, software, aliases):
    nodes,edges,provenance={},{},{}
    graph=nx.Graph()
    mask=re.compile(r"(?<!\w)(?:"+"|".join(re.escape(a) for a in sorted(aliases,key=len,reverse=True))+r")(?!\w)",re.I) if aliases else None
    def add(key,obj,record):
        if key not in nodes:
            nodes[key]=obj
            graph.add_node(obj.id)
        provenance.setdefault(nodes[key].id,[]).append(record)
        return nodes[key].id
    for page in pages:
        # Preserve original page and offsets; do not split at dots inside technical identifiers.
        for m in re.finditer(r".+?(?:[.!?](?=\s+[A-Z]|\s*$)|$)",page["text"].replace("\n"," "),re.M):
            raw=m.group()
            if ATTRIBUTION.search(raw) or NEGATION.search(raw) or ILLUSTRATIVE.search(raw): continue
            if re.match(r"\s*(?:references|bibliography)\s*$",raw,re.I): break
            text=mask.sub(lambda x:" "*len(x.group()),raw) if mask else raw
            mentions=[]
            for kind,pattern in PATTERNS.items():
                for hit in re.finditer(pattern,text,re.I):
                    value=hit.group()
                    if kind=="attack-pattern":
                        value=value.upper()
                        if value not in techniques: continue
                        obj=stix2.AttackPattern(name=techniques[value]["name"],external_references=[{"source_name":"mitre-attack","external_id":value}])
                    elif kind=="vulnerability":
                        value=value.upper()
                        obj=stix2.Vulnerability(name=value,external_references=[{"source_name":"cve","external_id":value}])
                    elif kind in {"ipv4-addr","ipv6-addr"}:
                        try:
                            ip=ipaddress.ip_address(value)
                            if ip.version != (4 if kind=="ipv4-addr" else 6): continue
                            value=str(ip)
                        except ValueError: continue
                        obj=(stix2.IPv4Address if ip.version==4 else stix2.IPv6Address)(value=value)
                    elif kind=="domain-name":
                        value=value.lower()
                        obj=stix2.DomainName(value=value)
                    else:
                        value=value.lower()
                        obj=stix2.File(hashes={{32:"MD5",40:"SHA-1",64:"SHA-256"}[len(value)]:value})
                    record={"page":page["page"],"start":m.start()+hit.start(),"end":m.start()+hit.end(),"passage":raw,"value":value}
                    sid=add((kind,value),obj,record)
                    mentions.append((hit.start(),hit.end(),kind,value,sid))
            for name,kind in software.items():
                if kind not in {"malware","tool"}: raise ValueError("Invalid software type")
                for hit in re.finditer(r"(?<!\w)"+re.escape(name)+r"(?!\w)",text,re.I):
                    obj=stix2.Malware(name=name,is_family=True) if kind=="malware" else stix2.Tool(name=name)
                    sid=add((kind,name),obj,{"page":page["page"],"start":m.start()+hit.start(),"end":m.start()+hit.end(),"passage":raw,"value":name})
                    mentions.append((hit.start(),hit.end(),kind,name,sid))
            for left in mentions:
                for right in mentions:
                    if left[1]>right[0]: continue
                    for src,rel,dst,pattern in RULES:
                        if (left[2],right[2])!=(src,dst) or not re.fullmatch(pattern,text[left[1]:right[0]],re.I): continue
                        key=(left[4],rel,right[4])
                        if key not in edges:
                            edges[key]=stix2.Relationship(source_ref=left[4],relationship_type=rel,target_ref=right[4])
                            graph.add_edge(left[4],right[4])
                        provenance.setdefault(edges[key].id,[]).append({"page":page["page"],"start":m.start()+left[0],"end":m.start()+right[1],"passage":raw})
    objects=list(nodes.values())+list(edges.values())
    bundle=json.loads(stix2.Bundle(objects=objects).serialize())
    # Strict parse and check all relationship endpoints are report-local.
    # Empty STIX 2.1 bundles omit the optional objects property.
    # Do not run auto-detection on an empty bundle (stix2 3.0.2 bug).
    parsed_objects=stix2.parse(bundle,allow_custom=False,version="2.1").objects if objects else []
    ids={o.id for o in parsed_objects}
    for o in parsed_objects:
        if o.type=="relationship" and not {o.source_ref,o.target_ref}<=ids: raise ValueError("Dangling edge")
    e1,e2,links={},{},{}
    def feat(name,value,refs):
        e1[name]=value
        links[name]=sorted(set(refs))
    for kind in PATTERNS.keys()|{"malware","tool"}:
        records=[(v,o.id) for (k,v),o in nodes.items() if k==kind]
        feat("entity:count:"+kind,len(records),[i for v,i in records])
        if kind in {"attack-pattern","malware","tool"}:
            for value,sid in records: feat("entity:presence:"+kind+":"+value,1,[sid])
        if kind=="attack-pattern":
            tactics={}
            for value,sid in records:
                for tactic in techniques[value]["tactics"]: tactics.setdefault(tactic,[]).append(sid)
            for tactic,refs in tactics.items(): feat("entity:tactic:"+tactic,1,refs)
            feat("entity:tactic_count",len(tactics),[i for refs in tactics.values() for i in refs])
    feat("entity:vulnerability_present",int(any(k=="vulnerability" for k,v in nodes)),[o.id for (k,v),o in nodes.items() if k=="vulnerability"])
    e2.update(e1)
    def relfeat(name,value,refs):
        e2[name]=value
        links[name]=sorted(set(refs))
    edge_ids=[o.id for o in edges.values()]
    for rel in sorted({r[1] for r in RULES}):
        refs=[o.id for o in edges.values() if o.relationship_type==rel]
        relfeat("rel:count:"+rel,len(refs),refs)
    relfeat("rel:mean_degree",2*graph.number_of_edges()/len(graph) if len(graph) else 0,edge_ids+list(graph.nodes))
    relfeat("rel:components",nx.number_connected_components(graph),edge_ids+list(graph.nodes))
    return {"bundle":bundle,"E1":e1,"E2":e2,"feature_refs":links,"provenance":provenance}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--data",type=Path,default=Path("data"))
    p.add_argument("--rules",type=Path,required=True)
    p.add_argument("--pilot",action="store_true")
    a=p.parse_args()
    split=json.loads((a.data/"splits.json").read_text())
    if hashlib.sha256((a.data/"manifest.csv").read_bytes()).hexdigest()!=split["manifest_sha256"]: raise ValueError("Manifest changed after freeze")
    rules=json.loads(a.rules.read_text())
    if not a.pilot and not rules.get("pilot_review_complete"): raise ValueError("Complete and document pilot review before scored extraction")
    aliases=rules["actor_aliases"]
    if not set(split["labels"])<=set(aliases): raise ValueError("Include all selected actor names in mask vocabulary")
    techniques=json.loads((a.data/"techniques.json").read_text())
    ids=set(split["pilot"] if a.pilot else split["development"]+split["test"])
    out=a.data/("pilot_evidence" if a.pilot else "evidence")
    out.mkdir(exist_ok=True)
    for row in read_csv(a.data/"manifest.csv"):
        rid=row["report_id"]
        if rid not in ids: continue
        pages=json.loads((a.data/row["text_path"]).read_text())
        # Remove explicitly verified attribution passage before extracting other evidence.
        for page in pages:
            if page["page"]==int(row["attribution_page"]):
                pattern=r"\s+".join(re.escape(w) for w in row["attribution_passage"].split())
                page["text"]=re.sub(pattern,lambda m:" "*len(m.group()),page["text"],flags=re.I)
        result=extract(pages,techniques,rules["software"],aliases)
        result["rules_sha256"]=hashlib.sha256(a.rules.read_bytes()).hexdigest()
        result["report_id"]=rid
        (out/f"{rid}.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print("Extracted",len(ids),"report-local graphs")

if __name__=="__main__": main()
