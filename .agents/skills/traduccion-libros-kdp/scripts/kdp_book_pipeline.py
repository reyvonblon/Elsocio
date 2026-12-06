#!/usr/bin/env python3
"""
Reusable KDP Book Translation & Localization Pipeline (El Socio)

Commands:
  1. inspect <source.docx> <out_txt>
     Extracts numbered paragraphs, headers, footers, page dimensions, and media list.

  2. audit <json_glob> <lang>
     Audits translation JSONs for AI punctuation fingerprints (em/en-dashes, semicolons),
     multi-sentence/unbalanced parentheses, AI clichés, and burstiness.

  3. build <source.docx> <json_glob> <out.docx> <lang> --header-old "..." --header-new "..." [--footer-old "pág."]
     Assembles the localized DOCX preserving 100% of XML styles, margins, page breaks,
     updating headers, footers, and Word spellcheck language (w:lang).
"""
import argparse
import glob
import json
import math
import os
import re
import zipfile
import xml.etree.ElementTree as ET

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_NS = "http://www.w3.org/XML/1998/namespace"
W = f"{{{W_NS}}}"

LANG_META = {
    "en": {"w_lang": "en-US", "footer_lbl": "Page ", "cliches": ["delve", "tapestry", "paramount", "pivotal", "beacon", "embark on a", "not just"]},
    "pt": {"w_lang": "pt-BR", "footer_lbl": "Pág. ", "cliches": ["mergulhar profundamente", "jornada transformadora", "tapeçaria", "de suma importância", "medicina química"]},
    "de": {"w_lang": "de-DE", "footer_lbl": "Seite ", "cliches": ["tief eintauchen", "transformative reise", "von größter bedeutung", "dein volles potenzial entfalten"]},
    "fr": {"w_lang": "fr-FR", "footer_lbl": "Page ", "cliches": ["notamment", "c'est ainsi que", "bel et bien", "mettre en lumière", "non seulement", "doctoresse", "médecine chimique"]},
    "it": {"w_lang": "it-IT", "footer_lbl": "Pag. ", "cliches": ["immergersi profondamente", "viaggio trasformativo", "di fondamentale importanza", "arazzo"]},
}

def cmd_inspect(args):
    with zipfile.ZipFile(args.source, "r") as z:
        media = [n for n in z.namelist() if n.startswith("word/media/")]
        doc = ET.fromstring(z.read("word/document.xml"))
        body = doc.find(f"{W}body")

        print("=== PAGE SETTINGS ===")
        for sect in doc.findall(f".//{W}sectPr"):
            pgSz = sect.find(f"{W}pgSz")
            if pgSz is not None:
                w = round(int(pgSz.attrib.get(f"{W}w", 0)) / 1440.0, 2)
                h = round(int(pgSz.attrib.get(f"{W}h", 0)) / 1440.0, 2)
                print(f"  Trim size: {w}\" x {h}\"")

        print(f"\n=== MEDIA ({len(media)}) ===")
        for m in sorted(media):
            print(" ", m)

        print("\n=== HEADERS & FOOTERS ===")
        for name in sorted(z.namelist()):
            if name.startswith(("word/header", "word/footer")) and name.endswith(".xml"):
                r = ET.fromstring(z.read(name))
                ts = [el.text for el in r.findall(f".//{W}t") if el.text and el.text.strip()]
                if ts:
                    print(f"  {name}: {' | '.join(ts)}")

        lines = []
        words = 0
        for idx, p in enumerate(body.findall(f"{W}p")):
            has_img = p.find(f".//{W}drawing") is not None or p.find(f".//{W}pict") is not None
            has_br = any(b.attrib.get(f"{W}type") == "page" for b in p.findall(f".//{W}br"))
            txt = "".join(t.text for t in p.findall(f".//{W}t") if t.text).strip()
            if txt or has_img or has_br:
                words += len(txt.split())
                flags = ([ "PAGE_BREAK" ] if has_br else []) + ([ "IMAGE" ] if has_img else [])
                tag = f"[{idx}|{'|'.join(flags)}]" if flags else f"[{idx}]"
                lines.append(f"{tag} {txt}")

        os.makedirs(os.path.dirname(os.path.abspath(args.out_txt)), exist_ok=True)
        with open(args.out_txt, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print(f"\nExtracted {len(lines)} non-empty paragraphs ({words:,} words) -> {args.out_txt}")

def load_merged_json(pattern):
    merged = {}
    files = sorted(glob.glob(pattern))
    if not files:
        raise SystemExit(f"No JSON files matched: {pattern}")
    for p in files:
        d = json.load(open(p, encoding="utf-8"))
        for k, v in d.items():
            merged[int(k)] = v
    return merged

def cmd_audit(args):
    merged = load_merged_json(args.json_glob)
    meta = LANG_META.get(args.lang, {"cliches": []})
    full = " ".join(merged.values())

    bad_parens = []
    unbal = []
    for k, v in merged.items():
        if v.count("(") != v.count(")"):
            unbal.append(k)
        for m in re.finditer(r"\(([^()]+)\)", v):
            inner = m.group(1)
            if ". " in inner or "? " in inner or "! " in inner or len(inner) > 120:
                bad_parens.append((k, inner[:60]))

    sents = [s.strip() for s in re.split(r"[.!?…]+", full) if len(s.strip().split()) >= 3]
    lens = [len(s.split()) for s in sents]
    avg = sum(lens) / max(len(lens), 1)
    std = math.sqrt(sum((l - avg) ** 2 for l in lens) / max(len(lens), 1))
    cliche_hits = [c for c in meta["cliches"] if c in full.lower()]

    report = {
        "lang": args.lang.upper(),
        "paragraphs": len(merged),
        "words": len(full.split()),
        "avg_sentence_words": round(avg, 1),
        "burstiness_stddev": round(std, 1),
        "em_dashes": full.count("—"),
        "en_dashes": full.count("–"),
        "semicolons": full.count(";"),
        "unbalanced_parens": len(unbal),
        "multi_sentence_parens": len(bad_parens),
        "ai_cliche_hits": cliche_hits,
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if bad_parens:
        print("Multi-sentence parens samples:", bad_parens[:5])

def replace_paragraph_text(p_elem, new_text):
    w_r, w_t, w_rPr, w_br = f"{W}r", f"{W}t", f"{W}rPr", f"{W}br"
    w_drawing, w_pict, w_object, w_hyperlink = f"{W}drawing", f"{W}pict", f"{W}object", f"{W}hyperlink"

    template_rPr = None
    for child in list(p_elem):
        if child.tag == w_r:
            rpr = child.find(w_rPr)
            if rpr is not None and any(sub.tag == w_t and (sub.text or "").strip() for sub in child):
                template_rPr = rpr
                break
        elif child.tag == w_hyperlink:
            for sub_r in child.findall(w_r):
                rpr = sub_r.find(w_rPr)
                if rpr is not None:
                    template_rPr = rpr
                    break
            if template_rPr is not None:
                break

    preserved = []
    for child in list(p_elem):
        if child.tag == w_r:
            has_special = any(
                sub.tag in (w_drawing, w_pict, w_object) or (sub.tag == w_br and sub.attrib.get(f"{W}type") == "page")
                for sub in child
            )
            if has_special:
                for sub in list(child):
                    if sub.tag == w_t:
                        child.remove(sub)
                preserved.append(child)
            p_elem.remove(child)
        elif child.tag == w_hyperlink:
            p_elem.remove(child)

    for pr in preserved:
        p_elem.append(pr)

    if new_text:
        nr = ET.Element(w_r)
        if template_rPr is not None:
            nr.append(template_rPr)
        nt = ET.SubElement(nr, w_t)
        nt.set(f"{{{XML_NS}}}space", "preserve")
        nt.text = new_text
        p_elem.append(nr)

def cmd_build(args):
    merged = load_merged_json(args.json_glob)
    meta = LANG_META[args.lang]

    with zipfile.ZipFile(args.source, "r") as zin:
        doc_bytes = zin.read("word/document.xml")

    for prefix, uri in re.findall(rb'xmlns:([a-zA-Z0-9_]+)="([^"]+)"', doc_bytes[:4000]):
        ET.register_namespace(prefix.decode(), uri.decode())

    root = ET.fromstring(doc_bytes)
    body = root.find(f"{W}body")
    missing = 0
    replaced = 0
    for idx, p in enumerate(body.findall(f"{W}p")):
        cur = "".join(t.text for t in p.findall(f".//{W}t") if t.text).strip()
        if idx in merged:
            replace_paragraph_text(p, merged[idx])
            replaced += 1
        elif cur:
            missing += 1

    new_doc_xml = ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")
    new_doc_xml = re.sub(r'w:val="es-[A-Za-z_]+"', f'w:val="{meta["w_lang"]}"', new_doc_xml)
    new_doc_xml = re.sub(r'descr="[A-Za-z]:\\[^"]*"', 'descr=""', new_doc_xml)
    new_doc_xml = re.sub(r'descr="file:///[^"]*"', 'descr=""', new_doc_xml)

    os.makedirs(os.path.dirname(os.path.abspath(args.out_docx)), exist_ok=True)
    with zipfile.ZipFile(args.source, "r") as zin, zipfile.ZipFile(args.out_docx, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "word/document.xml":
                zout.writestr(item, new_doc_xml.encode("utf-8"))
            elif item.filename.endswith(".xml"):
                txt = data.decode("utf-8", errors="ignore")
                if item.filename.startswith("word/header") and args.header_old and args.header_new:
                    txt = txt.replace(args.header_old, args.header_new)
                if item.filename.startswith("word/footer") and args.footer_old:
                    txt = txt.replace(args.footer_old + " ", meta["footer_lbl"]).replace(args.footer_old, meta["footer_lbl"].strip())
                if item.filename == "word/styles.xml" or item.filename.startswith(("word/header", "word/footer")):
                    txt = re.sub(r'w:val="es-[A-Za-z_]+"', f'w:val="{meta["w_lang"]}"', txt)
                zout.writestr(item, txt.encode("utf-8"))
            else:
                zout.writestr(item, data)

    print(f"Built {args.out_docx} | Replaced: {replaced} | Missing: {missing} | Spellcheck: {meta['w_lang']}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("inspect")
    p1.add_argument("source")
    p1.add_argument("out_txt")
    p1.set_defaults(func=cmd_inspect)

    p2 = sub.add_parser("audit")
    p2.add_argument("json_glob")
    p2.add_argument("lang", choices=list(LANG_META.keys()))
    p2.set_defaults(func=cmd_audit)

    p3 = sub.add_parser("build")
    p3.add_argument("source")
    p3.add_argument("json_glob")
    p3.add_argument("out_docx")
    p3.add_argument("lang", choices=list(LANG_META.keys()))
    p3.add_argument("--header-old", default="")
    p3.add_argument("--header-new", default="")
    p3.add_argument("--footer-old", default="pág.")
    p3.set_defaults(func=cmd_build)

    a = ap.parse_args()
    a.func(a)
