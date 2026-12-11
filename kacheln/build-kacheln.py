#!/usr/bin/env python3
"""Erzeugt index.html (Kachel-Version) aus dem Original /Users/waswer/dokumente-site/index.html.

Jede Tab-Sektion wird eine self-contained Kachel:
  - Abstract, Audio-Karten, PDF-Viewer, Infografiken, Quellen bleiben unverändert
  - Mehrsprachige Kacheln: DE/EN als Subtabs in der Kachel (Deutsch = Standard)
  - Einsprachige Kacheln: Inhalt direkt, ohne Tab-Leiste
  - Quellen-Chips aus der Tab-Navigation werden Kachel-Badges
  - Anordnung folgt der Tab-Reihenfolge des Originals
"""

import re
from pathlib import Path

SRC = Path("/Users/waswer/dokumente-site/index.html")
DST = Path(__file__).parent / "index.html"

src = SRC.read_text(encoding="utf-8")

# ---------- 1. Tab-Reihenfolge + Chips aus der Navigation ----------
GROUPS = {}   # id -> css-Klasse für Akzentfarbe
CHIPS = {}    # id -> Liste von Quellen-Chip-Texten
for m in re.finditer(r'<button class="([^"]*)"[^>]*data-work="([^"]+)"(.*?)</button>', src, re.S):
    cls, wid, body = m.groups()
    group = ""
    if "grp-a" in cls:
        group = "grp-a"
    elif "grp-indigo" in cls:
        group = "grp-indigo"
    GROUPS[wid] = group
    chips = []
    for c in re.findall(r'<span class="tab-src">(.*?)</span>', body, re.S):
        text = re.sub(r"<svg.*?</svg>", "", c, flags=re.S).strip()
        if text:
            chips.append(text)
    CHIPS[wid] = chips

tab_order = list(dict.fromkeys(re.findall(r'data-work="([^"]+)"', src)))

tab_order = list(dict.fromkeys(re.findall(r'data-work="([^"]+)"', src)))

# ---------- 1b. Zusätzliche Kacheln (lokal, nicht im Original) ----------
# Sektionen liegen als eigene HTML-Dateien im Unterordner extra/,
# Metadaten (Badges, Akzentfarbe) hier:
EXTRA_META = {
    "thermodynamik-information": {
        "chips": ["Thermodynamik & Information", "Tai Chi"],
        "group": "grp-a",
    },
    "pedro-vieira-qft": {
        "chips": ["Pedro Vieira (YouTube)", "Quantum Field Theory"],
        "group": "grp-a",
    },
    "pedro-vieira-hologramm": {
        "chips": ["Pedro Vieira (YouTube)", "Holographie & AdS/CFT"],
        "group": "grp-a",
    },
}

# ---------- 1c. Ausgeblendete Kacheln ----------
# Diese Werke werden in der Kachel-UI nicht angezeigt (Kachel + Navi-Link)
HIDDEN_TILES = {"dssu", "fundamental-energy", "energy-process"}

# ---------- 2. Sektionen aus <main> ----------
main = src[src.index("<main>") + len("<main>"): src.index("</main>")]

sections = {}
for m in re.finditer(r'<section class="work[^"]*" id="([^"]+)">(.*?)</section>', main, re.S):
    sections[m.group(1)] = m.group(2)

# Extra-Sektionen aus extra/*.html laden
EXTRA_DIR = Path(__file__).parent / "extra"
for wid, meta in EXTRA_META.items():
    f = EXTRA_DIR / f"{wid}.html"
    if f.exists():
        sections[wid] = f.read_text(encoding="utf-8")
        CHIPS[wid] = meta["chips"]
        GROUPS[wid] = meta["group"]
        tab_order.append(wid)
    else:
        print(f"WARNUNG: {f} fehlt")

tab_order = [w for w in tab_order if w not in HIDDEN_TILES]

# Gruppend-Übersteuerung: Werk in anderen Block legen (Farbe + Navi)
GROUP_OVERRIDE = {"heartsutra": ""}   # Heart Sutra -> Block 2 (Buddhismus)
for _w, _g in GROUP_OVERRIDE.items():
    GROUPS[_w] = _g


DIV_RE = re.compile(r'<div\b[^>]*>|</div>')
PANEL_RE = re.compile(r'<div class="lang-panel(?: active)?" data-lang="(\w+)">')

INHALT_LABEL = {"de": "Inhalt anzeigen", "en": "Show contents"}


def extract_top_level_sources(html: str):
    """Entfernt Sektions-Quellenbloecke (ausserhalb der Sprachbloecke) und
    liefert sie als String zurueck (leer, wenn keine gefunden)."""
    out = []
    i = 0
    found = ""
    while i < len(html):
        m = re.search(r'<div class="sources">', html[i:])
        if not m:
            out.append(html[i:])
            break
        start = i + m.start()
        out.append(html[i:start])
        # passendes </div> per Tiefe suchen
        depth = 0
        end = len(html)
        for t in DIV_RE.finditer(html, start):
            if t.group(0).startswith("<div"):
                depth += 1
            else:
                depth -= 1
                if depth == 0:
                    end = t.end()
                    break
        found += html[start:end] + "\n"
        i = end
    return "".join(out), found


def wrap_inhalt(block_html: str, lang: str) -> str:
    """Klappt in einem Sprachblock alles unterhalb des Abstracts ein."""
    label = INHALT_LABEL.get(lang, INHALT_LABEL["en"])
    m = re.search(r'(<div class="abstract">.*?</div>\s*)', block_html, re.S)
    if not m:
        return block_html
    rest = block_html[m.end():]
    wrapped = (f'<details class="tile-inhalt">\n'
               f'<summary>{label}</summary>\n'
               f'<div class="tile-inhalt-body">\n{rest}  </div>\n'
               f'</details>')
    return block_html[:m.end()] + wrapped


def wrap_inhalt_plain(section_html: str) -> str:
    """Für Sektionen ohne Sprachblöcke: alles unter dem Abstract einklappen."""
    m = re.search(r'(<div class="abstract">.*?</div>\s*)', section_html, re.S)
    if not m:
        return section_html
    rest = section_html[m.end():]
    return (section_html[:m.end()]
            + f'<details class="tile-inhalt">\n'
            f'<summary>{INHALT_LABEL["de"]}</summary>\n'
            f'<div class="tile-inhalt-body">\n{rest}  </div>\n'
            f'</details>')


def split_lang_blocks(s):
    """Zerlegt Sektionen in Textteile und vollständige lang-panel-Blöcke."""
    parts = []
    i = 0
    while i < len(s):
        m = PANEL_RE.search(s, i)
        if not m:
            parts.append(("text", None, s[i:]))
            break
        parts.append(("text", None, s[i:m.start()]))
        lang = m.group(1)
        depth = 0
        end = len(s)
        for t in DIV_RE.finditer(s, m.start()):
            if t.group(0).startswith("<div"):
                depth += 1
            else:
                depth -= 1
                if depth == 0:
                    end = t.end()
                    break
        parts.append(("block", lang, s[m.start():end]))
        i = end
    return parts


def rebuild_section(section_html: str, wid: str) -> str:
    s = section_html
    # a) offensichtlich kaputte Links aus dem Original fixen
    s = s.replace('href="list/orderly-chaos/', 'href="assets/orderly-chaos/')

    # a2) Asset-Pfade ins uebergeordnete assets/-Verzeichnis zeigen lassen
    #     (assets-local bleibt unberuehrt, da dort "assets" nicht von "/" gefolgt wird)
    s = s.replace('src="assets/', 'src="../assets/')
    s = s.replace('href="assets/', 'href="../assets/')

    # b) Sprach-Tabs (die oberen Reiter) entfernen
    s = re.sub(r'\s*<div class="lang-tabs" data-tabs="[^"]+">.*?</div>\n?', "\n", s, flags=re.S)

    # c) Sektion in Text + Sprachblöcke zerlegen
    parts = split_lang_blocks(s)
    blocks = [(lang, html) for kind, lang, html in parts if kind == "block"]

    # c0) Quellen, die hinter den Sprachblöcken auf Sektionsebene liegen,
    #     in jeden Sprachblock uebernehmen, damit sie hinter "Inhalt anzeigen"
    #     landen (wie bei den anderen Kacheln)
    shared_sources = ""
    if blocks:
        fixed_parts = []
        for kind, lang, html in parts:
            if kind == "text":
                html, found = extract_top_level_sources(html)
                if found:
                    shared_sources += found
            fixed_parts.append((kind, lang, html))
        parts = fixed_parts

    multi = len(blocks) > 1
    if multi:
        # Deutsch zuerst, als Standard aktiv
        blocks.sort(key=lambda b: 0 if b[0] == "de" else 1)

    out = []
    for kind, lang, html in parts:
        if kind == "text":
            out.append(html)
        else:
            active = " active" if (not multi or lang == "de") else ""
            html = re.sub(r'^\s*<div class="lang-panel(?: active)?" data-lang="\w+">',
                          f'<div class="lang-block lang-{lang}{active}" data-lang="{lang}">',
                          html, count=1)
            if shared_sources:
                # Quellen vor das schliessende </div> des Sprachblocks setzen
                stripped = html.rstrip()
                idx = stripped.rfind("</div>")
                html = stripped[:idx] + shared_sources + stripped[idx:]
            html = wrap_inhalt(html, lang)
            out.append(html)
    s = "".join(out)

    # Sektionen ohne Sprachblöcke: alles unter dem Abstract einklappen
    if not blocks:
        s = wrap_inhalt_plain(s)

    # d) bei mehrsprachigen Kacheln Subtab-Leiste vor den ersten Sprachblock
    if multi:
        bar = '<div class="lang-subtabs">\n'
        for lang, _ in blocks:
            label = "Deutsch" if lang == "de" else "English"
            act = " active" if lang == "de" else ""
            bar += f'  <button class="subtab{act}" data-lang="{lang}">{label}</button>\n'
        bar += "</div>\n"
        s = re.sub(r'(<div class="lang-block lang-de)', bar + r'\1', s, count=1)

    # e) Kachel-Header: Badges aus den Tab-Chips
    badges = ""
    if CHIPS.get(wid):
        items = "".join(f'<span class="badge">{c}</span>' for c in CHIPS[wid])
        badges = f'<div class="badges">{items}</div>'

    # f) Kachel-Wrapper
    group_cls = (GROUPS.get(wid, "") + (" multi-lang" if multi else "")).strip()
    return f'<article class="kachel {group_cls}" id="tile-{wid}">\n{badges}\n{s}\n</article>'


tiles = {wid: rebuild_section(sections[wid], wid) for wid in tab_order if wid in sections}

missing = [w for w in tab_order if w not in sections]
if missing:
    print("WARNUNG, keine Sektion gefunden für:", missing)

# ---------- 3. Sprungnavi (nach Gruppen sortiert: Physik, Buddhismus, Tai Chi) ----------
# Links, die innerhalb ihres Naviblocks nach hinten rücken
NAV_TAIL = {"heat", "inventing-temperature"}

def group_rank(wid):
    g = GROUPS.get(wid, "")
    if g == "grp-a":
        return 0      # Physik-Papers
    if g == "":
        return 1      # Buddhismus / Quelltexte
    return 2          # Tai Chi & Qigong

# Gezielte Positionen innerhalb des eigenen Naviblocks (1-basiert)
NAV_POSITION = {"dzogchen": 2, "heartsutra": 1, "self-evidencing-agent": 8, "p-versus-np": 9}   # 2.2, 2.1; Block 1: Self-Evidencing -> 8, P vs. NP -> 9

nav_order = [w for w in tab_order if w in sections]  # Kacheln bleiben unsortiert
nav_order = sorted(nav_order, key=lambda w: (group_rank(w), 1 if w in NAV_TAIL else 0))

# Positionswünsche anwenden: Element aus dem Block nehmen, an neuer Stelle einfuegen
for wid, pos in sorted(NAV_POSITION.items(), key=lambda kv: -kv[1]):   # absteigend: Einschieben verschiebt niedrigere Positionen nicht
    if wid not in nav_order:
        continue
    nav_order.remove(wid)
    g = group_rank(wid)
    start = next(i for i, w in enumerate(nav_order) if group_rank(w) == g)
    nav_order.insert(start + pos - 1, wid)

nav_blocks = {0: [], 1: [], 2: []}   # 0=Physik, 1=Buddhismus, 2=Tai Chi
for wid in nav_order:
    if wid not in sections:
        continue
    title_m = re.search(r"<h2>(.*?)</h2>", sections[wid], re.S)
    title = title_m.group(1) if title_m else wid
    title = re.sub(r"<span[^>]*>.*?</span>", "", title, flags=re.S).strip()
    blk = group_rank(wid)
    nav_blocks[blk].append(f'<a href="#tile-{wid}" class="nav-{GROUPS.get(wid) or "none"}">{title}</a>')
tile_nav = "\n".join(
    '<div class="nav-subkachel nav-sub-' + {0: 'a', 1: 'none', 2: 'indigo'}[blk] + '">\n'
    + '<div class="nav-chips">\n' + "\n".join(items) + '\n</div>\n</div>'
    for blk, items in nav_blocks.items() if items
)

# ---------- 4. Subtab-Logik ----------
subtab_js = """
// Subtabs innerhalb der Kacheln
document.querySelectorAll('.lang-subtabs').forEach(function (bar) {
  bar.addEventListener('click', function (e) {
    var btn = e.target.closest('.subtab');
    if (!btn) return;
    var kachel = bar.closest('.kachel');
    var lang = btn.dataset.lang;
    bar.querySelectorAll('.subtab').forEach(function (b) { b.classList.toggle('active', b === btn); });
    kachel.querySelectorAll('.lang-block').forEach(function (p) {
      p.classList.toggle('active', p.dataset.lang === lang);
    });
  });
});

// „Link kopieren"-Button pro Kachel: Direktlink auf die Kachel in die Zwischenablage
document.querySelectorAll('.kachel').forEach(function (kachel) {
  var btn = document.createElement('button');
  btn.className = 'copy-link';
  btn.type = 'button';
  btn.textContent = '🔗 Link kopieren';
  btn.title = 'Direktlink auf diese Kachel kopieren';
  btn.addEventListener('click', function () {
    var url = location.href.split('#')[0] + '#' + kachel.id;
    var done = function () {
      btn.textContent = '✓ Kopiert!';
      setTimeout(function () { btn.textContent = '🔗 Link kopieren'; }, 1600);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(done, function () { fallback(); });
    } else {
      fallback();
    }
    function fallback() {
      var tmp = document.createElement('textarea');
      tmp.value = url;
      document.body.appendChild(tmp);
      tmp.select();
      try { document.execCommand('copy'); done(); } catch (err) { window.prompt('Direktlink:', url); }
      document.body.removeChild(tmp);
    }
  });
  kachel.querySelector('.badges')
    ? kachel.querySelector('.badges').appendChild(btn)
    : kachel.insertBefore(btn, kachel.querySelector('.lang-subtabs') || kachel.firstElementChild.nextSibling);
});

// Schriftgröße: A− / A+ (Stufen, in localStorage gemerkt)
(function () {
  var STEPS = [0.8, 0.9, 1, 1.1, 1.25, 1.4, 1.6];
  var KEY = 'font-scale-step';
  var minus = document.getElementById('font-minus');
  var plus = document.getElementById('font-plus');
  var i = parseInt(localStorage.getItem(KEY), 10);
  if (isNaN(i) || i < 0 || i >= STEPS.length) i = 2;
  function apply() {
    document.documentElement.style.fontSize = (STEPS[i] * 100) + '%';
    minus.disabled = (i === 0);
    plus.disabled = (i === STEPS.length - 1);
  }
  minus.addEventListener('click', function () { if (i > 0) { i--; apply(); try { localStorage.setItem(KEY, i); } catch (e) {} } });
  plus.addEventListener('click', function () { if (i < STEPS.length - 1) { i++; apply(); try { localStorage.setItem(KEY, i); } catch (e) {} } });
  apply();
})();

"""

html = f"""<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Texte &amp; Vorträge – Kacheln</title>
<link rel="stylesheet" href="style.css">
</head>
<body>

<div class="font-controls" role="group" aria-label="Schriftgröße anpassen">
  <button id="font-minus" type="button" aria-label="Schrift verkleinern" title="Schrift verkleinern">A−</button>
  <button id="font-plus" type="button" aria-label="Schrift vergrößern" title="Schrift vergrößern">A+</button>
</div>

<header class="site-header">
  <h1>Texte &amp; Vorträge</h1>
</header>

<nav class="tile-nav">
{tile_nav}
</nav>

<main class="kacheln">
{chr(10).join(tiles[w] for w in tab_order if w in sections)}
</main>

<footer class="site-footer">
  <p>Alle Inhalte nur zur nicht-kommerziellen Nutzung. Quellen sind namentlich genannt, nicht hochgeladen.</p>
  <p class="credit">Erstellt von Marc mit NotebookLM.</p>
</footer>

<script>
{subtab_js}
</script>

</body>
</html>
"""

DST.write_text(html, encoding="utf-8")
print(f"OK: {DST} ({len(tab_order)} Kacheln)")
