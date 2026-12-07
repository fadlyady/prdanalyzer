#!/usr/bin/env python3
"""
Generate Executive QA Test Execution Report (.docx)
For browser-qa-execution skill.
Produces a clean, professional corporate document matching TIW audit standards
WITHOUT embedding heavy screenshots, but indexing evidence files in dedicated run folders.
"""

import sys
import json
import os
from datetime import datetime
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import nsdecls, qn

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..', 'scripts', 'lib')))
from verdict import compute_verdict, verdict_summary  # modul verdict tunggal (standar status-verdict-evidence §3)


NOT_RUN = "TIDAK DIJALANKAN"

def set_cell_background(cell, hex_color):
    """Set background color of a table cell."""
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    tcPr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    """Set internal cell padding (in twips: 20 twips = 1 pt)."""
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'<w:left w:w="{left}" w:type="dxa"/>'
        f'<w:right w:w="{right}" w:type="dxa"/>'
        f'</w:tcMar>'
    )
    tcPr.append(tcMar)

def add_header(cell, text, hex_bg="00FFFF", font_color="000000"):
    """Format table header cell."""
    set_cell_background(cell, hex_bg)
    set_cell_margins(cell, top=120, bottom=120, left=150, right=150)
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(text)
    run.bold = True
    run.font.name = "Arial"
    run.font.size = Pt(9.5)
    if font_color != "000000":
        r, g, b = int(font_color[:2], 16), int(font_color[2:4], 16), int(font_color[4:], 16)
        run.font.color.rgb = RGBColor(r, g, b)

def create_report(data_json_path, output_docx_path):
    with open(data_json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    doc = Document()

    # Set page margins (0.75 in)
    for section in doc.sections:
        section.top_margin = Inches(0.75)
        section.bottom_margin = Inches(0.75)
        section.left_margin = Inches(0.75)
        section.right_margin = Inches(0.75)

    # 1. Document Title
    title_p = doc.add_paragraph()
    title_p.paragraph_format.space_after = Pt(4)
    title_p.paragraph_format.space_before = Pt(0)
    # Verdict: pakai yang sudah dihitung runner; bila tidak ada, hitung dari status TC (tidak ada default GO/CONDITIONAL)
    all_results = [sc for scs in (data.get("roles") or {}).values() for sc in scs]
    if not data.get("release_recommendation"):
        v = compute_verdict(all_results, data.get("risks"), reviewed=data.get("review_status") == "REVIEWED")
        data["release_recommendation"] = v["verdict"]
        data.setdefault("recommendation_reason", verdict_summary(v))
    review_dir = data.get("evidence_dir")
    reviewed = data.get("review_status") == "REVIEWED" or bool(review_dir and os.path.isfile(os.path.join(review_dir, "review.json")))
    draft_tag = "" if reviewed else "[DRAFT — belum direview] "
    run_title = title_p.add_run(f"{draft_tag}[QA-EXECUTION-REPORT] {data.get('feature_name', 'Feature Test Execution')}")
    run_title.font.name = "Arial"
    run_title.font.size = Pt(18)
    run_title.font.bold = True
    run_title.font.color.rgb = RGBColor(15, 23, 42) # Slate-900

    subtitle_p = doc.add_paragraph()
    subtitle_p.paragraph_format.space_after = Pt(14)
    run_sub = subtitle_p.add_run("Executive Test Execution Report & Evidence Audit Log (Staging Environment)")
    run_sub.font.name = "Arial"
    run_sub.font.size = Pt(11)
    run_sub.font.italic = True
    run_sub.font.color.rgb = RGBColor(100, 116, 139) # Slate-500

    # 2. Metadata Box Table
    meta_table = doc.add_table(rows=6, cols=2)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_table.autofit = False

    meta_rows = [
        ("Feature / Module", data.get("feature_name", "-")),
        ("Target Environment", f"{data.get('environment', 'Staging')} ({data.get('base_url', '-')})"),
        ("Execution Timestamp", data.get("timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S WIB"))),
        ("Test Case Source File", data.get("testcase_file", "-")),
        ("Evidence Directory", data.get("evidence_dir", "-")),
        ("QA Lead / Senior QA", data.get("qa_lead", "Senior QA Engineer (Antigravity Browser Bridge)"))
    ]

    for idx, (label, val) in enumerate(meta_rows):
        row = meta_table.rows[idx]
        cell_lbl, cell_val = row.cells[0], row.cells[1]
        cell_lbl.width = Inches(2.2)
        cell_val.width = Inches(4.8)

        set_cell_background(cell_lbl, "F1F5F9")
        set_cell_margins(cell_lbl, 80, 80, 120, 120)
        p_lbl = cell_lbl.paragraphs[0]
        p_lbl.paragraph_format.space_after = Pt(0)
        r_lbl = p_lbl.add_run(label)
        r_lbl.font.name = "Arial"
        r_lbl.font.size = Pt(9.5)
        r_lbl.font.bold = True

        set_cell_margins(cell_val, 80, 80, 120, 120)
        p_val = cell_val.paragraphs[0]
        p_val.paragraph_format.space_after = Pt(0)
        r_val = p_val.add_run(str(val))
        r_val.font.name = "Arial"
        r_val.font.size = Pt(9.5)

    doc.add_paragraph().paragraph_format.space_after = Pt(8)

    # 3. Executive Scorecard
    sec1 = doc.add_heading(level=1)
    r1 = sec1.add_run("1. Executive Summary & Quality Gates")
    r1.font.name = "Arial"
    r1.font.bold = True
    r1.font.color.rgb = RGBColor(30, 41, 59)

    summary = data.get("summary", {})
    total = summary.get("total", 0)
    passed = summary.get("passed", 0)
    failed = summary.get("failed", 0)
    partial = summary.get("partial", 0)
    skipped = summary.get("skipped", 0)
    # Laporan lama tanpa field ini -> hitung dari daftar TC agar Total = jumlah semua kolom
    all_items = [it for v in (data.get("roles") or {}).values() for it in (v or [])]
    passed_low = summary.get("passed_low")
    if passed_low is None:
        passed_low = sum(1 for it in all_items if str(it.get("status", "")).upper().startswith("PASSED (LOW"))
    blocked = summary.get("blocked")
    if blocked is None:
        blocked = sum(1 for it in all_items if str(it.get("status", "")).upper().startswith("BLOCKED"))
    exploratory = summary.get("exploratory")
    if exploratory is None:
        exploratory = sum(1 for e in (data.get("exploratory_scenarios") or []) if (e.get("verdict") or NOT_RUN) != NOT_RUN)

    pass_rate = round((passed / total * 100), 1) if total > 0 else 0.0

    score_table = doc.add_table(rows=2, cols=8)
    score_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    headers = ["Total Planned", "Passed", "Low Confidence", "Failed", "Partial Test", "Blocked", "Skipped", "Exploratory"]
    bgs = ["E2E8F0", "DCFCE7", "ECFCCB", "FEE2E2", "FEF9C3", "FFEDD5", "F1F5F9", "F3E8FF"]
    fg_colors = ["0F172A", "166534", "3F6212", "991B1B", "854D0E", "9A3412", "475569", "6B21A8"]

    for i, h in enumerate(headers):
        cell = score_table.rows[0].cells[i]
        set_cell_background(cell, bgs[i])
        set_cell_margins(cell, 100, 100, 100, 100)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        r.font.name = "Arial"
        r.font.size = Pt(9)
        r.font.bold = True

    vals = [str(total), str(passed), str(passed_low), str(failed), str(partial), str(blocked), str(skipped), str(exploratory)]
    for i, v in enumerate(vals):
        cell = score_table.rows[1].cells[i]
        set_cell_margins(cell, 120, 120, 100, 100)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(v)
        r.font.name = "Arial"
        r.font.size = Pt(14)
        r.font.bold = True
        c_hex = fg_colors[i]
        r.font.color.rgb = RGBColor(int(c_hex[:2], 16), int(c_hex[2:4], 16), int(c_hex[4:], 16))

    doc.add_paragraph().paragraph_format.space_after = Pt(6)

    # Release Recommendation Box
    rec = data["release_recommendation"]
    rec_color = "166534" if rec == "GO" else ("991B1B" if rec == "NO-GO" else ("475569" if rec == "INSUFFICIENT DATA" else "854D0E"))
    rec_bg = "DCFCE7" if rec == "GO" else ("FEE2E2" if rec == "NO-GO" else ("F1F5F9" if rec == "INSUFFICIENT DATA" else "FEF9C3"))

    rec_table = doc.add_table(rows=1, cols=1)
    rec_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    c_rec = rec_table.rows[0].cells[0]
    set_cell_background(c_rec, rec_bg)
    set_cell_margins(c_rec, 120, 120, 160, 160)
    p_rec = c_rec.paragraphs[0]
    r_rec_lbl = p_rec.add_run(("RELEASE VERDICT (DRAFT): " if not reviewed else "RELEASE VERDICT: "))
    r_rec_lbl.font.name = "Arial"
    r_rec_lbl.font.size = Pt(11)
    r_rec_lbl.font.bold = True

    r_rec_val = p_rec.add_run(f"[{rec}]")
    r_rec_val.font.name = "Arial"
    r_rec_val.font.size = Pt(12)
    r_rec_val.font.bold = True
    r_rec_val.font.color.rgb = RGBColor(int(rec_color[:2], 16), int(rec_color[2:4], 16), int(rec_color[4:], 16))

    p_rec_desc = c_rec.add_paragraph()
    p_rec_desc.paragraph_format.space_after = Pt(0)
    r_desc = p_rec_desc.add_run(f"Pass Rate: {pass_rate}%. {data.get('recommendation_reason', 'Evaluated based on automated UI assertions and exploratory coverage.')}")
    r_desc.font.name = "Arial"
    r_desc.font.size = Pt(9.5)

    doc.add_paragraph().paragraph_format.space_after = Pt(10)

    # 4. Multi-Role RBAC Execution Breakdown
    sec2 = doc.add_heading(level=1)
    r2 = sec2.add_run("2. Multi-Role RBAC Execution Matrix")
    r2.font.name = "Arial"
    r2.font.bold = True

    roles_data = data.get("roles", {})
    if not roles_data:
        doc.add_paragraph("Tidak ada pemisahan multi-role spesifik; pengujian dijalankan dengan role default.")
    else:
        for role_name, scenarios in roles_data.items():
            h_role = doc.add_heading(level=2)
            r_hr = h_role.add_run(f"Role: {role_name.upper()}")
            r_hr.font.name = "Arial"
            r_hr.font.bold = True
            r_hr.font.color.rgb = RGBColor(3, 105, 161) # Sky-700

            # Table for this role
            t_role = doc.add_table(rows=1 + len(scenarios), cols=5)
            t_role.alignment = WD_TABLE_ALIGNMENT.CENTER
            t_headers = ["Test ID", "Scenario / Feature", "UI Action / Step", "Status", "Notes / Flag Reason"]
            t_widths = [Inches(1.2), Inches(1.8), Inches(2.0), Inches(1.0), Inches(1.0)]

            for col_idx, th in enumerate(t_headers):
                cell = t_role.rows[0].cells[col_idx]
                cell.width = t_widths[col_idx]
                add_header(cell, th, hex_bg="0284C7", font_color="FFFFFF") # Ocean blue

            for s_idx, sc in enumerate(scenarios):
                row = t_role.rows[1 + s_idx]
                s_id = sc.get("id", f"TC-{s_idx+1:03d}")
                s_title = sc.get("title", "-")
                s_action = sc.get("action", "-")
                s_status = sc.get("status") or "STATUS TIDAK TERCATAT"
                s_notes = sc.get("notes", "-")

                vals_row = [s_id, s_title, s_action, s_status, s_notes]
                for c_idx, val in enumerate(vals_row):
                    cell = row.cells[c_idx]
                    cell.width = t_widths[c_idx]
                    set_cell_margins(cell, 80, 80, 100, 100)
                    p_c = cell.paragraphs[0]
                    p_c.paragraph_format.space_after = Pt(0)
                    r_c = p_c.add_run(str(val))
                    r_c.font.name = "Arial"
                    r_c.font.size = Pt(8.5)

                    if c_idx == 3: # Status column
                        p_c.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        r_c.font.bold = True
                        if s_status == "PASSED":
                            set_cell_background(cell, "DCFCE7")
                            r_c.font.color.rgb = RGBColor(22, 101, 52)
                        elif s_status.upper().startswith("FAILED"):
                            set_cell_background(cell, "FEE2E2")
                            r_c.font.color.rgb = RGBColor(153, 27, 27)
                        elif "PARTIAL" in s_status.upper():
                            set_cell_background(cell, "FEF9C3")
                            r_c.font.color.rgb = RGBColor(133, 77, 14)
                        elif "BLOCKED" in s_status.upper() or "LOW CONFIDENCE" in s_status.upper():
                            set_cell_background(cell, "FEF9C3")
                            r_c.font.color.rgb = RGBColor(133, 77, 14)
                        elif "SKIP" in s_status.upper() or "NOT IN SCOPE" in s_status.upper():
                            set_cell_background(cell, "F1F5F9")
                            r_c.font.color.rgb = RGBColor(71, 85, 105)

            doc.add_paragraph().paragraph_format.space_after = Pt(8)

    # Kepatuhan plan, persetujuan mutasi, network guard (bila ada) — Gate 4/7
    extra = []
    if data.get("scope_statement"):
        extra.append(("Pernyataan scope", data["scope_statement"]))
    if data.get("run_validity"):
        extra.append(("Validitas run", data["run_validity"] + (" — ada pelanggaran plan/guard; verdict ditahan sampai review" if data["run_validity"] == "INVALID" else "")))
    pc = data.get("plan_conformance")
    if pc:
        extra.append(("Plan terkunci", f"{pc.get('plan')} (sha {pc.get('sha')}) disetujui {pc.get('approved_by')}; mode {pc.get('mode')}, persetujuan {pc.get('granularity')}"))
        extra.append(("Pelanggaran plan", "; ".join(pc.get("violations") or []) or "tidak ada"))
    mu = data.get("mutation") or {}
    if mu:
        if "executed" in mu:
            extra.append(("Mutasi", f"dijalankan {mu.get('executed', 0)}, disetujui user {mu.get('approved', 0)}, diblokir {mu.get('blocked', 0)}"))
        elif mu.get("approvals") is not None:
            extra.append(("Mutasi (runner CLI)", f"mode {mu.get('mode_requested')}, TAG {mu.get('tag')}, keputusan user: {len(mu.get('approvals') or [])}"))
    ng = data.get("network_guard")
    if ng:
        extra.append(("Network guard", f"mode {ng.get('mode')}: diblokir {ng.get('blocked', 0)}, tak terduga {ng.get('unexpected', 0)}, POST tercatat {ng.get('postObserved', 0)}, respons gagal {ng.get('failedResponses', 0)}, console error {ng.get('consoleErrors', 0)}"))
    if extra:
        h_g = doc.add_heading(level=1)
        r_g = h_g.add_run("Guard, Persetujuan & Kepatuhan Plan")
        r_g.font.name = "Arial"
        r_g.font.bold = True
        t_g = doc.add_table(rows=len(extra), cols=2)
        for i_g, (k_g, v_g) in enumerate(extra):
            t_g.rows[i_g].cells[0].text = k_g
            t_g.rows[i_g].cells[1].text = str(v_g)
        doc.add_paragraph()

    # 5. Mandatory Exploratory Testing Scenarios (5 Scenarios)
    sec3 = doc.add_heading(level=1)
    r3 = sec3.add_run("3. Additional Exploratory Testing Scenarios (Charters)")
    r3.font.name = "Arial"
    r3.font.bold = True

    exp_p = doc.add_paragraph()
    r_exp_p = exp_p.add_run(
        "Charter exploratory menguji ketahanan antarmuka, race condition, state persistence, dan boundary di luar "
        "test case tertulis. Hanya hasil yang benar-benar dijalankan yang dicatat; sisanya ditulis TIDAK DIJALANKAN:"
    )
    r_exp_p.font.name = "Arial"
    r_exp_p.font.size = Pt(9.5)

    # Standar: charter hanya dari hasil nyata; kosong / tanpa verdict = TIDAK DIJALANKAN (tidak pernah PASS default)
    exploratory_list = data.get("exploratory_scenarios") or []
    if not exploratory_list:
        exploratory_list = [{
            "charter": "-",
            "action": "-",
            "observed": "Tidak ada charter exploratory yang dijalankan pada run ini.",
            "verdict": NOT_RUN,
        }]

    t_exp = doc.add_table(rows=1 + len(exploratory_list), cols=4)
    t_exp.alignment = WD_TABLE_ALIGNMENT.CENTER
    exp_headers = ["Charter / Persona", "Action / Trigger", "Observed Behavior", "Verdict"]
    exp_widths = [Inches(1.8), Inches(2.2), Inches(2.2), Inches(0.8)]

    for c_i, eh in enumerate(exp_headers):
        c = t_exp.rows[0].cells[c_i]
        c.width = exp_widths[c_i]
        add_header(c, eh, hex_bg="7C3AED", font_color="FFFFFF") # Purple

    for e_i, exp in enumerate(exploratory_list):
        row = t_exp.rows[1 + e_i]
        vals_e = [exp.get("charter", "-"), exp.get("action", "-"), exp.get("observed", "-"), (exp.get("verdict") or NOT_RUN)]
        for c_i, v in enumerate(vals_e):
            cell = row.cells[c_i]
            cell.width = exp_widths[c_i]
            set_cell_margins(cell, 80, 80, 100, 100)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(str(v))
            r.font.name = "Arial"
            r.font.size = Pt(8.5)
            if c_i == 3:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r.font.bold = True
                if str(v).upper() == "PASS":
                    set_cell_background(cell, "DCFCE7")
                    r.font.color.rgb = RGBColor(22, 101, 52)
                elif str(v).upper() in (NOT_RUN, "OBSERVATION"):
                    set_cell_background(cell, "F1F5F9")
                    r.font.color.rgb = RGBColor(71, 85, 105)
                else:
                    set_cell_background(cell, "FEE2E2")
                    r.font.color.rgb = RGBColor(153, 27, 27)

    doc.add_paragraph().paragraph_format.space_after = Pt(10)

    # 6. Evidence Log Index (No embedded images, lightweight audit trail)
    sec4 = doc.add_heading(level=1)
    r4 = sec4.add_run("4. Evidence Directory & Audit Trail Index")
    r4.font.name = "Arial"
    r4.font.bold = True

    ev_p = doc.add_paragraph()
    r_ev = ev_p.add_run(
        f"Dokumen ini mematuhi standar audit korporat tanpa menyematkan gambar secara inline agar dokumen tetap ringan. "
        f"Seluruh screenshot hasil tangkapan layar live tersimpan secara permanen pada direktori:\n"
    )
    r_ev.font.name = "Arial"
    r_ev.font.size = Pt(9.5)

    ev_path_p = doc.add_paragraph()
    r_path = ev_path_p.add_run(f"📁 {data.get('evidence_dir', 'runner-skill/browser-execution/_unassigned-runs/')}")
    r_path.font.name = "Courier New"
    r_path.font.size = Pt(9)
    r_path.font.bold = True
    r_path.font.color.rgb = RGBColor(3, 105, 161)

    ev_files = data.get("evidence_files", [])
    if ev_files:
        t_ev = doc.add_table(rows=1 + len(ev_files), cols=3)
        t_ev.alignment = WD_TABLE_ALIGNMENT.CENTER
        ev_hdrs = ["Filename", "Related Test Scenario", "Timestamp"]
        ev_w = [Inches(2.5), Inches(3.0), Inches(1.5)]
        for ci, eh in enumerate(ev_hdrs):
            c = t_ev.rows[0].cells[ci]
            c.width = ev_w[ci]
            add_header(c, eh, hex_bg="475569", font_color="FFFFFF") # Slate

        for fi, f_info in enumerate(ev_files):
            row = t_ev.rows[1 + fi]
            vals_f = [f_info.get("filename", "-"), f_info.get("scenario", "-"), f_info.get("timestamp", "-")]
            for ci, vf in enumerate(vals_f):
                cell = row.cells[ci]
                cell.width = ev_w[ci]
                set_cell_margins(cell, 60, 60, 80, 80)
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                r = p.add_run(str(vf))
                r.font.name = "Arial"
                r.font.size = Pt(8.5)

    # Save document
    os.makedirs(os.path.dirname(os.path.abspath(output_docx_path)), exist_ok=True)
    doc.save(output_docx_path)
    print(f"[SUCCESS] Report DOCX saved successfully at: {output_docx_path}")

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python3 generate_docx_report.py <data.json> <output.docx>")
        sys.exit(1)
    create_report(sys.argv[1], sys.argv[2])
