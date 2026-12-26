#!/usr/bin/env python3
"""Free-form poster: Kimi (DeepInfra key) draws the whole poster as SVG; this script renders it to PNG.

Unlike make_design_poster.py (fixed layouts and 3 themes), Kimi designs everything here, so each poster can look new.
  python make_svg_poster.py --brief prompts/xmas_newyear_2027.txt --out output/posters/xmas_newyear_2027
Key: keys/deepinfra.json (never printed). The logo is put in afterwards where Kimi wrote href="LOGO".
Rendering: headless Google Chrome on the local SVG file (no network), own temp profile.
"""
import argparse, base64, json, re, subprocess, tempfile, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
SYSTEM = ("You are an award-winning poster designer who writes hand-made SVG. Reply with ONE complete <svg> element only, "
          "no markdown, no explanation. Use only SVG shapes, gradients, filters, paths and <text>; no external images or fonts "
          "except <image href=\"LOGO\" .../> for the logo. Fonts: use font-family lists that exist on a Mac, e.g. "
          "'Didot, Georgia, serif', 'Avenir Next, Helvetica, sans-serif', 'Snell Roundhand, cursive'. Every text must fit "
          "inside the canvas with margin; never let text overlap other text.")


def ask_kimi(brief: str, w: int, h: int) -> tuple[str, dict]:
    k = json.loads((HERE / "keys/deepinfra.json").read_text())
    body = {"model": k["model"], "max_tokens": 60000, "temperature": 0.9,
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": f"{brief}\n\nCanvas: width=\"{w}\" height=\"{h}\" viewBox=\"0 0 {w} {h}\"."}]}
    req = urllib.request.Request(k["api_url"], data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {k['api_key']}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        d = json.loads(r.read())
    text = d["choices"][0]["message"]["content"] or ""
    (HERE / "logs" / f"svg_reply_{time.strftime('%Y%m%d_%H%M%S')}.txt").write_text(text)
    u = d.get("usage", {})
    print("finish:", d["choices"][0].get("finish_reason"), "usage:", u)
    m = re.search(r"<svg\b.*</svg>", text, re.S)
    if not m:
        raise SystemExit("Kimi did not return a complete <svg> (reply saved in logs/)")
    return m.group(0), d.get("usage", {})


def render(svg_path: Path, png_path: Path, w: int, h: int):
    html = svg_path.with_suffix(".html")
    html.write_text(f"<html><body style='margin:0'><img src='{svg_path.name}' width='{w}' height='{h}'></body></html>")
    with tempfile.TemporaryDirectory() as prof:
        subprocess.run([CHROME, "--headless=new", f"--user-data-dir={prof}", "--hide-scrollbars", "--disable-gpu",
                        f"--window-size={w},{h}", f"--screenshot={png_path}", html.as_uri()],
                       check=True, capture_output=True, timeout=120)
    html.unlink()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--brief", required=True)
    ap.add_argument("--out", required=True, help="path without extension")
    ap.add_argument("--size", default="1080x1350")
    ap.add_argument("--logo", default="shared/logos/placementhub_logo_clear.png")
    ap.add_argument("--from-svg", help="re-render a saved SVG, no API call")
    a = ap.parse_args()
    w, h = map(int, a.size.split("x"))
    out = HERE / f"{a.out}_{time.strftime('%H-%M')}"
    out.parent.mkdir(parents=True, exist_ok=True)
    if a.from_svg:
        svg = Path(a.from_svg).read_text()
    else:
        t0 = time.time()
        svg, usage = ask_kimi((HERE / a.brief).read_text(), w, h)
        inp, outp = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
        print(f"Kimi reply in {time.time()-t0:.0f}s, tokens in {inp} / out {outp}, "
              f"cost about ${inp*1.90/1e6 + outp*9.50/1e6:.3f} (DeepInfra $1.90 / $9.50 per 1M)")
    (out.parent / f"{out.name}_raw.svg").write_text(svg)
    logo = base64.b64encode((HERE / a.logo).read_bytes()).decode()
    svg = re.sub(r'(href|xlink:href)="LOGO"', f'href="data:image/png;base64,{logo}"', svg)
    svg_path = out.with_suffix(".svg"); svg_path.write_text(svg)
    render(svg_path, out.with_suffix(".png"), w, h)
    print("poster:", out.with_suffix(".png"))


if __name__ == "__main__":
    main()
