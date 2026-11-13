"""Turn build_data.py's output into ONE summary-only file for the public website.

    python make_public_data.py out public/data.json

No order, unit, PO or item numbers, no item descriptions and no single-line costs
leave this script: every row is a group of lines with a count (n) and totals.
"""
import json
import os
import sys
from collections import defaultdict
from datetime import datetime

GROUPS = {
    # tracker: (dimensions to keep, numeric fields to total)
    "owo": (["month", "cause", "dept", "manager", "work_centre"], []),
    "oviss": (["month", "cause", "error_type", "zone", "issue_type", "area"], ["cost"]),
    "ovcom": (["month", "zone", "area"], []),
    "ri": (["month", "cause", "sap_related", "gl_cat"], ["value"]),
    "opo": (["cause", "buyer", "brand", "category"], []),
}


def load(folder, name):
    with open(os.path.join(folder, f"{name}.json"), encoding="utf-8") as f:
        return json.load(f)["rows"]


def group(rows, dims, sums):
    acc = defaultdict(lambda: {"n": 0, **{s: 0.0 for s in sums}})
    for r in rows:
        k = tuple(r.get(d) for d in dims)
        a = acc[k]
        a["n"] += 1
        for s in sums:
            a[s] += float(r.get(s) or 0)
    out = []
    for i, (k, a) in enumerate(sorted(acc.items(), key=lambda x: -x[1]["n"])):
        row = {"id": i + 1, **dict(zip(dims, k)), "n": a["n"]}
        for s in sums:
            row[s] = round(a[s])
        out.append(row)
    return out


def main(src, dest):
    data = {}
    for name, (dims, sums) in GROUPS.items():
        data[name] = group(load(src, name), dims, sums)
    # Already grouped by build_data.py
    data["pni"] = [{k: v for k, v in r.items() if k != "lines"} | {"n": r["lines"]} for r in load(src, "pni")]
    data["owo_age"] = load(src, "owo_age")
    # Issue failure rate: units per month and brand, with totals
    acc = defaultdict(lambda: {"n": 0, "parts_to_issue": 0, "not_issued": 0})
    for r in load(src, "iini"):
        a = acc[(r["month"], r["brand"])]
        a["n"] += 1
        a["parts_to_issue"] += int(r["parts_to_issue"])
        a["not_issued"] += int(r["not_issued"])
    data["iini"] = [{"id": i + 1, "month": k[0], "brand": k[1], **a}
                    for i, (k, a) in enumerate(sorted(acc.items()))]
    data["_built"] = datetime.now().strftime("%d %b %Y")
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
    for k, v in data.items():
        if isinstance(v, list):
            print(f"{k}: {len(v)} groups, fields {sorted(v[0].keys()) if v else []}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
