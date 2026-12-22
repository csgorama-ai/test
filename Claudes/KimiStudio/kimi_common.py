"""Shared helpers for the KimiStudio scripts: reading input files, facts files and calling Kimi on NVIDIA.

    read_input(path)  -> {"kind", "name", "text", "images"}   accepts .txt .md .docx .pptx .pdf .png .jpg .jpeg .webp
    read_facts(path)  -> dict from a facts JSON file (dates, contacts, links); {} if no file given
    ask_json(prompt, key, images=None) -> dict parsed from Kimi's JSON reply (falls back to text only if images are refused)
"""
import base64, io, json, os, re, sys, time, urllib.request, urllib.error
import kimi_config as cfg

TEXT_LIMIT = 12000          # characters of input text sent to the model (keeps the request fast on the free endpoint)
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")


# ---------------------------------------------------------------- input files
def _image_data_url(img, max_side=768):
    """Small JPEG preview as a data URL. `img` is a PIL image."""
    img = img.convert("RGB"); img.thumbnail((max_side, max_side))
    buf = io.BytesIO(); img.save(buf, "JPEG", quality=72)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _read_docx(path):
    import docx
    d = docx.Document(path); lines = [p.text for p in d.paragraphs if p.text.strip()]
    for t in d.tables:
        for row in t.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells: lines.append(" | ".join(cells))
    return "\n".join(lines)


def _read_pptx(path):
    from pptx import Presentation
    out = []
    for i, slide in enumerate(Presentation(path).slides, start=1):
        parts = []
        for sh in slide.shapes:
            if sh.has_text_frame:
                t = " / ".join(p.text.strip() for p in sh.text_frame.paragraphs if p.text.strip())
                if t: parts.append(t)
            elif getattr(sh, "has_table", False) and sh.has_table:
                for row in sh.table.rows:
                    parts.append(" | ".join(c.text.strip() for c in row.cells if c.text.strip()))
            elif getattr(sh, "has_chart", False) and sh.has_chart:
                ch = sh.chart
                try:
                    cats = list(ch.plots[0].categories)
                    for se in ch.plots[0].series:
                        parts.append(f"chart {se.name}: " + ", ".join(f"{c}={v}" for c, v in zip(cats, se.values)))
                except Exception:
                    parts.append("chart")
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
            parts.append("notes: " + slide.notes_slide.notes_text_frame.text.strip())
        out.append(f"Slide {i}: " + " || ".join(p for p in parts if p))
    return "\n".join(out)


def _read_pdf(path):
    import fitz
    doc = fitz.open(path); text = "\n".join(page.get_text() for page in doc)
    images = []
    if len(text.strip()) < 400 or doc.page_count <= 2:     # looks like a poster/flyer: send a preview of page 1
        from PIL import Image
        pix = doc[0].get_pixmap(dpi=60); img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        images.append(_image_data_url(img))
    return text, images


def read_input(path):
    """Read a brief, a sample deck, a PDF or a poster image. Returns a dict the scripts can put into a prompt."""
    if not path: return {"kind": "none", "name": "", "text": "", "images": []}
    if not os.path.exists(path): sys.exit(f"Input file not found: {path}")
    ext = os.path.splitext(path)[1].lower(); name = os.path.basename(path)
    if ext in (".txt", ".md"):
        with open(path, encoding="utf8", errors="replace") as f: text, images, kind = f.read(), [], "brief"
    elif ext == ".docx": text, images, kind = _read_docx(path), [], "brief"
    elif ext == ".pptx": text, images, kind = _read_pptx(path), [], "deck"
    elif ext == ".pdf":
        text, images = _read_pdf(path); kind = "poster" if images else "document"
    elif ext in IMAGE_EXT:
        from PIL import Image
        text, images, kind = "", [_image_data_url(Image.open(path))], "poster"
    else:
        sys.exit(f"Unsupported input type '{ext}'. Use .txt .md .docx .pptx .pdf .png .jpg .jpeg .webp")
    text = text.strip()
    if len(text) > TEXT_LIMIT:
        print(f"  input text is long ({len(text)} chars); sending the first {TEXT_LIMIT}")
        text = text[:TEXT_LIMIT]
    print(f"  read {name}: {kind}, {len(text)} chars of text, {len(images)} image(s)")
    return {"kind": kind, "name": name, "text": text, "images": images}


def read_facts(path):
    """Facts file: any JSON object, e.g. {"event": "...", "dates": {...}, "email": "...", "qr": "https://..."}."""
    if not path: return {}
    if not os.path.exists(path): sys.exit(f"Facts file not found: {path}")
    try:
        with open(path, encoding="utf8") as f: facts = json.load(f)
    except json.JSONDecodeError as e:
        sys.exit(f"Facts file is not valid JSON ({path}): {e}")
    if not isinstance(facts, dict): sys.exit("Facts file must contain a JSON object { ... }")
    return {k: v for k, v in facts.items() if not k.startswith("_")}


def describe_input(inp, notes=""):
    """Text block describing the input for the prompt."""
    parts = []
    if inp["kind"] == "deck": parts.append(f"SAMPLE DECK ({inp['name']}), text of each slide:\n{inp['text']}")
    elif inp["kind"] in ("brief", "document"): parts.append(f"WRITTEN BRIEF ({inp['name']}):\n{inp['text']}")
    elif inp["kind"] == "poster":
        parts.append(f"SAMPLE POSTER ({inp['name']}): a preview image is attached if the model accepts images.")
        if inp["text"]: parts.append("Text found in the poster:\n" + inp["text"])
    if notes: parts.append("NOTES FROM THE USER:\n" + notes)
    return "\n\n".join(parts)


# ---------------------------------------------------------------- Kimi call
def read_key(path):
    with open(path, encoding="utf-8-sig") as f: k = json.load(f).get("api_key", "").strip()
    if not k: sys.exit(f"No api_key field in {path}")
    return k


def _post(key, content, max_tokens, temperature, timeout=240, attempts=6):
    timeout = int(os.environ.get("KIMI_TIMEOUT") or timeout); attempts = int(os.environ.get("KIMI_ATTEMPTS") or attempts)     # retry_kimi.py sets these
    body = json.dumps({"model": cfg.MODEL, "temperature": temperature, "max_tokens": max_tokens,
                       **({"reasoning_effort": "low"} if cfg.PROVIDER == "nvidia" else {}),
                       "messages": [{"role": "user", "content": content}]}).encode()
    req = urllib.request.Request(cfg.NIM_URL, data=body, headers={"Authorization": "Bearer " + key,
                                 "Content-Type": "application/json", "Accept": "application/json"})
    for attempt in range(1, attempts + 1):     # the free endpoint is often busy (429/503): wait and retry
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r: return json.load(r)
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:300]
            if e.code in (429, 500, 502, 503, 504) and attempt < attempts:
                print(f"  NVIDIA busy ({e.code}), retrying in {10 * attempt}s (attempt {attempt} of {attempts})"); time.sleep(10 * attempt); continue
            raise RuntimeError(f"HTTP {e.code}: {msg}")
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt < attempts: print(f"  network problem ({e}), retrying in 10s"); time.sleep(10); continue
            raise RuntimeError(f"Could not reach NVIDIA: {e}")


def _parse(data):
    with open(cfg.saved_json("_last_reply.json"), "w", encoding="utf8") as f:     # for troubleshooting
        json.dump(data, f, indent=2, ensure_ascii=False)
    ch = data["choices"][0]; msg = ch.get("message") or {}
    print(f"  reply received (finish_reason: {ch.get('finish_reason')}, tokens: {(data.get('usage') or {}).get('total_tokens')})")
    text = re.sub(r"<think>.*?</think>", "", msg.get("content") or "", flags=re.S)
    m = re.search(r"\{.*\}", text, re.S)
    if not m: sys.exit("Kimi did not return JSON (see data\\_last_reply.json). finish_reason: " + str(ch.get("finish_reason")))
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError as e:
        sys.exit(f"Kimi's JSON could not be read ({e}); see data\\_last_reply.json")


def ask_json(prompt, key, images=None, max_tokens=6000, temperature=0.4, timeout=240, attempts=6):
    """Send the prompt (and images, if any). Returns (dict, saw_image)."""
    print(f"  asking {cfg.MODEL} ...")
    if images and cfg.PROVIDER == "deepseek":
        print("  DeepSeek takes text only; images are not sent"); images = None
    if images:
        content = [{"type": "text", "text": prompt}] + [{"type": "image_url", "image_url": {"url": u}} for u in images]
        try:
            return _parse(_post(key, content, max_tokens, temperature, timeout, attempts)), True
        except RuntimeError as e:
            print(f"  image not accepted ({str(e)[:120]}); sending text only")
    try:
        return _parse(_post(key, prompt, max_tokens, temperature, timeout, attempts)), False
    except RuntimeError as e:
        sys.exit(f"NVIDIA API error: {e}")


# ---------------------------------------------------------------- logos
def trimmed_logo(path):
    """Copy of the logo with blank (transparent or white) margins removed, cached in data\\_cache."""
    from PIL import Image, ImageChops
    cache = os.path.join(cfg.folder("saved_json_dir"), "_cache"); os.makedirs(cache, exist_ok=True)
    out = os.path.join(cache, "trim_" + os.path.splitext(os.path.basename(path))[0] + ".png")
    if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(path): return out
    im = Image.open(path).convert("RGBA")
    alpha_box = im.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    flat = Image.new("RGB", im.size, "white"); flat.paste(im, mask=im.getchannel("A"))
    white_box = ImageChops.difference(flat, Image.new("RGB", im.size, "white")).convert("L").point(lambda v: 255 if v > 24 else 0).getbbox()
    boxes = [b for b in (alpha_box, white_box) if b]
    if boxes:
        box = (max(b[0] for b in boxes), max(b[1] for b in boxes), min(b[2] for b in boxes), min(b[3] for b in boxes))
        pad = int(0.03 * max(box[2] - box[0], box[3] - box[1]))
        box = (max(0, box[0] - pad), max(0, box[1] - pad), min(im.width, box[2] + pad), min(im.height, box[3] + pad))
        im = im.crop(box)
    im.save(out); return out

