"""Build presentation/fake-the-crowd-talk.html: the talk as one file that opens offline from a laptop.

  python presentation/make_offline.py      (needs internet once, to embed the Geist font)

index.html is the deck as published on claude.ai, which adds the page wrapper itself; this adds the wrapper
(doctype, charset, viewport) and swaps the Google Fonts link for the font files embedded as data URIs.
"""
import base64, re
from pathlib import Path

import requests

HERE = Path(__file__).parent
SRC, OUT = HERE / "index.html", HERE / "fake-the-crowd-talk.html"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}

html = SRC.read_text(encoding="utf-8")
link = re.search(r'<link rel="stylesheet" href="(https://fonts\.googleapis\.com/[^"]+)">', html)
css = requests.get(link.group(1).replace("&amp;", "&"), headers=UA, timeout=30).text
faces = []
for block in re.findall(r"/\* ([\w-]+) \*/\s*(@font-face \{.*?\})", css, re.S):
    subset, face = block
    if subset not in ("latin", "latin-ext"):  # the deck's text is all Latin; skip Cyrillic, Greek, Vietnamese
        continue
    url = re.search(r"url\((https://[^)]+)\)", face).group(1)
    data = base64.b64encode(requests.get(url, headers=UA, timeout=30).content).decode()
    faces.append(face.replace(url, f"data:font/woff2;base64,{data}"))
assert faces, "no Latin font faces found"

html = html.replace('<link rel="preconnect" href="https://fonts.googleapis.com">\n', "")
html = html.replace(link.group(0), "<style>\n" + "\n".join(faces) + "\n</style>")
OUT.write_text('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
               '<meta name="viewport" content="width=device-width, initial-scale=1">\n</head>\n<body>\n'
               + html + "\n</body>\n</html>\n", encoding="utf-8")
print(f"wrote {OUT.name}: {OUT.stat().st_size / 1024:.0f} KB, {len(faces)} embedded font faces")
