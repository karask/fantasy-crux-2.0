#!/usr/bin/env python3
"""Build the A4 Player's Handbook with DesignCraft.

  python3 build.py [chapter keys…]   lay out chapters (default: all), page numbers continuing
  python3 build.py --pdf             export each chapter as PDF/X-4 and merge into ../output/

Needs: pandoc, the DesignCraft CLI ($DESIGNCRAFT or ~/dc/target/release/designcraft-cli),
the booklet fonts installed (EB Garamond, Cinzel, Cinzel Decorative, IM FELL English SC),
and build/img/ from prep_art.py plus ../diagrams/*.png from diagrams.py + render_diagrams.mjs.
"""
import glob, json, math, os, re, shutil, subprocess, sys
import numpy as np
from PIL import Image
import art

W = os.path.dirname(os.path.abspath(__file__))
A4 = os.path.dirname(W)
D = os.environ.get("DESIGNCRAFT", os.path.expanduser("~/dc/target/release/designcraft-cli"))
if not os.path.exists(D) and os.path.exists("/home/user/dc/target/release/designcraft-cli"):
    D = "/home/user/dc/target/release/designcraft-cli"
WORK = os.path.join(W, "work")
os.makedirs(WORK, exist_ok=True)
book = json.load(open(os.path.join(W, "book.json")))
COLW = (595.2755905511812 - 54 - 42 - 16) / 2
WIDE = COLW * 2 + 16


def last_json(t):
    return json.loads(t[:t.rfind("}") + 1])


def text(inl):
    out = []

    def walk(x):
        if isinstance(x, dict):
            if x.get("t") == "Str":
                out.append(x["c"])
            elif x.get("t") in ("Space", "SoftBreak"):
                out.append(" ")
            else:
                walk(x.get("c"))
        elif isinstance(x, list):
            for y in x:
                walk(y)
    walk(inl)
    return "".join(out)


def contents_table():
    st_p = os.path.join(WORK, "state.json")
    st = json.load(open(st_p)) if os.path.exists(st_p) else {}
    rows = ["| Chapter | Page |", "| --- | --- |"]
    for ch in [c for c in book["chapters"][1:] if c["key"] != "back"]:
        t = ch.get("title", {})
        name = (t.get("kicker", "") + ": " + t["text"]) if t.get("kicker", "").startswith("Chapter") else t.get("text", ch["key"])
        rows.append(f"| {name} | {st.get(ch['key'], {}).get('start', '–')} |")
    return "\n".join(rows)


def table_widths(ast, force_wide=False):
    """Column widths per table from cell text lengths; {{wide}} (or a panel) uses the full width."""
    tabs, wide_next = [], force_wide
    for b in ast["blocks"]:
        if b["t"] == "Para" and text(b["c"]).strip() == "{{wide}}":
            wide_next = True
            continue
        if b["t"] != "Table":
            continue
        c = b["c"]
        rows = [[text(cell[4]) for cell in r[1]] for r in c[3][1]]
        for body in c[4]:
            rows += [[text(cell[4]) for cell in r[1]] for r in body[3]]
        n = len(rows[0])
        total = (WIDE if wide_next else COLW) - 0.6
        L = [max(len(r[i]) for r in rows) for i in range(n)]
        avg = [sum(len(r[i]) for r in rows) / len(rows) for i in range(n)]
        wt = [max(math.sqrt(a + 4), 2.2) for a in avg]
        ws = [total * w / sum(wt) for w in wt]
        mins = [min(max(4.6 * min(lm, 16), 24), 110) for lm in L]
        for _ in range(6):
            ws = [max(w, m) for w, m in zip(ws, mins)]
            ws = [w * total / sum(ws) for w in ws]
        tabs.append({"rows": len(rows), "widths": [round(w, 1) for w in ws], "wide": wide_next})
        wide_next = force_wide
    return tabs


def md_to_docx(md_path, key, arts_spec):
    """Markdown -> docx for DesignCraft, plus table column widths and marker lists."""
    src = open(md_path).read()
    # {{art:name}} -> the marker plus its caption (book.json "art"), laid out by gen.py
    def art_mark(m):
        spec = arts_spec.get(m.group(1))
        if spec is None:
            raise SystemExit(f"{key}: no book.json art entry for {m.group(1)}")
        cap = spec.get("caption")
        return m.group(0) + ("\n\n::: {custom-style=\"Art Caption\"}\n" + cap + "\n:::" if cap else "")
    src = re.sub(r"^\{\{art:([a-z0-9-]+)\}\}$", art_mark, src, flags=re.M)
    # Talent and Shaping metadata lines ("*3 IP · … · Passive*") get their own style.
    src = re.sub(r"^\*([^*\n]+ · [^*\n]+)\*$", lambda m: '::: {custom-style="Talent Meta"}\n' + m.group(1) + "\n:::", src, flags=re.M)
    if "{{contents}}" in src:
        src = src.replace("{{contents}}", contents_table())
    # {{panel:name}} … {{/panel}}: full-width blocks laid out in their own frame (see gen.py)
    panels = {}
    for name, body in re.findall(r"^\{\{panel:([a-z0-9-]+)\}\}\n(.*?)^\{\{/panel\}\}\n?", src, flags=re.M | re.S):
        pm = os.path.join(WORK, f"{key}_panel_{name}.md")
        open(pm, "w").write(body)
        pd = pm[:-3] + ".docx"
        subprocess.run(["pandoc", pm, "-o", pd], check=True)
        past = json.loads(subprocess.run(["pandoc", pm, "-t", "json"], capture_output=True, text=True, check=True).stdout)
        json.dump(table_widths(past, True), open(pd + ".tables.json", "w"))
        panels[name] = pd
    src = re.sub(r"^\{\{panel:[a-z0-9-]+\}\}\n.*?^\{\{/panel\}\}\n?", "", src, flags=re.M | re.S)
    tmp = os.path.join(WORK, key + ".md")
    open(tmp, "w").write(src)
    docx = os.path.join(WORK, key + ".docx")
    subprocess.run(["pandoc", tmp, "-o", docx], check=True)
    ast = json.loads(subprocess.run(["pandoc", tmp, "-t", "json"], capture_output=True, text=True, check=True).stdout)
    tabs = table_widths(ast)
    json.dump(tabs, open(docx + ".tables.json", "w"))
    figs = re.findall(r"^\{\{fig:([a-z0-9-]+)\}\}$", src, flags=re.M)
    arts = re.findall(r"^\{\{art:([a-z0-9-]+)\}\}$", src, flags=re.M)
    return docx, figs, src.count("{{wide}}"), panels, arts


def prep_art(name, spec, out=None):
    """Make build/img/art-NAME.png from the library (cached on the spec)."""
    import hashlib
    out = out or ("art-" + name)
    sig = hashlib.md5(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:10]
    stamp = os.path.join(art.OUT, out + ".sig")
    if os.path.exists(os.path.join(art.OUT, out + ".png")) and os.path.exists(stamp) and open(stamp).read() == sig:
        return
    kind = spec.get("kind", "vignette")
    if kind == "full":      # full-bleed page art: no fade, every edge bleeds off the trim
        im = Image.open(art.lib(spec["n"])).convert("RGB")
        im.save(os.path.join(art.OUT, out + ".png"), optimize=True)
    elif kind == "cutout":
        art.cutout(spec["n"], out, close=spec.get("close", 9))
    else:
        art.vignette(spec["n"], out, crop=spec.get("crop"), shape=spec.get("shape", "rect"), width=spec.get("fade", 0.16),
                     seed=spec["n"])
    open(stamp, "w").write(sig)


PW, PH, BLEED = 595.2755905511812, 841.8897637795275, 8.5


def page_origin(start, n):
    """Same as gen.py: 1-based local page -> (spread index, x offset in the spread)."""
    i = n - 1
    side = "left" if (start + i) % 2 == 0 else "right"
    if start % 2 == 1:
        return (0, 0.0) if i == 0 else ((i + 1) // 2, 0.0 if side == "left" else PW)
    return i // 2, (0.0 if side == "left" else PW)


def text_bottom(dc_file, page):
    """Lowest inked line on a page (points), from a 1 pt = 1 px render."""
    tmp = os.path.join(WORK, "probe")
    shutil.rmtree(tmp, ignore_errors=True)
    subprocess.run([D, "run", "--in", dc_file, "--scale", "1", "--all-pages", tmp + "/"], capture_output=True)
    f = sorted(glob.glob(tmp + "/*.png"))[page - 1]
    a = np.asarray(Image.open(f).convert("L"), np.float32)
    band = a[50:int(PH) - 62, 36:int(PW) - 36]
    rows = np.where((band < 125).sum(axis=1) > 2)[0]
    shutil.rmtree(tmp, ignore_errors=True)
    return 50 + (rows.max() if len(rows) else 0)


def add_plate(ch, out, start, page):
    """Fill the space under a chapter's last lines with a plate that bleeds off the foot and both sides."""
    sp = ch["plate"]
    y = text_bottom(out, page) + sp.get("gap", 4)
    h = PH + BLEED - y
    if h < sp.get("min", 110):
        print(f"  {ch['key']}: no room for a plate ({h:.0f} pt)")
        return
    w = PW + 2 * BLEED
    name = "plate-" + ch["key"]
    p = art.plate(sp["n"], name, w, h, focus=sp.get("focus", 0.5), fade_pt=sp.get("fade", min(90, h * 0.35)), seed=sp["n"])
    s, x0 = page_origin(start, page)
    folio = str(start + page - 1)
    side_right = (start + page - 1) % 2 == 1
    fx = x0 + (PW - 42 - 40 if side_right else 42 - 6)
    cmds = [
        'frame.create {"spread": %d, "rect": [%f, %f, %f, %f], "content": "graphic"}' % (s, x0 - BLEED, y, x0 + PW + BLEED, PH + BLEED),
        'file.place {"path": "%s", "frame": "$0.id", "embed": true}' % p,
        'object.fit {"mode": "fillProportionally", "ids": ["$0.id"]}',
        # folio on top of the plate, in light ink
        'frame.create {"spread": %d, "rect": [%f, %f, %f, %f], "content": "text", "text": "%s"}' % (s, fx, PH - 40, fx + 46, PH - 26, folio),
        'text.select {"story": "$3.story", "anchor": 0, "focus": %d}' % len(folio),
        'style.paragraph.apply {"name": "Folio"}',
        'type.char {"attrs": {"fill": "Vellum"}}',
        'object.textFrameOptions {"ids": ["$3.id"], "ignoreWrap": true, "inset": 0}',
        'document.inspect {}',
    ]
    r = subprocess.run([D, "script", "-", "--in", out, "--save", out], input="\n".join(cmds) + "\n", capture_output=True, text=True).stdout
    d = last_json(r)
    if d.get("error"):
        print("PLATE FAIL", ch["key"], d.get("failedIndex"), d["error"][:300])
        sys.exit(1)
    print(f"  {ch['key']}: plate {sp['n']} {h:.0f} pt high on page {start + page - 1}")


def build_chapter(ch, start):
    key = ch["key"]
    docx, figs, nwide, panels, arts = md_to_docx(os.path.join(A4, "content", ch["md"]), key, ch.get("art", {}))
    for a in arts:
        prep_art(a, ch["art"][a])
    for it in ch.get("images", []):
        if it.get("lib"):
            prep_art(it["img"], it["lib"], out=it["img"])
    cfg = dict(ch, startPage=start, out="work/ch_" + key, docx=docx, figures=figs, wideCount=nwide, panelDocx=panels, artMarks=arts)
    p = os.path.join(WORK, "cfg_" + key + ".json")
    json.dump(cfg, open(p, "w"))
    subprocess.run(["python3", os.path.join(W, "gen.py"), p], check=True, stdout=subprocess.DEVNULL)
    dcs, out = os.path.join(W, cfg["out"] + ".dcs"), os.path.join(W, cfg["out"] + ".designcraft")
    res = subprocess.run([D, "script", dcs, "--save", out], capture_output=True, text=True).stdout
    d = last_json(res)
    if d.get("error"):
        print("FAIL", key, d.get("failedIndex"), d.get("failedCommand"), d["error"][:300])
        sys.exit(1)
    ins = d["results"][-1]
    n = ins["pageCount"]
    # autoflow may leave blank trailing pages: drop pages from the end while the story still fits
    keep = n
    floor = max([1] + [p["page"] for p in ch.get("panels", {}).values()] + [i["page"] for i in ch.get("images", []) if i.get("keep")])
    while keep > floor and not ch.get("keepLast") and not ch.get("pages"):
        trial = out[:-len(".designcraft")] + "_trial.designcraft"
        r = subprocess.run([D, "script", "-", "--in", out, "--save", trial],
                           input='layout.pages.delete {"pages": [%d]}\ndocument.inspect {}\n' % (keep - 1), capture_output=True, text=True).stdout
        dj = last_json(r)
        ti = (dj.get("results") or [{}])[-1] if not dj.get("error") else None
        if not ti or "stories" not in ti or any(s.get("overset") and s["length"] > 5 for s in ti["stories"]):
            if os.path.exists(trial):
                os.remove(trial)
            break
        shutil.move(trial, out)
        ins, keep = ti, keep - 1
    if ch.get("balance", True):
        # balance the two columns of the frame where the chapter ends, so the last page ends level
        main = max(ins["stories"], key=lambda s: s["length"])
        r = subprocess.run([D, "script", "-", "--in", out, "--save", out], capture_output=True, text=True,
                           input='object.textFrameOptions {"ids": [%d], "balanceColumns": true}\ndocument.inspect {}\n' % main["frames"][-1]).stdout
        ins = last_json(r)["results"][-1]
    if ch.get("plate"):
        add_plate(ch, out, start, keep)
    over = [s["id"] for s in ins["stories"] if s.get("overset") and s["length"] > 5]
    print(f"{key}: pages {start}-{start + keep - 1} ({keep}){' OVERSET ' + str(over) if over else ''}")
    return keep


def export():
    pdfs = []
    for ch in book["chapters"]:
        src = os.path.join(WORK, "ch_" + ch["key"] + ".designcraft")
        pdf = os.path.join(WORK, "ch_" + ch["key"] + ".pdf")
        r = subprocess.run([D, "script", "-", "--in", src], input='file.exportPdf {"path": "%s", "standard": "x4", "bleed": false}\n' % pdf,
                           capture_output=True, text=True).stdout
        d = last_json(r)
        if d.get("error"):
            print("EXPORT FAIL", ch["key"], d["error"][:300])
            sys.exit(1)
        pdfs.append(pdf)
    from pypdf import PdfWriter
    # start from the first chapter so its PDF/X-4 output intent, XMP and info stay at the root
    w = PdfWriter(clone_from=pdfs[0])
    for p in pdfs[1:]:
        w.append(p)
    os.makedirs(os.path.join(A4, "output"), exist_ok=True)
    full = os.path.join(WORK, "handbook-full.pdf")
    w.write(full)
    print("merged", full)


if __name__ == "__main__":
    if sys.argv[1:] == ["--pdf"]:
        export()
        sys.exit()
    only = sys.argv[1:]
    state_p = os.path.join(WORK, "state.json")
    state = json.load(open(state_p)) if os.path.exists(state_p) else {}
    start = 1
    for ch in book["chapters"]:
        k = ch["key"]
        if only and k not in only and k in state and state[k]["start"] == start:
            start += state[k]["pages"]
            continue
        n = build_chapter(ch, start)
        state[k] = {"start": start, "pages": n}
        start += n
    json.dump(state, open(state_p, "w"), indent=1)
    print("total pages", start - 1)
