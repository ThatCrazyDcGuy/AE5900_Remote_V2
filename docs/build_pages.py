#!/usr/bin/env python3
"""Baut die GitHub-Pages-Seite (Ordner docs/) aus den Markdown-Dateien des Projekts.

Aufruf im Projektordner:   python3 docs/build_pages.py
Voraussetzung:             pip install markdown     (oder: sudo apt install python3-markdown)

Die Landing-Seiten (index.html) stehen unten als Text im Skript. Alle anderen Seiten entstehen aus README*.md,
CHANGELOG*.md, DIGIMODES_*.md usw. Nach jeder Aenderung an diesen Dateien das Skript neu laufen lassen,
dann docs/ committen. Die Dateien in docs/ nicht von Hand aendern - sie werden ueberschrieben.
"""
import datetime, html, os, re, sys
try:
    import markdown
except ImportError:
    sys.exit("Das Python-Modul 'markdown' fehlt:  pip install markdown   (oder: sudo apt install python3-markdown)")

BASE = "https://thatcrazydcguy.github.io/AE5900_Remote_V2/"
GITHUB = "https://github.com/ThatCrazyDcGuy/AE5900_Remote_V2"
RAW = "https://raw.githubusercontent.com/ThatCrazyDcGuy/AE5900_Remote_V2/main/"
YT_CHANNEL = "https://www.youtube.com/@MarioThatCrazyDcGuy"
YT_VIDEO = "https://www.youtube.com/watch?v=0-UP0ARVENU"
YT_THUMB = "https://img.youtube.com/vi/0-UP0ARVENU/0.jpg"
OGIMG = RAW + "pictures/webui_last.jpg"
GOOGLE_VERIFY = "e5HdA0WSbvDCtP8jus-OEWLftUku1wOvwFT7ouOSsWY"   # Search Console; leer lassen = kein Tag

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TODAY = datetime.date.today().isoformat()

# Dokument -> (Menuetext EN, Menuetext DE); README zuerst
DOCS = [
    ("README", "Manual", "Anleitung"),
    ("DIGIMODES_INTERN", "Built-in digimodes", "Eingebaute Digimodes"),
    ("DIGIMODES_EXTERN", "External digimode programs", "Externe Digimode-Programme"),
    ("AUDIOSETUP", "Audio setup", "Audio-Einrichtung"),
    ("SSBPOWER", "SSB power", "SSB-Leistung"),
    ("SMETER", "S-meter", "S-Meter"),
    ("BTSMETER", "Bluetooth S-meter", "Bluetooth-S-Meter"),
    ("HAMLIBOWRX", "Hamlib / OpenWebRX", "Hamlib / OpenWebRX"),
    ("TRSWITCH", "T/R switch", "T/R-Umschalter"),
    ("CHANGELOG", "Changelog", "Changelog"),
]
EXTRA_EN = [("partlist", "Parts list", "Teileliste")]   # nur eine Sprache


def slug(name):
    return name.lower().replace("_", "-")

def src_file(name, lang):
    if name == "partlist":
        return os.path.join(ROOT, "partlist.md") if lang == "en" else None
    p = os.path.join(ROOT, name + ("_DE" if lang == "de" else "") + ".md")
    return p if os.path.exists(p) else None

# ---------------------------------------------------------------- Links umbiegen
NAME_RE = "|".join(sorted([d[0] for d in DOCS] + [e[0] for e in EXTRA_EN], key=len, reverse=True))
LINK_RE = re.compile(r'(href|src)="((?:%s/blob/main/|\./)?(%s)(_DE)?\.md(#[^"]*)?)"' % (re.escape(GITHUB), NAME_RE), re.I)
PIC_RE = re.compile(r'(src|href)="(?:/)?(pictures/[^"]+)"')

def fix_links(htm, lang):
    def link(m):
        attr, _, name, de, anchor = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5) or ""
        name = name.upper() if name.lower() != "partlist" else "partlist"
        target_lang = "de" if de else "en"
        if target_lang == lang:
            return '%s="%s.html%s"' % (attr, slug(name), anchor)
        return '%s="../%s/%s.html%s"' % (attr, target_lang, slug(name), anchor)
    htm = LINK_RE.sub(link, htm)
    htm = PIC_RE.sub(lambda m: '%s="%s%s"' % (m.group(1), RAW, m.group(2)), htm)
    htm = htm.replace('<img ', '<img loading="lazy" ')
    return htm

# ---------------------------------------------------------------- Seitenrahmen
CSS = """
:root{--bg:#121212;--card:#1e1e1e;--line:#333;--tx:#ddd;--dim:#999;--ac:#33ff66;--ac2:#3399ff}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--tx);font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--ac2)} a:hover{color:#7cc0ff}
header.top{position:sticky;top:0;z-index:5;background:#0c0c0cf0;border-bottom:1px solid var(--line);backdrop-filter:blur(6px)}
.bar{max-width:1000px;margin:0 auto;padding:8px 14px;display:flex;flex-wrap:wrap;gap:6px 16px;align-items:center}
.bar .brand{font-family:ui-monospace,Menlo,Consolas,monospace;color:var(--ac);font-weight:bold;text-decoration:none;margin-right:auto}
.bar a.nav{color:var(--tx);text-decoration:none;font-size:.92em}
.bar a.nav:hover{color:var(--ac)}
.bar a.lang{border:1px solid var(--line);border-radius:6px;padding:1px 8px;font-size:.85em}
main{max-width:1000px;margin:0 auto;padding:18px 14px 40px}
.hero{padding:26px 0 10px}
.hero h1{font-size:clamp(1.7em,5vw,2.5em);line-height:1.2;margin:0 0 .3em;color:#fff}
.hero h1 span{color:var(--ac)}
.hero p.lead{font-size:1.15em;color:#ccc;max-width:46em}
.btns{display:flex;flex-wrap:wrap;gap:10px;margin:18px 0}
.btn{display:inline-block;padding:10px 18px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:#fff;text-decoration:none;font-weight:600}
.btn.pri{background:#0a5c26;border-color:#1f9d4b}
.btn:hover{border-color:var(--ac);color:#fff}
.tags{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 0;padding:0;list-style:none}
.tags li{font-size:.8em;background:#1a2a20;border:1px solid #234a30;color:#9be8b0;border-radius:999px;padding:2px 10px}
section{margin:34px 0}
h2{border-bottom:1px solid var(--line);padding-bottom:6px;margin-top:0;color:#fff}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.card h3{margin:0 0 4px;font-size:1.02em;color:var(--ac)}
.card p{margin:0;color:#c8c8c8;font-size:.94em}
.shot{display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start}
.shot img{max-width:100%;border-radius:10px;border:1px solid var(--line)}
.shot .phone{width:260px}
.video{display:block;position:relative;max-width:480px}
.video img{width:100%;border-radius:10px;border:1px solid var(--line);display:block}
.video span{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-size:3em;color:#fff;text-shadow:0 0 12px #000}
.warn{border-left:3px solid #cc8800;background:#241c0a;padding:10px 14px;border-radius:0 8px 8px 0}
pre,code{font-family:ui-monospace,Menlo,Consolas,monospace}
code{background:#262626;padding:1px 5px;border-radius:4px;font-size:.92em}
pre{background:#0a0a0a;border:1px solid var(--line);border-radius:8px;padding:12px;overflow-x:auto}
pre code{background:none;padding:0}
.doclist{columns:2 260px;padding-left:18px}
table{border-collapse:collapse;display:block;overflow-x:auto;max-width:100%}
th,td{border:1px solid var(--line);padding:5px 9px;vertical-align:top}
th{background:#1c1c1c}
article img{max-width:100%;height:auto}
article h1{color:#fff} article h2,article h3{color:#eee}
blockquote{margin:1em 0;border-left:3px solid var(--ac2);padding:2px 14px;background:#171c22;border-radius:0 8px 8px 0}
footer{max-width:1000px;margin:0 auto;padding:18px 14px 40px;border-top:1px solid var(--line);color:var(--dim);font-size:.88em}
footer a{color:var(--dim)}
"""

T = {
 "en": dict(home="Home", more="More", gh="GitHub", yt="YouTube", other_label="Deutsch", other_hl="de", home_href="index.html",
            foot="Open project by an amateur for amateurs, MIT licence, no warranty. Check the radio rules of your country before use.",
            lic="MIT licence"),
 "de": dict(home="Start", more="Mehr", gh="GitHub", yt="YouTube", other_label="English", other_hl="en", home_href="index.html",
            foot="Offenes Projekt von einem Funkamateur für Funkamateure, MIT-Lizenz, keine Gewährleistung. Vor der Nutzung die Funkregeln des eigenen Landes prüfen.",
            lic="MIT-Lizenz"),
}

def page(lang, title, desc, body, rel, canon_path, alt_path, depth, jsonld="", noindex=False):
    """rel = Praefix zum Seitenwurzelordner (z. B. '' oder '../'), depth fuer css/Navigation."""
    t = T[lang]
    nav = []
    nav.append('<a class="nav" href="%s">%s</a>' % (rel + ("index.html" if lang == "en" else "de/index.html"), t["home"]))
    for name, en, de in DOCS[:3]:
        if src_file(name, lang):
            nav.append('<a class="nav" href="%s%s/%s.html">%s</a>' % (rel, lang, slug(name), de if lang == "de" else en))
    nav.append('<a class="nav" href="%s%s/changelog.html">Changelog</a>' % (rel, lang))
    nav.append('<a class="nav" href="%s">%s</a>' % (GITHUB, t["gh"]))
    nav.append('<a class="nav" href="%s">%s</a>' % (YT_CHANNEL, t["yt"]))
    nav.append('<a class="nav lang" hreflang="%s" href="%s">%s</a>' % (t["other_hl"], alt_path, t["other_label"]))
    canon = BASE + ("" if canon_path == "index.html" else canon_path)
    alts = ""
    if alt_path_abs(alt_path, rel, canon_path):
        a_en, a_de = (canon_path, alt_abs(canon_path, lang)) if lang == "en" else (alt_abs(canon_path, lang), canon_path)
        a_en = "" if a_en == "index.html" else a_en
        alts = '<link rel="alternate" hreflang="en" href="%s%s"><link rel="alternate" hreflang="de" href="%s%s">' % (BASE, a_en, BASE, a_de)
    return """<!doctype html>
<html lang="%(lang)s"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>%(title)s</title>
<meta name="description" content="%(desc)s">
%(robots)s<link rel="canonical" href="%(canon)s">%(alts)s
<meta property="og:type" content="website"><meta property="og:title" content="%(title)s">
<meta property="og:description" content="%(desc)s"><meta property="og:url" content="%(canon)s">
<meta property="og:image" content="%(og)s"><meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#121212">
%(gverify)s<link rel="stylesheet" href="%(rel)sstyle.css">
%(jsonld)s</head><body>
<header class="top"><div class="bar"><a class="brand" href="%(rel)s%(home)s">AE5900&nbsp;Remote</a>%(nav)s</div></header>
<main>%(body)s</main>
<footer>%(foot)s <a href="%(gh)s/blob/main/LICENSE">%(lic)s</a> · <a href="%(gh)s">GitHub</a> · <a href="%(yt)s">YouTube</a></footer>
</body></html>
""" % dict(lang=lang, title=html.escape(title), desc=html.escape(desc, quote=True), canon=canon, alts=alts, og=OGIMG, rel=rel,
           home=("index.html" if lang == "en" else "de/index.html"), nav="".join(nav), body=body, foot=t["foot"], lic=t["lic"],
           gh=GITHUB, yt=YT_CHANNEL, jsonld=jsonld, gverify=('<meta name="google-site-verification" content="%s">\n' % GOOGLE_VERIFY if GOOGLE_VERIFY else ""), robots=('<meta name="robots" content="noindex">' if noindex else ""))

def alt_path_abs(alt_path, rel, canon_path):
    return bool(alt_path) and not alt_path.endswith("index.html#") 

def alt_abs(canon_path, lang):
    """absoluter Pfad der Gegen-Sprachseite relativ zur Seitenwurzel"""
    if canon_path in ("", "index.html"):
        return "de/index.html"
    if canon_path == "de/index.html":
        return "index.html"
    head, tail = canon_path.split("/", 1)
    return ("de/" if head == "en" else "en/") + tail

# ---------------------------------------------------------------- Landing-Seiten
JSONLD = """<script type="application/ld+json">{"@context":"https://schema.org","@type":"SoftwareSourceCode","name":"AE5900 Remote Control V2","description":"%s","codeRepository":"%s","programmingLanguage":["Python","JavaScript"],"license":"https://opensource.org/licenses/MIT","author":{"@type":"Person","name":"Mario"},"url":"%s"}</script>
"""

LAND = {
"en": dict(
 title="AE5900 Remote – web remote control for the Albrecht AE-5900 CB radio",
 desc="Open-source web remote control for the Albrecht AE-5900 CB radio on a Raspberry Pi: browser UI for phone and PC, live audio, built-in FT8, PSK31, CW, RTTY, SSTV and FreeDV with RADE V2, logbook, Hamlib.",
 h1='Control your <span>AE-5900</span> from any browser',
 lead="A free web interface for the Albrecht AE-5900 CB radio. It runs on a Raspberry Pi next to the radio and gives you channel, mode, squelch, scan, VFO, live audio and transmit from a phone, tablet or PC, plus digital modes without extra programs.",
 b1="Get started", b2="Watch the video", b3="Source on GitHub",
 tags=["CB radio", "Albrecht AE-5900", "Raspberry Pi", "remote control", "web interface", "FT8", "PSK31", "FreeDV", "RADE V2", "CW", "RTTY", "SSTV", "Hamlib", "OpenWebRX"],
 feat_h="What it does",
 feats=[
  ("Radio in the browser", "Channels, modes, clarifier, lock, mute, squelch and auto-squelch, scan and multi-channel scan, VFO mode with tuning wheel, radio menu keys, optional camera view."),
  ("Live audio", "Listen to the radio and speak through the browser microphone over your LAN or a VPN. Audio bars and an RF waterfall show what is on the band."),
  ("Built-in digimodes", "FT8, CW, RTTY, PSK31, SSTV and FreeDV (digital voice, optionally RADE V1 and V2) run inside the app. JS8Call and WSJT-X work through the Hamlib interface."),
  ("Logbook", "QSO list on the Pi with CSV and ADIF export. A QSO can be filled in from the current digimode tab."),
  ("Safe to operate", "Password-protected interface, PTT kill switch if the transmitting device disappears, software VOX."),
  ("Works with your tools", "Hamlib/rigctl compatible for flrig, fldigi, grig, OpenWebRX, JS8Call and WSJT-CB. S-meter from an RTL-SDR dongle, OpenWebRX or a Bluetooth ESP32."),
 ],
 shot_h="The interface",
 shot_alt="Screenshot of the AE5900 Remote web interface on a smartphone",
 shot_txt="The web interface on a smartphone. The same page works on tablets and PCs. The video shows more features: Hamlib, a Bluetooth S-meter and the audio functions.",
 start_h="Getting started",
 start_p="You need a Raspberry Pi 3 or newer, a sound card connection and a small interface to the radio (the hardware build with parts list and pictures is in the manual). Then the installer sets up everything:",
 start_more='Details, options and the hardware build: <a href="en/readme.html">read the manual</a>.',
 docs_h="Documentation",
 docs_p="All documents are also available in German.",
 warn_h="Please note",
 warn='Never expose this interface directly to the internet. Use it in your home network or through a VPN such as Tailscale. Depending on your country, remote operation of a radio may be restricted; check the rules that apply to you. This is an open hobby project without any warranty: it can have bugs.',
 yt_h="Video and channel",
 yt_p='More videos about the project are on the <a href="%s">YouTube channel</a>.' % YT_CHANNEL,
),
"de": dict(
 title="AE5900 Remote – Webfernsteuerung für das Albrecht AE-5900 CB-Funkgerät",
 desc="Freie Webfernsteuerung für das Albrecht AE-5900 CB-Funkgerät auf dem Raspberry Pi: Bedienung per Browser am Handy und PC, Live-Audio, eingebaute Digimodes FT8, PSK31, CW, RTTY, SSTV und FreeDV mit RADE V2, Logbuch, Hamlib.",
 h1='Dein <span>AE-5900</span> in jedem Browser',
 lead="Eine freie Weboberfläche für das Albrecht AE-5900 CB-Funkgerät. Sie läuft auf einem Raspberry Pi neben dem Funkgerät und bietet Kanal, Modus, Squelch, Scan, VFO, Live-Audio und Senden von Handy, Tablet oder PC, dazu Digimodes ohne Zusatzprogramme.",
 b1="Loslegen", b2="Video ansehen", b3="Quellcode auf GitHub",
 tags=["CB-Funk", "Albrecht AE-5900", "Raspberry Pi", "Fernsteuerung", "Weboberfläche", "FT8", "PSK31", "FreeDV", "RADE V2", "CW", "RTTY", "SSTV", "Hamlib", "OpenWebRX"],
 feat_h="Was es kann",
 feats=[
  ("Funkgerät im Browser", "Kanäle, Modi, Clarifier, Lock, Mute, Squelch und Auto-Squelch, Scan und Mehrkanal-Scan, VFO-Modus mit Abstimmrad, Menütasten des Geräts, optional Kamerabild."),
  ("Live-Audio", "Das Funkgerät hören und über das Browser-Mikrofon sprechen, im Heimnetz oder per VPN. Audio-Balken und ein HF-Wasserfall zeigen, was auf dem Band los ist."),
  ("Eingebaute Digimodes", "FT8, CW, RTTY, PSK31, SSTV und FreeDV (digitale Sprache, optional RADE V1 und V2) laufen in der App. JS8Call und WSJT-X arbeiten über die Hamlib-Schnittstelle."),
  ("Logbuch", "QSO-Liste auf dem Pi mit CSV- und ADIF-Export. Ein QSO lässt sich aus dem aktuellen Digimode-Tab vorausfüllen."),
  ("Sicher bedienbar", "Passwortgeschützte Oberfläche, PTT-Notaus, wenn das sendende Gerät verschwindet, Software-VOX."),
  ("Passt zu deinen Programmen", "Hamlib/rigctl-kompatibel für flrig, fldigi, grig, OpenWebRX, JS8Call und WSJT-CB. S-Meter über RTL-SDR-Stick, OpenWebRX oder Bluetooth-ESP32."),
 ],
 shot_h="Die Oberfläche",
 shot_alt="Screenshot der AE5900-Remote-Weboberfläche auf einem Smartphone",
 shot_txt="Die Weboberfläche auf einem Smartphone. Dieselbe Seite läuft auch auf Tablet und PC. Das Video zeigt weitere Funktionen: Hamlib, ein Bluetooth-S-Meter und die Audiofunktionen.",
 start_h="Loslegen",
 start_p="Du brauchst einen Raspberry Pi 3 oder neuer, einen Soundkarten-Anschluss und eine kleine Schnittstelle zum Funkgerät (der Hardware-Aufbau mit Teileliste und Bildern steht in der Anleitung). Danach richtet das Installationsskript alles ein:",
 start_more='Details, Optionen und der Hardware-Aufbau: <a href="readme.html">Anleitung lesen</a>.',
 docs_h="Dokumentation",
 docs_p="Alle Dokumente gibt es auch auf Englisch.",
 warn_h="Bitte beachten",
 warn='Diese Oberfläche niemals direkt ins Internet stellen. Nutze sie im Heimnetz oder über ein VPN wie Tailscale. Je nach Land kann der Fernbetrieb eines Funkgeräts eingeschränkt sein; prüfe die für dich geltenden Regeln. Das ist ein offenes Hobbyprojekt ohne Gewährleistung: Es kann Fehler haben.',
 yt_h="Video und Kanal",
 yt_p='Weitere Videos zum Projekt gibt es auf dem <a href="%s">YouTube-Kanal</a>.' % YT_CHANNEL,
),
}

def landing(lang):
    L = LAND[lang]
    pre = "en/" if lang == "en" else ""          # Pfad zu den Dokumenten von der Landing-Seite aus
    rel = "" if lang == "en" else "../"
    docs_href = lambda n: ("en/%s.html" % slug(n)) if lang == "en" else ("%s.html" % slug(n))
    items = []
    for name, en, de in DOCS:
        if src_file(name, lang):
            items.append('<li><a href="%s">%s</a></li>' % (docs_href(name), de if lang == "de" else en))
    if lang == "en":
        items.append('<li><a href="en/partlist.html">Parts list</a></li>')
    feats = "".join('<div class="card"><h3>%s</h3><p>%s</p></div>' % (html.escape(a), html.escape(b)) for a, b in L["feats"])
    tags = "".join("<li>%s</li>" % html.escape(x) for x in L["tags"])
    body = """
<div class="hero"><h1>%(h1)s</h1><p class="lead">%(lead)s</p>
<div class="btns"><a class="btn pri" href="#start">%(b1)s</a><a class="btn" href="%(yv)s">%(b2)s</a><a class="btn" href="%(gh)s">%(b3)s</a></div>
<ul class="tags">%(tags)s</ul></div>
<section><h2>%(feat_h)s</h2><div class="grid">%(feats)s</div></section>
<section><h2>%(shot_h)s</h2><div class="shot">
<img class="phone" src="%(raw)spictures/webui_last.jpg" alt="%(shot_alt)s" loading="lazy">
<div style="flex:1;min-width:240px"><p>%(shot_txt)s</p>
<a class="video" href="%(yv)s"><img src="%(thumb)s" alt="YouTube: AE5900 Webinterface V2" loading="lazy"><span>&#9654;</span></a></div></div></section>
<section id="start"><h2>%(start_h)s</h2><p>%(start_p)s</p>
<pre><code>git clone %(gh)s
cd ~/AE5900_Remote_V2/
bash install.sh
reboot</code></pre><p>%(start_more)s</p></section>
<section><h2>%(docs_h)s</h2><ul class="doclist">%(items)s</ul><p>%(docs_p)s</p></section>
<section><div class="warn"><b>%(warn_h)s.</b> %(warn)s</div></section>
<section><h2>%(yt_h)s</h2><p>%(yt_p)s</p></section>
""" % dict(h1=L["h1"], lead=html.escape(L["lead"]), b1=L["b1"], b2=L["b2"], b3=L["b3"], tags=tags, feat_h=L["feat_h"], feats=feats,
           shot_h=L["shot_h"], shot_alt=html.escape(L["shot_alt"], quote=True), shot_txt=html.escape(L["shot_txt"]), start_h=L["start_h"],
           start_p=html.escape(L["start_p"]), start_more=L["start_more"], docs_h=L["docs_h"], items="".join(items), docs_p=L["docs_p"],
           warn_h=L["warn_h"], warn=html.escape(L["warn"]), yt_h=L["yt_h"], yt_p=L["yt_p"], gh=GITHUB, yv=YT_VIDEO, thumb=YT_THUMB, raw=RAW)
    cp = "index.html" if lang == "en" else "de/index.html"
    alt = ("de/index.html" if lang == "en" else "../index.html")
    return page(lang, L["title"], L["desc"], body, rel, cp, alt, 0, jsonld=JSONLD % (html.escape(L["desc"], quote=True), GITHUB, BASE)), cp

# ---------------------------------------------------------------- Dokumentseiten
def doc_page(name, lang):
    path = src_file(name, lang)
    text = open(path, encoding="utf-8").read()
    md = markdown.Markdown(extensions=["tables", "fenced_code", "sane_lists", "toc"], output_format="html")
    htm = md.convert(text)
    htm = fix_links(htm, lang)
    m = re.search(r"^#\s+(.+)$", text, re.M)
    h1 = re.sub(r"[`*_]", "", m.group(1)).strip() if m else name
    plain = re.sub(r"<[^>]+>", " ", htm)
    plain = re.sub(r"\s+", " ", html.unescape(plain)).strip()
    first = next((p for p in re.findall(r"<p>(.*?)</p>", htm, re.S) if len(re.sub(r"<[^>]+>", "", p)) > 60), "")
    desc = html.unescape(re.sub(r"<[^>]+>", "", first)); desc = re.sub(r"\s+", " ", desc).strip()[:200] or h1
    cp = "%s/%s.html" % (lang, slug(name))
    has_alt = bool(src_file(name, "de" if lang == "en" else "en"))
    other = "de" if lang == "en" else "en"
    alt = ("../%s/%s.html" % (other, slug(name))) if has_alt else "../%s" % ("de/index.html" if lang == "en" else "index.html")
    title = "%s – AE5900 Remote" % h1
    p = page(lang, title, desc, "<article>%s</article>" % htm, "../", cp, alt, 1)
    if not has_alt:                                  # keine hreflang-Paare, wenn es die Gegenseite nicht gibt
        p = re.sub(r'<link rel="alternate"[^>]*><link rel="alternate"[^>]*>', "", p)
    return p, cp

def main():
    os.chdir(ROOT)
    out = {}
    out["docs/index.html"] = landing("en")
    out["docs/de/index.html"] = landing("de")
    urls = []
    for lang in ("en", "de"):
        names = [d[0] for d in DOCS] + ([e[0] for e in EXTRA_EN] if lang == "en" else [])
        for name in names:
            if src_file(name, lang):
                out["docs/%s/%s.html" % (lang, slug(name))] = doc_page(name, lang)
    os.makedirs(os.path.join(HERE, "en"), exist_ok=True); os.makedirs(os.path.join(HERE, "de"), exist_ok=True)
    for f, (content, cp) in out.items():
        with open(os.path.join(ROOT, f), "w", encoding="utf-8") as fh:
            fh.write(content)
        urls.append(cp)
    with open(os.path.join(HERE, "style.css"), "w", encoding="utf-8") as fh:
        fh.write(CSS.strip() + "\n")
    open(os.path.join(HERE, ".nojekyll"), "w").close()
    with open(os.path.join(HERE, "robots.txt"), "w") as fh:
        fh.write("User-agent: *\nAllow: /\n\nSitemap: %ssitemap.xml\n" % BASE)
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in sorted(urls, key=lambda x: (x.count("/"), x)):
        loc = BASE + ("" if u == "index.html" else u)
        sm.append("<url><loc>%s</loc><lastmod>%s</lastmod></url>" % (loc, TODAY))
    sm.append("</urlset>")
    with open(os.path.join(HERE, "sitemap.xml"), "w") as fh:
        fh.write("\n".join(sm) + "\n")
    print("%d Seiten geschrieben in docs/ (Sitemap, robots.txt, style.css, .nojekyll)" % len(urls))

if __name__ == "__main__":
    main()
