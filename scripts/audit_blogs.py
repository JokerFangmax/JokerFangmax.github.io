#!/usr/bin/env python3
"""Audit every blog against a Hugo build. Requires beautifulsoup4.
Usage: python3 scripts/audit_blogs.py /tmp/blog-review-public [/tmp/blog-math.json]
Paths are compared case-sensitively even on macOS, matching GitHub Pages.
"""
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote
from bs4 import BeautifulSoup
import collections, json, re, sys
root = Path(sys.argv[1]).resolve()
files = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
soups = {}
def soup_for(path):
    if path not in soups:
        soups[path] = BeautifulSoup((root/path).read_text(), 'html.parser')
    return soups[path]
rows=[]
for source in sorted(Path('content/post').rglob('*.md')):
    s=source.read_text()
    route=source.parent.relative_to(Path('content')).as_posix().lower()+'/index.html'
    errors=[]
    if route not in files:
        errors.append('missing rendered page')
        rows.append({'source':str(source),'errors':errors}); continue
    doc=soup_for(route); article=doc.select_one('.article-style')
    if not article: # Section landing pages use another template.
        rows.append({'source':str(source),'kind':'section','errors':errors});continue
    for el in article.select('a[href], img[src]'):
        url=el.get('href',el.get('src')); parsed=urlsplit(urljoin('/'+route,url))
        if parsed.scheme or parsed.netloc:continue
        path=unquote(parsed.path).lstrip('/')
        if path.endswith('/'):path+='index.html'
        if path not in files:errors.append('missing local target: '+url);continue
        if parsed.fragment and path.endswith('.html'):
            target=soup_for(path)
            if not target.find(id=unquote(parsed.fragment)) and not target.find(attrs={'name':unquote(parsed.fragment)}):
                errors.append('missing anchor: '+url)
    for td in article.select('td, th'):
        if td.get_text().count('$')%2:errors.append('unbalanced math in table: '+td.get_text()[:80])
    fence=None
    for line in s.splitlines():
        m=re.match(r'^\s*(`{3,}|~{3,})',line)
        if m:
            if fence is None:fence=m[1]
            elif m[1][0]==fence[0] and len(m[1])>=len(fence):fence=None
    if fence:errors.append('unclosed code fence')
    if len(article.select('details'))!=len(re.findall(r'^<details(?:\s[^>]*)?>',s,re.M)):errors.append('details count differs')
    paragraphs=[p.get_text(' ',strip=True) for p in article.select('p')]
    rows.append({'source':str(source),'kind':'article','errors':sorted(set(errors)),
        'characters':len(article.get_text()),'headings':len(article.select('h2,h3,h4')),
        'diagrams_images':len(article.select('.concept-flow,.mermaid,img,svg')),
        'code_blocks':len(article.select('pre')),'tables':len(article.select('table')),
        'long_paragraphs_over_650':sum(len(t)>650 for t in paragraphs)})
report={'pages':len(rows),'articles':sum(r.get('kind')=='article' for r in rows),
        'error_count':sum(len(r['errors']) for r in rows),'rows':rows}
Path('reports/blog-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:v for k,v in report.items() if k!='rows'},ensure_ascii=False))
for r in rows:
    if r['errors']:print(r['source'],r['errors'][:6])
if len(sys.argv) > 2:
    formulas=[]
    for route, doc in soups.items():
        article=doc.select_one('.article-style')
        if not article: continue
        for el in article.select('.math-inline,.math-display'):
            text=el.get_text(); display='math-display' in el.get('class',[])
            formulas.append({'page':route,'tex':text[2:-2] if display else text[1:-1], 'display':display})
    Path(sys.argv[2]).write_text(json.dumps(formulas,ensure_ascii=False))
sys.exit(bool(report['error_count']))
