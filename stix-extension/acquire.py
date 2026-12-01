"""Inventory public sources; retrieve only explicitly selected reports."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from collections import Counter
from urllib.parse import quote
import requests
from huggingface_hub import HfApi, hf_hub_download
import fitz

HF = "hackerman700000/apt-cti-reports"
APT = "aptnotes/data"
ATTACK = "mitre-attack/attack-stix-data"
FIELDS = ["report_id","source","revision","path","source_url","publisher","date",
          "candidate_label","title","expected_sha1","local_path","sha256",
          "text_path","status","verified_label","attribution_passage",
          "attribution_page","campaign_id","campaign_rationale","exclusion_reason",
          "publisher_url","alias_source","label_uncertainty","partition"]

def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def get_json(url):
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    return r.json()

def revision(repo, ref):
    return get_json(f"https://api.github.com/repos/{repo}/commits/{ref}")["sha"]

def identifier(source, rev, path):
    return hashlib.sha256(f"{source}|{rev}|{path}".encode()).hexdigest()[:24]

def inventory(root):
    root.mkdir(parents=True, exist_ok=True)
    api = HfApi()
    hf_rev = api.dataset_info(HF).sha
    apt_rev = revision(APT, "master")
    attack_rev = revision(ATTACK, "master")
    rows = []
    for path in api.list_repo_files(HF, repo_type="dataset", revision=hf_rev):
        if not path.startswith("apt_groups/") or not path.lower().endswith(".pdf"):
            continue
        parts = Path(path).stem.split("__", 2)
        label, year, title = parts if len(parts) == 3 else ("", "", Path(path).stem)
        rows.append(dict(report_id=identifier("hf", hf_rev, path), source="hf",
                         revision=hf_rev, path=path, candidate_label=label,
                         date=year, title=title, status="pending",
                         source_url=f"https://huggingface.co/datasets/{HF}/resolve/{hf_rev}/{quote(path)}"))
    index = get_json(f"https://raw.githubusercontent.com/{APT}/{apt_rev}/APTnotes.json")
    for item in index:
        path = item["Filename"]
        rows.append(dict(report_id=identifier("aptnotes", apt_rev, path),
                         source="aptnotes", revision=apt_rev, path=path,
                         source_url=item["Link"], publisher=item.get("Source",""),
                         date=item.get("Date",""), title=item.get("Title",""),
                         expected_sha1=item.get("sha1",""), status="pending"))
    out = root / "manifest.csv"
    if out.exists():
        raise FileExistsError("Manifest exists; use a new data directory to preserve review decisions")
    write_csv(out, rows)
    attack = get_json(f"https://raw.githubusercontent.com/{ATTACK}/{attack_rev}/enterprise-attack/enterprise-attack.json")
    # Keep only technique vocabulary; do not import actor profiles or actor edges.
    techniques = {}
    for obj in attack["objects"]:
        if obj["type"] != "attack-pattern" or obj.get("revoked") or obj.get("x_mitre_deprecated"):
            continue
        for ref in obj.get("external_references", []):
            if ref.get("source_name") == "mitre-attack" and ref.get("external_id"):
                techniques[ref["external_id"]] = {"name":obj["name"],
                    "tactics":[p["phase_name"] for p in obj.get("kill_chain_phases",[]) if p["kill_chain_name"]=="mitre-attack"]}
    (root/"techniques.json").write_text(json.dumps(techniques, indent=2), encoding="utf-8")
    (root/"revisions.json").write_text(json.dumps({"hf":hf_rev,"aptnotes":apt_rev,"attack":attack_rev},indent=2),encoding="utf-8")
    print("Candidate files, not eligible samples:", Counter(r["source"] for r in rows))
    print("HF candidate actor counts:", Counter(r["candidate_label"] for r in rows if r["source"]=="hf").most_common(20))

def retrieve(root, ids):
    rows = read_csv(root/"manifest.csv")
    wanted = set(ids)
    if wanted - {r["report_id"] for r in rows}:
        raise ValueError("Unknown report ID")
    for row in rows:
        if row["report_id"] not in wanted:
            continue
        rid = row["report_id"]
        dest = root/"pdf"/f"{rid}.pdf"
        dest.parent.mkdir(exist_ok=True)
        if not dest.exists():
            if row["source"] == "hf":
                source = hf_hub_download(HF,row["path"],repo_type="dataset",revision=row["revision"])
                dest.write_bytes(Path(source).read_bytes())
            else:
                print(f"APTnotes: obtain original/Box PDF manually and save to {dest}")
                continue
        raw = dest.read_bytes()
        if row["expected_sha1"] and hashlib.sha1(raw).hexdigest().lower()!=row["expected_sha1"].lower():
            raise ValueError(f"{rid}: APTnotes SHA-1 mismatch; review provenance")
        row["sha256"] = hashlib.sha256(raw).hexdigest()
        row["local_path"] = str(dest.relative_to(root))
        pages = []
        with fitz.open(dest) as doc:
            for n, page in enumerate(doc, 1):
                pages.append({"page":n,"text":page.get_text(sort=True)})
        text = root/"text"/f"{rid}.json"
        text.parent.mkdir(exist_ok=True)
        text.write_text(json.dumps(pages,ensure_ascii=False,indent=2),encoding="utf-8")
        row["text_path"] = str(text.relative_to(root))
        write_csv(root/"manifest.csv",rows)
    print("Retrieved selected reports. Review attribution and campaigns manually before inclusion.")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, default=Path("data"))
    sub = p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("inventory")
    d = sub.add_parser("retrieve")
    d.add_argument("ids",nargs="+")
    a=p.parse_args()
    inventory(a.data) if a.cmd=="inventory" else retrieve(a.data,a.ids)
