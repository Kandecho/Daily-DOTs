"""Build only approved public research issues from the shared reader template."""
from collections import Counter
import datetime as dt
import json
from pathlib import Path
import re

import core
import flip
import page
from font_subset import embed

NAME = "Research Weekly"
SUBTITLE = "Agent 记忆研究"
ARCHIVE = core.HOME_HREF + "#research-archive"


def fields(obj, allowed, required):
    if not isinstance(obj, dict) or set(obj) - set(allowed) or set(required) - set(obj):
        raise ValueError(f'原稿字段不完整或不支持：要求 {required}；允许 {allowed}')


def string(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('内容必须是非空字符串')
    return value


def parse(source):
    fields(source, ['schema_version','issue_date','period','items'], ['schema_version','issue_date','period','items'])
    if source['schema_version'] != 1:
        raise ValueError('只支持 schema_version=1')
    date=dt.date.fromisoformat(string(source['issue_date'])).isoformat()
    if not isinstance(source['items'], list) or not source['items']:
        raise ValueError('至少一个条目，不要求五条')
    day={'date':date,'period':string(source['period']),'items':[]}
    ids=set()
    for n, item in enumerate(source['items'],1):
        fields(item,['id','category','title','sections','sources','components'],['id','category','title','sections','sources','components'])
        sid=string(item['id'])
        if sid in ids: raise ValueError('重复条目 ID')
        ids.add(sid)
        if item['components'] != []:
            raise ValueError('components 必须为空；本入口不猜图，不支持图表/地图；数据可用明确 Markdown 表格')
        it={'number':n,'kind':'main','title':string(item['title']),'domain':string(item['category']),'sections':[]}
        report=core.Report(sid)
        core.check_inline(it['title'],1,report)
        if not isinstance(item['sections'],list) or not item['sections']: raise ValueError('条目必须有正文小节')
        for section in item['sections']:
            fields(section,['heading','body'],['heading','body'])
            heading=string(section['heading']); body=string(section['body'])
            for match in core.RE_LINK.finditer(body):
                if not re.fullmatch(r'https?://[^\s<>"()]+',match[2]):
                    raise ValueError("正文仅支持公开 http(s) 链接")
            if re.search(r"\]\((?:file:|obsidian:|/|\.)",body,re.I):
                raise ValueError("正文不接受本地链接")
            blocks=core.parse_blocks(list(enumerate(body.splitlines(),1)),report)
            it['sections'].append({'key':'note','label':page.esc(heading),'blocks':blocks})
        if not isinstance(item['sources'],list): raise ValueError('sources 必须是列表')
        links=[]
        for link in item['sources']:
            fields(link,['label','url'],['label','url'])
            label=string(link['label']); url=string(link['url'])
            if not re.fullmatch(r'https?://[^\s<>"()]+',url) or any(c in label for c in '[]\n'):
                raise ValueError('来源需完整 http(s) URL 与普通文字标签')
            links.append(f'[{label}]({url})')
        if links: it['sections'].append({'key':'sources','label':'来源','blocks':[{'type':'ul','items':links}]})
        if report.errors or report.warnings: raise ValueError('\n'.join(report.lines()))
        day['items'].append(it)
    return day


def render(source):
    day = parse(source)
    layout = {"stories": {str(it["number"]): {"issue": day["date"]} for it in day["items"]}}
    nav = {"standalone": True, "edge_href": core.HOME_HREF + "#research"}
    out = flip.render_flip_day(None, day, layout, nav, "",
                               (NAME, SUBTITLE + " · " + page.esc(day["period"]), ARCHIVE, "回到往期目录"))
    errors = page.verify(day, out)
    if errors:
        raise ValueError("\n".join(errors))
    wanted = Counter(url for it in day["items"] for sec in it["sections"]
                     for t in core.block_texts(sec["blocks"]) for _, url in core.RE_LINK.findall(t))
    from html import unescape
    actual = Counter(unescape(link) for link in re.findall(r'href="(https?://[^"]+)"', out))
    if wanted != actual:
        raise ValueError("研究周报的来源链接未完整保留")
    return out


def drafts(root):
    public = root / "research"
    if public.is_symlink():
        raise ValueError("research/ 不接受符号链接")
    for path in sorted(public.glob("*"), reverse=True):
        if path.is_symlink() or not path.is_file() or not re.fullmatch(r"\d{4}-\d{2}-\d{2}\.json", path.name):
            raise ValueError(f"research/ 只接受按日期命名的公开 JSON 原稿：{path.name}")
        date = dt.date.fromisoformat(path.stem).isoformat()
        source = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(source, dict) or source.get("issue_date") != date:
            raise ValueError(f"{path.name} 的 issue_date 与文件名不一致")
        yield {"date": date, "html": f"research/{date}/index.html", "source": source}


def build(issues, target, fonts):
    for issue in issues:
        text, _ = embed(render(issue["source"]), fonts)
        path = target / issue["html"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
