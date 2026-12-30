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


def build_once(ch, start, probe=False, floats=()):
    """Lay out one chapter once. Returns (pages kept, path of the .designcraft file)."""
    key = ch["key"]
    docx, figs, nwide, panels, arts = md_to_docx(os.path.join(A4, "content", ch["md"]), key, ch.get("art", {}))
    for it in ch.get("images", []):
        if it.get("lib"):
            prep_art(it["img"], it["lib"], out=it["img"])
    tag = "probe_" if probe else ""
    cfg = dict(ch, startPage=start, out=f"work/{tag}ch_" + key, docx=docx, figures=figs, wideCount=nwide, panelDocx=panels,
               artMarks=arts, probe=probe, floats=list(floats), probeBlank=art.flat("probe-blank", 8, 8, (0, 0, 0, 0)),
               probeGreen=art.flat("probe-green", 8, 8, (0, 192, 0, 255)),
               probeDots=[art.flat(f"probe-dot{i}", 8, 8, DOTS[i % len(DOTS)] + (255,)) for i in range(len(arts))])
    p = os.path.join(WORK, f"cfg_{tag}{key}.json")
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
    if probe:
        return keep, out
    if ch.get("balance", True):
        # balance the two columns of the frame where the chapter ends, so the last page ends level
        main = max(ins["stories"], key=lambda s: s["length"])
        r = subprocess.run([D, "script", "-", "--in", out, "--save", out], capture_output=True, text=True,
                           input='object.textFrameOptions {"ids": [%d], "balanceColumns": true}\ndocument.inspect {}\n' % main["frames"][-1]).stdout
        ins = last_json(r)["results"][-1]
    over = [s["id"] for s in ins["stories"] if s.get("overset") and s["length"] > 5]
    if over:
        print(f"  {key}: OVERSET {over}")
    return keep, out


# ---------------------------------------------------------------- one illustration per page
# Probe colours for the art markers (bright, away from the green used for tables and diagrams)
DOTS = [(255, 0, 0), (0, 0, 255), (255, 0, 255), (255, 160, 0), (0, 200, 255), (160, 0, 255),
        (255, 0, 128), (255, 220, 0), (0, 90, 255), (200, 0, 60), (255, 100, 0), (110, 0, 200)]
PS = 0.6    # probe render scale
M_ = dict(top=58, bottom=64, inside=54, outside=42)
CYCLE = [0]


def probe_pages(out):
    tmp = os.path.join(WORK, "probe_pages")
    shutil.rmtree(tmp, ignore_errors=True)
    subprocess.run([D, "run", "--in", out, "--scale", str(PS), "--all-pages", tmp + "/"], capture_output=True)
    return [np.asarray(Image.open(f).convert("RGB"), np.int16) for f in sorted(glob.glob(tmp + "/*.png"))]


def markers_on(px, n):
    """Indices of the art-marker dots visible on a probe page."""
    found = []
    for i in range(n):
        c = np.array(DOTS[i % len(DOTS)])
        hit = (np.abs(px - c).sum(axis=2) < 60).sum()
        if hit >= 2:
            found.append(i)
    return found


def green_mask(px):
    r, g, b = px[..., 0], px[..., 1], px[..., 2]
    return (g > 95) & (g > r + 55) & (g > b + 40)


def free(mask, rect, pad=6):
    x0, y0, x1, y1 = rect
    x0, y0 = max(0, int((x0 - pad) * PS)), max(int((M_["top"] - 4) * PS), int((y0 - pad) * PS))
    x1, y1 = int((x1 + pad) * PS), min(int((PH - M_["bottom"]) * PS), int((y1 + pad) * PS))
    if x1 <= x0 or y1 <= y0:
        return True
    return mask[y0:y1, x0:x1].sum() < 4


def place(spec, name, gpage, mask, prefer, skip=()):
    """Try the treatments for one illustration on a page; return a float dict or None."""
    right = gpage % 2 == 1
    ml, mr = (M_["inside"], M_["outside"]) if right else (M_["outside"], M_["inside"])
    cx = ml + (PW - ml - mr) / 2
    src = Image.open(art.lib(spec["n"]))
    ar = src.height / src.width
    side_in = "leftSide" if right else "rightSide"
    if spec.get("kind") == "cutout":
        p = art.cutout(spec["n"], "fl-" + name, close=spec.get("close", 9))
        im = Image.open(p)
        s = 128 / max(im.size)
        w, h = im.width * s, im.height * s
        x = PW - mr - 0.72 * w if right else mr - 0.28 * w if False else ml - 0.28 * w
        for yc in sorted(range(200, 660, 15), key=lambda y: abs(y - 420)):
            rect = [x, yc - h / 2, x + w, yc + h / 2]
            if ("cut", yc) not in skip and free(mask, rect):
                return dict(path=p, rect=rect, side=side_in, threshold=60, offset=8, kind="cutout", key=("cut", yc))
        return None
    order = [prefer, "oval" if prefer == "corner" else "corner"]
    for t in order:
        if t == "corner":
            # covers the whole outer column, so the text of that column simply ends above it
            colw = (PW - M_["inside"] - M_["outside"] - 16) / 2
            w = M_["outside"] + colw + 6 + BLEED
            h = min(w * ar, 300)
            rect = [PW + BLEED - w, PH + BLEED - h, PW + BLEED, PH + BLEED] if right else [-BLEED, PH + BLEED - h, w - BLEED, PH + BLEED]
            if ("corner", 0) not in skip and free(mask, rect):
                p = art.corner(spec["n"], f"fl-{name}-{'r' if right else 'l'}", side="right" if right else "left", seed=spec["n"],
                               aspect=h / w)
                return dict(path=p, rect=rect, wrap="jump", offset=[2, 0, 0, 0], folio=True, kind="corner", key=("corner", 0))
        else:
            for w in ((240, 210) if ar > 0.8 else (290, 250)):
                h = w * ar
                for yc in sorted(range(300, 560, 12), key=lambda y: abs(y - 430)):
                    rect = [cx - w / 2, yc - h / 2, cx + w / 2, yc + h / 2]
                    if ("oval", w, yc) not in skip and free(mask, rect):
                        p = art.vignette(spec["n"], "fl-" + name + "-oval", shape="oval", width=0.2, seed=spec["n"])
                        return dict(path=p, rect=rect, side="bothSides", threshold=40, offset=7, kind="oval", key=("oval", w, yc))
    return None


def silhouette(path):
    """Grey copy with the same alpha: stands in for the art in probe builds (keeps the text wrap)."""
    out = os.path.join(art.OUT, "sil-" + os.path.basename(path))
    a = Image.open(path).getchannel("A")
    Image.merge("RGBA", (a.point(lambda v: 128),) * 3 + (a,)).save(out)
    return out


def build_chapter(ch, start):
    key = ch["key"]
    arts = list(ch.get("art", {}))
    floats = []
    if arts:
        # 1. where does each marker fall?  2. one illustration per page, placed page by page
        keep, out = build_once(ch, start, probe=True)
        pages = probe_pages(out)
        names = re.findall(r"^\{\{art:([a-z0-9-]+)\}\}$", open(os.path.join(A4, "content", ch["md"])).read(), flags=re.M)
        onpage = {}
        for pg in range(1, keep + 1):
            for i in markers_on(pages[pg - 1], len(names)):
                onpage.setdefault(names[i], pg)
        # every middle page gets one illustration: its own marker first, else the nearest unused one
        want, taken = {}, set()
        panel_pages = {p["page"] for p in ch.get("panels", {}).values()}
        mids = [p for p in range(2, keep) if p not in panel_pages]
        for pg in mids:
            own = [nm for nm in names if onpage.get(nm) == pg and nm not in taken]
            near = sorted((nm for nm in names if nm not in taken and nm in onpage),
                          key=lambda nm: (abs(onpage[nm] - pg), onpage[nm] < pg))
            cand = own + [nm for nm in near if nm not in own]
            # alternate scenes and small objects page by page, scenes first
            kind = "vignette" if (pg - mids[0]) % 2 == 0 else "cutout"
            want[pg] = sorted(cand, key=lambda nm: (cand.index(nm) >= len(own) + 2, ch["art"][nm].get("kind", "vignette") != kind))
            if want[pg]:
                taken.add(want[pg][0])
        used = set()
        for pg in sorted(want):
            keep, out = build_once(ch, start, probe=True, floats=[dict(f, path=f["sil"]) for f in floats])
            if pg >= keep:
                break
            px = probe_pages(out)[pg - 1]
            mask = green_mask(px)
            for nm in want[pg]:
                if nm in used:
                    continue
                spec = ch["art"][nm]
                prefer = ["corner", "oval"][CYCLE[0] % 2]
                f, skip = None, set()
                for _try in range(6):
                    f = place(spec, nm, start + pg - 1, mask, prefer, skip)
                    if not f:
                        break
                    # check again after the text has reflowed round it: no table or diagram underneath
                    f["page"] = pg
                    trial = floats + [dict(f, sil=None)]
                    sil_p = silhouette(f["path"])
                    k2, o2 = build_once(ch, start, probe=True, floats=[dict(x, path=x.get("sil") or sil_p) for x in trial])
                    pp = probe_pages(o2)
                    if pg <= len(pp) and free(green_mask(pp[pg - 1]), f["rect"], pad=2):
                        break
                    skip.add(f["key"])
                    f = None
                if f:
                    if f["kind"] != "cutout":
                        CYCLE[0] += 1
                    f["name"] = nm
                    f["sil"] = silhouette(f["path"])
                    floats.append(f)
                    used.add(nm)
                    break
    keep, out = build_once(ch, start, floats=floats)
    # never two images on the last page: drop a float that ended up there and lay out again
    while floats and floats[-1]["page"] >= keep:
        floats.pop()
        keep, out = build_once(ch, start, floats=floats)
    if ch.get("plate"):
        add_plate(ch, out, start, keep)
    print(f"{key}: pages {start}-{start + keep - 1} ({keep}) " + ", ".join(f"p{start + f['page'] - 1} {f['name']} {f['kind']}" for f in floats))
    json.dump(floats, open(os.path.join(WORK, f"floats_{key}.json"), "w"), indent=1)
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
