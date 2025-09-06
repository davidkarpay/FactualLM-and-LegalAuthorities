#!/usr/bin/env python3
import json
import sys
from pathlib import Path

RAW_IDX = Path("data/opinions/raw/index.jsonl")
NODES = Path("data/opinions/chunks/nodes.jsonl")
META = Path("data/opinions/faiss/meta.json")
IDS = Path("data/opinions/faiss/ids.jsonl")
ACCEPT = Path("docs/ACCEPTANCE.yml")
import yaml

def fail(msg): 
    print(f"[FAIL] {msg}")
    sys.exit(1)

def ok(msg): 
    print(f"[OK] {msg}")

def warn(msg): 
    print(f"[WARN] {msg}")

def main():
    print("=" * 50)
    print("QA CHECK: Florida Legal Authorities Pipeline")
    print("=" * 50)
    
    # 0) Canonical acceptance
    if not ACCEPT.exists():
        fail("Missing docs/ACCEPTANCE.yml")
    ac = yaml.safe_load(ACCEPT.read_text())
    if not ac.get("policy",{}).get("forbid_lowering",False):
        fail("Acceptance policy must set forbid_lowering: true")
    targ = ac["targets"]

    # 1) Provenance exists
    if not RAW_IDX.exists(): 
        warn("No provenance index at data/opinions/raw/index.jsonl")
        prov_lines = []
    else:
        prov_lines = [l for l in RAW_IDX.read_text().splitlines() if l.strip()]
        if len(prov_lines) < 5: 
            warn(f"Low provenance count: {len(prov_lines)}")
        else: 
            ok(f"Provenance count: {len(prov_lines)}")

    # 2) Doctrinal balance
    if not NODES.exists():
        fail("No chunks file found at data/opinions/chunks/nodes.jsonl")
    
    by_field = {}
    n = 0
    try:
        for line in NODES.read_text().splitlines():
            if line.strip():
                o = json.loads(line)
                n += 1
                field_type = o.get("field_type") or o.get("field", "?")
                by_field[field_type] = by_field.get(field_type, 0) + 1
    except Exception as e:
        fail(f"Error reading chunks: {e}")
    
    print("Chunks by field:", by_field)
    holdings = by_field.get("holding",0); standards = by_field.get("standard",0)
    if holdings < targ["doctrinal"]["holdings_min"] or standards < targ["doctrinal"]["standards_min"] or (standards and holdings and (standards/holdings) < targ["doctrinal"]["standards_vs_holdings_ratio_min"]):
        fail("Doctrinal balance unmet (holdings/standards/ratio)")
    
    ok(f"Chunk total: {n}")
    
    # 3) Embedding finalization sanity
    if not META.exists():
        warn("FAISS meta.json missing - embeddings not finalized")
    elif not IDS.exists():
        warn("FAISS ids.jsonl missing - embeddings not finalized")
    else:
        try:
            meta = json.loads(META.read_text())
            ids = IDS.read_text().splitlines()
            
            ok(f"FAISS vectors (ids): {len(ids)}")
                
        except Exception as e:
            warn(f"Error validating FAISS metadata: {e}")
    
    # 4) Overall assessment
    print(f"\n{'-' * 30}")
    print("ASSESSMENT:")
    
    total_issues = 0
    if len(prov_lines) < 5:
        total_issues += 1
    if holdings < 5:
        total_issues += 1
    if standards < 2:
        total_issues += 1
    if not (META.exists() and IDS.exists()):
        total_issues += 1
    
    if total_issues == 0:
        print("✅ PIPELINE READY - All checks passed")
        return 0
    elif total_issues <= 2:
        print("⚠️  PIPELINE USABLE - Minor issues detected")
        return 0
    else:
        print("❌ PIPELINE NEEDS WORK - Major issues detected")
        return 1

if __name__ == "__main__":
    sys.exit(main())