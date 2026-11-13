"""Variance Issue Tracker - refresh script.

Reads the Variance Accounting Issue tracking workbook and writes one JSON
file per section of the website ({rows, meta}). Run it again on a newer copy
of the workbook to refresh the site:

    python build_data.py "Variance_Accounting_Issue_tracking.xlsx" out_folder

It only reads the workbook. It counts lines from the detail tabs (OpenWO,
OpenWO2+, OvIss, OvCom, PNI-GU, IINI-SN, RI, OPOGU) and groups them by the
month of their complete date, so the site's numbers can be traced back to rows.
"""
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime

import openpyxl

# Work centre names by Op Seq, from the Data 2 tab (Work Center Resp / Op Seq).
OP_SEQ_AREA = {
    10: "Brobo Saw", 20: "Pack Saw", 30: "Auto Saws", 40: "Tube Laser", 50: "Elumatic",
    60: "Router", 70: "Guillotine", 80: "Laser", 90: "Plasma", 100: "Pipe Bender",
    120: "Drills", 130: "Hydroram", 140: "Press", 150: "Machine Shop", 160: "Roller",
    180: "Hand Bender", 200: "Main Weld", 210: "Capping", 220: "Straighten", 230: "Join",
    240: "Coamings", 270: "Robot Welding", 280: "Fab Shop", 300: "Front Frames",
    310: "Rear Frames", 320: "Bumpers", 340: "Doors", 400: "Basing",
    440: "Assembly Inspection", 480: "Grit Blast", 500: "Axle Build", 530: "Paint",
    560: "Component Paint Booth", 580: "Small Parts", 590: "Guard Bay", 600: "Roof Build",
    610: "Plumbing", 620: "Finish Line", 630: "Large Item Finish Line", 780: "Pre Fab",
    790: "Floor to Rail", 800: "Basing", 810: "Tailgate", 820: "Pre Fab", 830: "Tub Wash",
    840: "Side Wall", 850: "Tub Fit", 860: "Tarp Fit", 960: "Rework Fab",
    990: "Final Inspection", 999: "Outside Operations",
}
# Work centres the G-Data tab groups as "Gantry".
GANTRY = {"Brobo Saw", "Pack Saw", "Tube Laser", "Laser", "Plasma", "Pipe Bender",
          "Drills", "Press", "Machine Shop", "Hand Bender"}
# Department responsible for each Open WO cause, from the Data 1 tab.
OWO_DEPT = {
    "Made without actioning WO": "Production", "Work Order not closed": "Production",
    "Plated Items": "Warehouse", "Rework not completed": "Production",
    "Late WO to send to Dealership": "Warehouse", "Engineering Order": "Engineering",
    "Raised in error": "Variable", "Pre Delivery Work Order": "Production",
    "Planning Item Not Closed": "Scheduling",
}
# Error type for each over-issue cause, from the Data 2 tab.
OVISS_TYPE = {
    "Over/Double Issuing": "User error", "SAP Interface Issue": "System error",
    "Due to Over Completion": "User error", "JDE Rounding Variance": "System",
    "Item Data Not Matching Process": "Data error",
}


def month(v):
    if isinstance(v, (datetime, date)):
        return f"{v.year:04d}-{v.month:02d}"
    return None


def text(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def num(v):
    try:
        f = float(v)
        return round(f, 4)
    except (TypeError, ValueError):
        return 0


def area_for(op_seq):
    try:
        return OP_SEQ_AREA.get(int(float(op_seq)), "Other")
    except (TypeError, ValueError):
        return "Unknown"


def rows_of(ws, header_row, max_col):
    """Yield data rows after header_row, stopping after a long run of blank rows."""
    blank = 0
    for i, r in enumerate(ws.iter_rows(values_only=True, max_col=max_col)):
        if i < header_row:
            continue
        if not any(v not in (None, "") for v in r[:8]):
            blank += 1
            if blank > 200:
                return
            continue
        blank = 0
        yield r


def build(path):
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    out = {}

    # Open work orders on green units (OpenWO tab, header row 1)
    owo = []
    for r in rows_of(wb["OpenWO"], 1, 13):
        cause = text(r[11]) or "No cause yet"
        owo.append({
            "id": len(owo) + 1, "month": month(r[8]), "manager": text(r[1]) or "Unassigned",
            "work_centre": text(r[7]), "cause": cause, "dept": OWO_DEPT.get(cause, "TBD"),
            "unit": text(r[2]), "order": text(r[3]), "item": text(r[5]),
            "item_desc": text(r[6]), "wo_status": text(r[9]),
        })
    out["owo"] = owo

    # How long work orders stay open after the unit is green (OpenWO2+, header row 3)
    lines, orders = Counter(), defaultdict(set)
    for r in rows_of(wb["OpenWO2+"], 3, 12):
        try:
            age = int(r[9])
        except (TypeError, ValueError):
            continue
        lines[age] += 1
        orders[age].add(text(r[2]))
    out["owo_age"] = [{"age_days": a, "lines": lines[a], "orders": len(orders[a])}
                      for a in sorted(lines)]

    # Over issued items (OvIss tab)
    oviss = []
    for r in rows_of(wb["OvIss"], 1, 23):
        cause = text(r[20]) or "No cause yet"
        area = area_for(r[18])
        oviss.append({
            "id": len(oviss) + 1, "month": month(r[16]), "cause": cause,
            "error_type": OVISS_TYPE.get(cause, "Other"), "area": area,
            "zone": "Gantry" if area in GANTRY else "Other areas",
            "issue_type": {"I": "I (manual)", "U": "U (backflush)"}.get(text(r[8]), text(r[8]) or "Other"),
            "location": text(r[6]), "order": text(r[2]), "item": text(r[0]),
            "component": text(r[4]), "component_desc": text(r[5]),
            "qty_over": num(r[12]), "cost": round(num(r[14]), 2),
        })
    out["oviss"] = oviss

    # Over completions (OvCom tab)
    ovcom = []
    for r in rows_of(wb["OvCom"], 1, 16):
        area = area_for(r[10])
        ovcom.append({
            "id": len(ovcom) + 1, "month": month(r[2]), "area": area,
            "zone": "Gantry" if area in GANTRY else "Other areas",
            "order": text(r[3]), "item": text(r[4]), "item_desc": text(r[5]),
            "unit": text(r[6]), "qty_ordered": num(r[7]), "qty_over": abs(num(r[9])),
        })
    out["ovcom"] = ovcom

    # Parts not issued on green units (PNI-GU tab) - grouped, the tab is too big to send whole
    pni = Counter()
    for r in rows_of(wb["PNI-GU"], 1, 17):
        key = (month(r[16]), text(r[8]) or "Not assigned",
               {"I": "I (manual)", "U": "U (backflush)"}.get(text(r[1]), "Other"),
               text(r[7]) or "Blank")
        pni[key] += 1
    out["pni"] = [{"id": i + 1, "month": k[0], "responsible": k[1], "issue_type": k[2],
                   "stocking_type": k[3], "lines": n}
                  for i, (k, n) in enumerate(sorted(pni.items(), key=lambda x: (x[0][0] or "", -x[1])))]

    # Issued items not issued, by unit (IINI-SN tab, unit table from row 12)
    iini, misses = [], 0
    for row in wb["IINI-SN"].iter_rows(values_only=True, min_row=12, min_col=2, max_col=7):
        r = list(row) + [None] * (6 - len(row))  # columns B:G = Unit #, Brand, Comp Date, Total I, NI I
        if r[0] in (None, "") or not isinstance(r[2], (datetime, date)):
            misses += 1
            if misses > 300:  # the tab is formatted far below the last unit
                break
            continue
        misses = 0
        iini.append({"id": len(iini) + 1, "unit": text(r[0]), "brand": text(r[1]) or "Other",
                     "month": month(r[2]), "parts_to_issue": int(num(r[3])),
                     "not_issued": int(num(r[4]))})
    out["iini"] = iini

    # Remaining inventory (RI tab)
    ri = []
    for r in rows_of(wb["RI"], 1, 23):
        cause = text(r[0]) or "No cause yet"
        ri.append({
            "id": len(ri) + 1, "month": month(r[5]), "cause": cause,
            "sap_related": "SAP related" if "SAP" in cause.upper() else "Not SAP related",
            "gl_cat": text(r[13]), "unit": text(r[7]), "item": text(r[15]),
            "item_desc": text(r[16]), "qty_on_hand": num(r[17]),
            "value": round(num(r[19]), 2),
        })
    out["ri"] = ri

    # Open purchase orders on green units (OPOGU tab)
    opo = []
    for r in rows_of(wb["OPOGU"], 1, 20):
        buyer = re.sub(r"\s*\(.*\)", "", text(r[17])).title() or "Unassigned"
        opo.append({
            "id": len(opo) + 1, "month": month(r[4]), "cause": text(r[18]) or "No cause yet",
            "brand": text(r[2]), "category": text(r[3]), "buyer": buyer,
            "unit": text(r[1]), "po": text(r[6]), "item_desc": text(r[10]),
            "qty_open": num(r[12]),
            "promised": r[14].strftime("%Y-%m-%d") if isinstance(r[14], (datetime, date)) else "",
        })
    out["opo"] = opo
    return out


if __name__ == "__main__":
    src, dest = sys.argv[1], sys.argv[2]
    os.makedirs(dest, exist_ok=True)
    code = open(os.path.abspath(__file__), encoding="utf-8").read()
    data = build(src)
    for name, rows in data.items():
        meta = [{"label": "build_data.py", "value": code, "type": "code", "lang": "python"},
                {"label": "Input", "value": os.path.basename(src)},
                {"label": "Built", "value": datetime.now().strftime("%Y-%m-%d %H:%M")}]
        with open(os.path.join(dest, f"{name}.json"), "w", encoding="utf-8") as f:
            json.dump({"rows": rows, "meta": meta}, f, separators=(",", ":"))
        print(f"{name}: {len(rows)} rows")
