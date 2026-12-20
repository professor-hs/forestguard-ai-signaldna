"""PDF generation (reportlab) for discovery dossiers and expedition reports."""
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

GREEN = colors.HexColor("#1f4d3a")
ss = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=ss["Heading1"], textColor=GREEN, fontSize=18)
H2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=GREEN, fontSize=12, spaceBefore=8)
BODY = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, leading=12)
WARN = ParagraphStyle("w", parent=BODY, textColor=colors.HexColor("#8a1c1c"), fontSize=9)


def _p(t, s=BODY): return Paragraph(escape(str(t)), s)


def _fmt(v):
    return "n/a" if v is None else (f"{v:.3f}" if isinstance(v, float) else str(v))


def _table(rows, widths=None):
    t = Table([[_p(c) for c in r] for r in rows], colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dfeee6")), ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def dossier_pdf(path: Path, d: dict):
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
    s = [_p(f"Discovery Dossier - {d['1_identifier']}", H1), _p(d["disclaimer"], WARN), Spacer(1, 4),
         _p("ForestGuard AI - SignalDNA | OOTY HACKS 2026", BODY), _p(f"Generated: {d['generated_at']}", BODY)]
    pr = d["priority"]
    s += [_p("Priority", H2), _table([["Component", "Value", "Weight"]] + [[k, _fmt(v), _fmt(pr["weights"][k])] for k, v in pr["components"].items()]
                                    + [["PRIORITY SCORE", _fmt(pr["score"]), ""]]), _p(pr["formula"])]
    cs = d["cluster_stats"]
    s += [_p("Cluster summary", H2), _table([["Observations", "Independent recordings", "Locations", "Avg similarity", "First", "Last"],
          [d["2_observation_count"], cs["distinct_recordings"], cs["n_locations"], _fmt(cs["avg_similarity"]), cs["first_observed"] or "n/a", cs["last_observed"] or "n/a"]])]
    s += [_p("Acoustic fingerprint", H2)]
    s += [_table([["Feature", "Mean", "Std", "n"]] + [[k, _fmt(v["mean"]), _fmt(v["std"]), v["n"]] for k, v in d["5_acoustic_fingerprint"].items()])] if d["5_acoustic_fingerprint"] else [_p("No audio evidence.")]
    s += [_p("Visual fingerprint", H2)]
    s += [_table([["Feature", "Mean", "Std", "n"]] + [[k, _fmt(v["mean"]), _fmt(v["std"]), v["n"]] for k, v in d["6_visual_fingerprint"].items()])] if d["6_visual_fingerprint"] else [_p("No image evidence.")]
    s += [_p("Similarity to known species", H2)]
    ks = d["8_similarity_to_known_species"]
    if ks:
        for m, v in ks.items():
            s.append(_p(f"{m} (tau={_fmt(v['tau'])}, {v['calibration']}): " + ", ".join(f"{n} {_fmt(x)}" for n, x in v["nearest"])))
    else: s.append(_p("Unavailable - no reference library."))
    s += [_p("Environmental context", H2), _p(f"Habitats: {', '.join(d['7_environmental_context']['habitats']) or 'not recorded'}. {d['7_environmental_context']['note']}")]
    s += [_p("Uncertainty", H2)] + [_p("- " + u) for u in d["12_uncertainty"]]
    s += [_p("Missing evidence", H2)] + [_p("- " + u) for u in d["14_missing_evidence"]]
    s += [_p("Recommended scientific investigation", H2)] + [_p("- " + u) for u in d["15_recommended_investigation"]]
    s += [_p("Evidence records", H2), _table([["Obs", "Source", "Licence", "Date", "Lat/Lon", "Demo"]] + [
        [e["observation_id"], e["source"], e["license"], e["observed_at"] or "n/a", f"{e['lat']},{e['lon']}" if e["lat"] is not None else "n/a", "DEMO" if e["is_demo"] else ""]
        for e in d["evidence"][:60]])]
    doc.build(s)


def expedition_pdf(path: Path, rep: dict):
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
    s = [_p(rep["title"], H1), _p(rep["disclaimer"], WARN), _p(f"Generated: {rep['generated_at']}")]
    s += [_p("Totals", H2), _table([["Metric", "Value"]] + [[k, v] for k, v in rep["totals"].items()])]
    s += [_p("Category distribution", H2), _table([["Category", "Count"]] + [[k, v] for k, v in rep["categories"].items()])]
    s += [_p("Discovery clusters (ranked by priority)", H2)]
    s += [_table([["ID", "Size", "Recordings", "Novelty", "Recurrence", "Reliability", "Priority"]] +
                 [[c["code"], c["size"], c["recordings"], _fmt(c["novelty"]), _fmt(c["recurrence"]), _fmt(c["reliability"]), _fmt(c["priority"])] for c in rep["clusters"]])] if rep["clusters"] else [_p("No clusters formed.")]
    s += [_p("Data provenance", H2)] + [_p("- " + x) for x in rep["provenance"]]
    s += [_p("Limitations", H2)] + [_p("- " + x) for x in rep["limitations"]]
    doc.build(s)
