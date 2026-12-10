"""Use installed CJK fonts; subset only this issue's visible text, without network."""
import base64
from html import escape
from html.parser import HTMLParser
import io
import re
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

FONT_DIR = Path(__file__).with_name("fonts")
SYSTEM_FONT_DIR = Path("/usr/share/fonts/opentype/noto")
FONT_FILES = ("NotoSerifCJK-Bold.ttc", "NotoSansCJK-Regular.ttc")
LICENSE = Path(__file__).with_name("fonts") / "OFL.txt"


def font_directory(requested=None):
    candidates = [Path(requested)] if requested is not None else [FONT_DIR, SYSTEM_FONT_DIR]
    for directory in candidates:
        if all((directory / name).is_file() for name in FONT_FILES):
            return directory
    raise ValueError("缺少字体 " + ", ".join(FONT_FILES) + "；检查 " +
                     ", ".join(map(str, candidates)) + "，或用 --font-dir 指向已有字体目录")


class VisibleText(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.in_body = False
        self.skip = False
        self.text = ""
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "body":
            self.in_body = True
        if tag in ("script", "style"):
            self.skip = True

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = False

    def handle_data(self, text):
        if self.in_body and not self.skip:
            self.text += text


def embed(html, font_dir=None):
    font_dir = font_directory(font_dir)
    text = VisibleText(html).text
    rules, info = [], []
    for file, family, weight, style in [
        ("NotoSerifCJK-Bold.ttc", "Daily Serif SC", 700, "Bold"),
        ("NotoSansCJK-Regular.ttc", "Daily Sans SC", 400, "Regular"),
    ]:
        font = TTFont(font_dir / file, fontNumber=2, recalcTimestamp=False)
        original = font["name"].getDebugName(1)
        if font["OS/2"].fsType != 0:
            raise ValueError(f"字体嵌入权限需复核：{file}")
        missing = sorted({ord(c) for c in text if not c.isspace()} - set(font.getBestCmap()))
        if missing:
            raise ValueError(f"字体缺字：{file} {missing}")
        opts = subset.Options()
        opts.recalc_timestamp = False
        opts.name_IDs = ["*"]
        opts.name_legacy = True
        sub = subset.Subsetter(options=opts)
        sub.populate(text=text)
        sub.subset(font)
        psname = family.replace(" ", "") + "-" + style
        names = {1: family, 2: style, 3: psname, 4: family + " " + style, 6: psname, 16: family, 17: style}
        for record in font["name"].names:
            if record.nameID in names:
                record.string = names[record.nameID].encode(record.getEncoding())
        if "CFF " in font:
            cff = font["CFF "].cff
            cff.fontNames[0] = psname
            cff.topDictIndex[0].FamilyName = family
            cff.topDictIndex[0].FullName = family + " " + style
        font.flavor = "woff"  # WOFF2's Brotli is absent; WOFF needs no installation.
        buf = io.BytesIO()
        font.save(buf)
        payload = buf.getvalue()
        # Re-open the actual emitted subset, not just the source font.
        emitted = TTFont(io.BytesIO(payload))
        if {ord(c) for c in text if not c.isspace()} - set(emitted.getBestCmap()):
            raise ValueError("子集字体遗漏正文用字")
        encoded = base64.b64encode(payload).decode("ascii")
        rules.append(f'@font-face{{font-family:"{family}";font-style:normal;font-weight:{weight};font-display:swap;src:url(data:font/woff;base64,{encoded}) format("woff")}}')
        info.append({"source": original, "weight": weight, "format": "woff", "bytes": len(payload),
                     "glyphs": len(emitted.getGlyphOrder()), "missing_visible_chars": 0, "license": "SIL OFL 1.1"})
    prose = VisibleText("<body>" + "".join(re.findall(
        r'<p>(.*?)</p>', "".join(re.findall(r'<section class="sec sec-[^"]+">.*?</section>', html, re.S)), re.S))
        + "</body>").text
    if prose:
        ranges = ((0x3000, 0x303f), (0x3400, 0x4dbf), (0x4e00, 0x9fff),
                  (0xf900, 0xfaff), (0xff01, 0xff60), (0x20000, 0x2fa1f))
        wanted = {ord(c) for c in prose if any(lo <= ord(c) <= hi for lo, hi in ranges)}
        if wanted:
            filename = "LXGWWenKai-Regular.ttf"
            rule, receipt = extra_font(filename, "Daily Reading", "normal", wanted, font_dir, fallback=True)
            if rule:
                rules.append(rule)
                info.append(receipt)
    if 'class="pg pg-light"' in html:
        extra_rules, extra_info = light_fonts(html, font_dir)
        rules.extend(extra_rules)
        info.extend(extra_info)
    rules.append(':root{--serif:"Daily Serif SC","Noto Serif SC","Source Han Serif SC","Songti SC",serif;--sans:"Daily Sans SC","PingFang SC","Noto Sans SC","Microsoft YaHei",system-ui,sans-serif}')
    license_text = LICENSE.read_text(encoding="utf-8")
    if any(f["source"] == "LXGWWenKai-Regular.ttf" for f in info):
        license_text += "\n\n" + (LICENSE.parent / "OFL-WenKai.txt").read_text(encoding="utf-8")
    if 'class="pg pg-light"' in html:
        license_text += "\n\n" + (LICENSE.parent / "LICENSE-Liberation.txt").read_text(encoding="utf-8")
        license_text += "\n\n" + (Path(__file__).with_name("assets") / "LICENSE-Maison.txt").read_text(encoding="utf-8")
    return (html.replace("</style>", "\n" + "\n".join(rules) + "\n</style>", 1)
            .replace("</head>", '<template id="font-license"><pre>' + escape(license_text) + '</pre></template>\n</head>', 1)), info


def extra_font(filename, family, style, wanted, font_dir, *, fallback=False, optional=False):
    from fetch_fonts import FONTS, verify

    path = font_dir / filename
    verify(path, FONTS[filename][1])
    font = TTFont(path, recalcTimestamp=False)
    if font["OS/2"].fsType:
        raise ValueError("字体嵌入权限需复核：" + filename)
    available = set(font.getBestCmap())
    missing = wanted - available
    if missing and not (fallback or optional):
        raise ValueError(f"字体缺字：{filename} {sorted(missing)}")
    wanted = wanted & available
    if not wanted and not optional:
        return None, None
    options = subset.Options()
    options.recalc_timestamp = False
    options.name_IDs = ["*"]
    options.name_legacy = True
    sub = subset.Subsetter(options=options)
    sub.populate(unicodes=wanted)
    sub.subset(font)
    psname = family.replace(" ", "") + "-" + style.title()
    names = {1: family, 2: style.title(), 3: psname, 4: family, 6: psname, 16: family, 17: style.title()}
    for record in font["name"].names:
        if record.nameID in names:
            record.string = names[record.nameID].encode(record.getEncoding())
    font.flavor = "woff"
    buf = io.BytesIO()
    font.save(buf)
    payload = buf.getvalue()
    emitted = TTFont(io.BytesIO(payload))
    if wanted - set(emitted.getBestCmap()):
        raise ValueError("字体子集遗漏文字")
    encoded = base64.b64encode(payload).decode("ascii")
    rule = f'@font-face{{font-family:"{family}";font-style:{style};font-weight:400;font-display:swap;src:url(data:font/woff;base64,{encoded}) format("woff")}}'
    return rule, {"source": filename, "family": family, "weight": 400, "format": "woff", "bytes": len(payload),
                  "glyphs": len(emitted.getGlyphOrder()), "missing_visible_chars": 0, "license": "SIL OFL 1.1",
                  **({"fallback_chars": len(missing)} if fallback else {})}


def light_fonts(html, font_dir):
    """Subset the two fixed paper-page fonts only when this issue contains that page."""
    fragment = re.search(r'<article class="light-letter".*?</article>', html, re.S)[0]
    latin = re.findall(r'<div class="light-(?:word|category)"[^>]*>(.*?)</div>', fragment, re.S)
    latin_text = VisibleText("<body>" + "".join(latin) + "</body>").text
    cjk_text = VisibleText("<body>" + fragment + "</body>").text
    specs = [("LXGWWenKai-Regular.ttf", "Daily WenKai", "normal", cjk_text),
             ("LiberationSerif-Italic.ttf", "Daily Latin", "italic", latin_text)]
    rules, info = [], []
    for filename, family, style, text in specs:
        wanted = {ord(c) for c in text if not c.isspace()}
        rule, receipt = extra_font(filename, family, style, wanted, font_dir, optional=family == "Daily Latin")
        rules.append(rule)
        info.append(receipt)
    return rules, info
