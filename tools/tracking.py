"""Render reviewed, public tracking cards; no private notes are build inputs."""
from datetime import date
from html import escape
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from core import cn_date
from flip import masthead
from font_subset import embed
from research import fields, string

SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"


def day(value):
    value = string(value)
    if date.fromisoformat(value).isoformat() != value:
        raise ValueError("追踪日期必须为 YYYY-MM-DD")
    return value


def drafts(root):
    folder = root / "tracking"
    if folder.is_symlink():
        raise ValueError("tracking/ 不接受符号链接")
    found = []
    orders = set()
    for path in sorted(folder.iterdir()) if folder.exists() else ():
        if path.is_symlink() or not path.is_file() or not re.fullmatch(SLUG + r"\.json", path.name):
            raise ValueError(f"tracking/ 只接受公开卡片 JSON：{path.name}")
        card = json.loads(path.read_text(encoding="utf-8"))
        keys = ("schema_version", "order", "title", "kind", "summary", "updates")
        fields(card, keys, keys)
        if (type(card["schema_version"]) is not int or card["schema_version"] != 1
                or type(card["order"]) is not int or card["order"] < 1 or card["order"] in orders):
            raise ValueError(f"{path.name}：卡片须为 schema_version 1，order 是不重复的正数")
        orders.add(card["order"])
        string(card["title"])
        string(card["summary"])
        if card["kind"] not in ("事件", "主题") or not isinstance(card["updates"], list):
            raise ValueError(f"{path.name}：卡片类型或进展列表不合法")
        seen = set()
        for entry in card["updates"]:
            keys = ("id", "date", "title", "body", "sources")
            fields(entry, (*keys, "recorded_on"), keys)
            sid = string(entry["id"])
            if not re.fullmatch(SLUG, sid) or sid in seen:
                raise ValueError(f"{path.name}：进展 ID 不合法或重复")
            seen.add(sid)
            day(entry["date"])
            if day(entry.get("recorded_on", entry["date"])) < entry["date"]:
                raise ValueError(f"{path.name}：收录日不可早于所标进展日")
            string(entry["title"])
            string(entry["body"])
            if not isinstance(entry["sources"], list) or not entry["sources"]:
                raise ValueError(f"{path.name}：每条进展须有公开来源")
            for source in entry["sources"]:
                fields(source, ("label", "url"), ("label", "url"))
                string(source["label"])
                url = string(source["url"])
                parsed = urlsplit(url)
                if (not re.fullmatch(r'https?://[^\s<>"\\]+', url)
                        or not parsed.hostname or parsed.username is not None
                        or "." not in parsed.hostname or parsed.hostname.endswith((".local", ".internal", ".localhost"))):
                    raise ValueError(f"{path.name}：来源须为公开 http(s) URL")
        card["updates"].sort(key=lambda item: item["date"], reverse=True)
        found.append({**card, "html": f"tracking/{path.stem}/index.html"})
    return sorted(found, key=lambda card: card["order"])


def render(card):
    tools = Path(__file__).parent
    css = "\n".join((tools / file).read_text(encoding="utf-8")
                    for file in ("style.css", "masthead.css", "reading.css", "site_home.css"))
    theme = (tools / "theme.js").read_text(encoding="utf-8")
    entries = []
    for entry in card["updates"]:
        sources = "".join(f'<li><a href="{escape(s["url"])}">{escape(s["label"])}</a></li>'
                          for s in entry["sources"])
        evidence_date = entry["date"]
        recorded = entry.get("recorded_on")
        dateline = cn_date(evidence_date)
        if recorded and recorded != evidence_date:
            dateline += " · " + cn_date(recorded) + "收录"
        entries.append(f'<article class="tracking-entry" id="{entry["id"]}">'
                       f'<time datetime="{evidence_date}">{dateline}</time>'
                       f'<h2>{escape(entry["title"])}</h2><p>{escape(entry["body"])}</p>'
                       f'<ul aria-label="来源">{sources}</ul></article>')
    title = escape(card["title"])
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{title} · Daily DOTs</title><style>{css}</style><script>{theme}</script></head>
<body class="site-shell tracking-detail"><main class="face-in">
{masthead(escape(card["kind"]), "", name="Tracking")}
<nav class="face-exits"><a href="../../index.html#research">回到追踪</a></nav>
<article class="tracking-summary"><h2>{title}</h2><p>{escape(card["summary"])}</p></article>
{"".join(entries)}
</main></body></html>'''


def build(cards, target, fonts):
    for card in cards:
        text, _ = embed(render(card), fonts)
        path = target / card["html"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
