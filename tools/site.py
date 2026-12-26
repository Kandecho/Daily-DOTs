"""Build all editions and the Pages entrance without changing source files.

python tools/site.py --build
Without --build, refresh only the local index beside existing edition HTML.
No network, Git commands, or website deployment.
"""
import argparse
import datetime as dt
from html import escape
import json
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import quote

from core import NAME, SUBTITLE, cn_date, edition_html_name, weekday
from flip import masthead
from font_subset import embed, font_directory

ROOT = Path(__file__).resolve().parents[1]


def drafts(root):
    """Return consistently dated source drafts, newest first."""
    found = []
    for folder in sorted((root / "editions").glob("*"), reverse=True):
        if not folder.is_dir() or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", folder.name):
            raise ValueError(f"editions/ 期目录必须为 YYYY-MM-DD：{folder.name}")
        date = dt.date.fromisoformat(folder.name).isoformat()
        draft = folder / f"原稿_{date}.md"
        if not draft.is_file() or sorted(folder.glob("*.md")) != [draft]:
            raise ValueError(f"{date} 需要唯一的同日期原稿 {draft.name}")
        if any(p.is_symlink() or not p.resolve().is_relative_to(root.resolve()) for p in (folder, draft)):
            raise ValueError(f"{date} 不接受符号链接或项目以外的文件")
        raw = draft.read_text(encoding="utf-8")
        front = re.match(r"\A---\s*\n(.*?)\n---(?:\s*\n|\Z)", raw, re.S)
        if not front:
            raise ValueError(f"{date} 原稿缺少 JSON 元数据")
        meta = json.loads(front[1])
        if not isinstance(meta, dict) or meta.get("issue_date") != date:
            raise ValueError(f"{date} 原稿 issue_date 与期目录不一致")
        note = meta.get("homepage_note", "")
        if not isinstance(note, str):
            raise ValueError(f"{date} homepage_note 必须是纯文本字符串")
        found.append({"date": date, "draft": draft, "homepage_note": note.strip()})
    if not found:
        raise ValueError("editions/ 中没有可发布的完整期次")
    return found


def editions(root, html_root=None):
    """Check source/HTML pairs while keeping their roots independent."""
    html_root = root if html_root is None else html_root
    found = []
    for issue in drafts(root):
        date = issue["date"]
        folder = html_root / "editions" / date
        html = folder / edition_html_name(date)
        if not html.is_file() or sorted(folder.glob("*.html")) != [html]:
            raise ValueError(f"{date} 需要唯一的 {html.name}")
        if any(p.is_symlink() or not p.resolve().is_relative_to(html_root.resolve()) for p in (folder, html)):
            raise ValueError(f"{date} 不接受符号链接或站点以外的文件")
        text = html.read_text(encoding="utf-8")
        title = re.search(r"<title\b[^>]*>(.*?)</title>", text, re.S | re.I)
        match = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", title[1]) if title else None
        if not match or dt.date(*map(int, match.groups())).isoformat() != date:
            raise ValueError(f"{date} HTML 标题日期与期目录不一致")
        found.append({**issue, "html": html.relative_to(html_root).as_posix()})
    return found


def render(issues, weekly=(), cards=()):
    """Stable issue links, progressively enhanced into the three-face site."""
    import research

    def url(path):
        return escape(quote(path, safe="/"), quote=True)

    tools = Path(__file__).parent
    css = "\n".join((tools / name).read_text(encoding="utf-8")
                    for name in ("style.css", "masthead.css", "reading.css", "site_home.css"))
    theme = (tools / "theme.js").read_text(encoding="utf-8")
    navigation = (tools / "site_navigation.js").read_text(encoding="utf-8")

    def row(issue, label, latest=False, panel=None):
        mark = ' id="latest-issue"' if latest else ""
        go = f' data-panel-link="{panel}"' if panel else ""
        return (f'<a class="issue"{mark} href="{url(issue["html"])}" data-issue-date="{issue["date"]}"{go}>'
                f'<time class="d" datetime="{issue["date"]}">{cn_date(issue["date"], False)}</time>'
                f'<span class="w">{escape(label)}</span></a>')

    def link(panel, href, label):
        return f'<a data-panel-link="{panel}" href="{href}">{label}</a>'

    def surface(id, mast, content, exits=""):
        outlet = f'<nav class="archive-up" aria-label="返回导航">{exits}</nav>' if exits else ""
        return f'<section id="{id}" data-panel><div class="face-in">{mast}{content}{outlet}</div></section>'

    latest = url(issues[0]["html"])
    home_link = link("home", "#home", "回到首页")
    home_research = link("research", "#research", "← 右滑进追踪") if weekly or cards else ""
    note = issues[0].get("homepage_note", "")
    editorial = (f'<article class="cover-note"><h2>今日之跋</h2><p>{escape(note)}</p></article>'
                 if note else "")
    home = surface("home", masthead(SUBTITLE, ""),
                   f'<div class="cover-content">{editorial}<div class="cover-illustration"></div></div>'
                   f'<nav class="cover-links" aria-label="两侧入口">{home_research}'
                   f'{link("daily", latest, "左滑读当期日刊 →")}</nav>')

    def reader(id, issue, archive_id, archive_label, label):
        return (f'<section data-panel id="{id}"><div class="frame-fallback face-in">'
                f'<nav class="face-exits" aria-label="返回导航">{link(archive_id, "#" + archive_id, archive_label)}</nav>'
                f'<a data-reader-src data-issue-date="{issue["date"]}" href="{url(issue["html"])}">{label}</a>'
                '</div></section>')

    daily = reader("daily", issues[0], "daily-archive", "往期日刊", "单独打开日刊")
    rows = "".join(row(issue, weekday(issue["date"]), i == 0, "daily" if i == 0 else None)
                   for i, issue in enumerate(issues))
    daily_archive = surface("daily-archive", masthead("往期日刊", f"{len(issues)} 期", suffix="-daily-archive"),
                            f'<nav class="issues" aria-label="各期日刊">{rows}</nav>', home_link)
    as_of = issues[0]["date"]
    tracked = []

    def tracking_row(title, kind, href, new_title=None, panel=None, detail=None):
        go = f' data-panel-link="{panel}"' if panel else ""
        mark = '<span class="tracking-badge">有更新</span>' if new_title else ""
        preview = f'<span class="tracking-preview">{escape(detail or new_title)}</span>' if detail or new_title else ""
        return (f'<a class="issue tracking-row" href="{href}"{go}>'
                f'<span class="w tracking-kind">{kind}</span><span class="tracking-label">'
                f'<span class="d">{escape(title)}</span>{preview}</span>{mark}</a>')

    for card in cards:
        current = next((item for item in card["updates"]
                        if item.get("recorded_on", item["date"]) == as_of), None)
        href = url(card["html"]) + (f'#{current["id"]}' if current else "")
        tracked.append((bool(current), tracking_row(card["title"], card["kind"], href,
                                                       current["title"] if current else None)))
    if weekly:
        is_new = weekly[0]["date"] == as_of
        label = cn_date(weekly[0]["date"], False) + "刊"
        tracked.append((is_new, tracking_row(research.SUBTITLE, "周报",
                                           url(weekly[0]["html"]), label if is_new else None, "weekly", label)))
    tracked.sort(key=lambda item: not item[0])
    research_faces = ""
    if tracked:
        tracked_rows = "".join(row for _, row in tracked)
        research_faces = surface("research", masthead("追踪", "", name="Tracking", suffix="-research"),
                                 f'<nav class="issues" aria-label="追踪目录">{tracked_rows}</nav>')
    if weekly:
        weekly_reader = reader("weekly", weekly[0], "research-archive", "往期周报", "单独打开周报")
        week_rows = "".join(row(issue, "研究周报", panel="weekly" if i == 0 else None)
                            for i, issue in enumerate(weekly))
        weekly_archive = surface("research-archive",
                                 masthead(research.SUBTITLE, "往期", name=research.NAME, suffix="-research-archive"),
                                 f'<nav class="issues" aria-label="各期研究周报">{week_rows}</nav>',
                                 link("research", "#research", "回到追踪"))
        research_faces += weekly_reader + weekly_archive

    return f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{NAME} · {SUBTITLE}</title>
<link rel="icon" href="data:,">
<style>{css}</style>
<script>{theme}</script>
</head>
<body class="site-shell">
<main id="site-deck">{home}{daily}{daily_archive}{research_faces}</main>
<div id="reader-status" role="status" hidden></div>
<script>{navigation}</script>
</body>
</html>
'''


def build_all(root, font_dir):
    """Only promote a complete site; internal reports never enter _site."""
    import daily
    import research
    import tracking
    from fetch_fonts import verify_fonts

    fonts = font_directory(font_dir)
    verify_fonts(fonts)
    issues = drafts(root)
    weekly = list(research.drafts(root))
    cards = tracking.drafts(root)
    output = root / "_site"
    # _site is disposable, but never remove unexpected local data or follow links.
    for path in [output, *output.rglob("*")]:
        if path.is_symlink() or (path.is_file() and not re.fullmatch(
                r"index\.html|editions/(\d{4}-\d{2}-\d{2})/全球晚间新闻_\1_翻页\.html|research/\d{4}-\d{2}-\d{2}/index\.html|tracking/[a-z0-9]+(?:-[a-z0-9]+)*/index\.html",
                path.relative_to(output).as_posix())):
            raise ValueError(f"_site 含非生成文件，拒绝替换：{path}")
    with tempfile.TemporaryDirectory(prefix=".site-", dir=root) as tmp:
        work = Path(tmp)
        staged = work / "pages"
        for issue in reversed(issues):
            date = issue["date"]
            target = staged / "editions" / date / edition_html_name(date)
            rc = daily.main([str(issue["draft"]), "--out", str(target), "--date", date,
                             "--build-dir", str(work / "internal" / date), "--font-dir", str(fonts)])
            if rc:
                raise ValueError(f"{date} 构建或成品检查失败（退出码 {rc}），不更新 _site")
        checked = editions(root, staged)
        research.build(weekly, staged, fonts)
        tracking.build(cards, staged, fonts)
        text, _ = embed(render(checked, weekly, cards), fonts)
        (staged / "index.html").write_text(text, encoding="utf-8", newline="\n")
        previous = work / "previous"
        if output.exists():
            output.rename(previous)
        try:
            staged.rename(output)
        except OSError:
            if previous.exists():
                previous.rename(output)
            raise
    print(f"站点已生成：{output}；日刊 {len(issues)} 期，周报 {len(weekly)} 期，追踪 {len(cards)} 张。未执行 Git 或网站发布。")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="项目根目录，默认脚本所在项目")
    parser.add_argument("--build", action="store_true", help="从原稿完整构建到 _site，全部通过才替换")
    parser.add_argument("--font-dir", type=Path, help="可选：排版字体所在目录")
    args = parser.parse_args(argv)
    staged = None
    try:
        root = args.root.resolve()
        if args.build:
            return build_all(root, args.font_dir)
        issues = editions(root)
        text, _ = embed(render(issues), args.font_dir)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                         dir=root, suffix=".tmp", delete=False) as tmp:
            staged = Path(tmp.name)
            tmp.write(text)
        staged.replace(root / "index.html")
        print(f"首页已更新：{issues[0]['date']}；共 {len(issues)} 期。未执行 Git 或网站发布。")
        return 0
    except (OSError, ValueError, ImportError) as exc:
        print(f"首页更新失败：{exc}", file=sys.stderr)
        return 1
    finally:
        if staged is not None and staged.exists():
            staged.unlink()


if __name__ == "__main__":
    sys.exit(main())
