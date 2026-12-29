import json
import re
import subprocess
import unittest
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, unquote

ROOT = Path(__file__).resolve().parents[1]

class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.refs = []
        self.ids = set()
        self.h1 = 0
        self.feed(html)
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs: self.ids.add(attrs['id'])
        if tag == 'h1': self.h1 += 1
        for key in ('src', 'href'):
            if attrs.get(key): self.refs.append(attrs[key])

def plain(text):
    return re.sub(r'\s+', '', unescape(re.sub('<[^>]+>', '', text)))

class SiteTests(unittest.TestCase):
    def test_all_original_publication_content_preserved(self):
        path = ROOT / 'data/publications.json'
        self.assertTrue(path.exists(), 'Structured publications have not been migrated')
        data = json.loads(path.read_text(encoding='utf-8'))
        by_id = {p['id']: p for p in data['published']}
        self.assertEqual(len(by_id), len(data['published']))
        original = subprocess.check_output(['git', 'show', '73018c4d656ce8e71ec7f06ddd2a17b718a0853d:papers/index.html'], cwd=ROOT).decode()
        originals = re.findall(r'<p><strong>\[(\d+)\]</strong>(.*?)</p>', original, re.S)
        self.assertEqual(len(originals), 50)
        for number, src in originals:
            item = by_id[int(number)]
            if number == '50':
                # The accepted manuscript now has a volume and article number.
                src = src.replace('2026, accepted.', '2026, 68, 102240.')
                self.assertEqual(item['link'], 'https://doi.org/10.1016/j.mtphys.2026.102240')
                self.assertEqual(item['status'], 'published')
            reconstructed = item['authors'] + item['title'] + item['citation'] + item['notes']
            # Only separating punctuation/layout may change.
            normalize = lambda t: re.sub(r'[.,;]', '', plain(t))
            self.assertEqual(normalize(src), normalize(reconstructed), item['id'])

    def test_publication_and_manuscript_lists(self):
        data = json.loads((ROOT/'data/publications.json').read_text(encoding='utf-8'))
        html = (ROOT/'papers/index.html').read_text(encoding='utf-8')
        papers, drafts = html.split('<section id="Submitted"')
        self.assertEqual(papers.count('data-publication'), len(data['published']))
        self.assertEqual(drafts.count('data-manuscript'), len(data['manuscripts']))
        self.assertIn('https://doi.org/10.1039/D6TA08938K', papers)
        for p in data['published']:
            row = papers.split(f'id="paper-{p["id"]}"', 1)[1].split('</article>')[0]
            self.assertIn(plain(p['title']), plain(row))
            self.assertIn(plain(p['citation']), plain(row))
            if p['link']:
                self.assertIn(p['link'], unescape(row))
        for m in data['manuscripts']:
            self.assertNotIn(m['title'], papers)
            self.assertEqual(drafts.count(m['title']), 1)
            row = drafts.split(m['title'], 1)[1].split('</li>')[0]
            self.assertIn(m['journal'], unescape(row))
            self.assertIn(m.get('authors', ''), row)
            self.assertEqual(row.count(m['status'].capitalize()), 1)

    def test_software_navigation_and_order(self):
        items = json.loads((ROOT/'data/software.json').read_text(encoding='utf-8'))
        home = Page((ROOT/'index.html').read_text(encoding='utf-8'))
        html = (ROOT/'codes/index.html').read_text(encoding='utf-8')
        ids = [s['id'] for s in items]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual([link for link in home.refs if link.startswith('/codes/#')],
                         ['/codes/#' + id_ for id_ in ids])
        self.assertEqual(re.findall(r'<section class="software-detail" id="([^"]+)"', html), ids)
        for s in items:
            section = html.split(f'id="{s["id"]}"', 1)[1].split('</section>')[0]
            self.assertIn(f'href="#{s["id"]}"', html)
            self.assertIn(f'<h2>{s["name"]}</h2>', section)
            self.assertIn(f'src="/{s["image"]}"', section)
            if 'legacy_anchor' in s:
                self.assertIn(f'id="{s["legacy_anchor"]}"', section)
            for link in s['links']:
                self.assertIn(link['url'], unescape(section))

    def test_pages_local_links_and_assets(self):
        files = [ROOT / p for p in ['index.html','research/index.html','team/index.html','papers/index.html','codes/index.html','join-us/index.html','404.html','categories/index.html','tags/index.html','page/1/index.html']]
        for file in files:
            self.assertTrue(file.exists(), str(file))
            parsed = Page(file.read_text(encoding='utf-8'))
            self.assertEqual(parsed.h1, 1, str(file))
            for ref in parsed.refs:
                url = urlsplit(ref)
                if url.scheme or url.netloc: continue
                target = (ROOT / unquote(url.path).lstrip('/')) if url.path.startswith('/') else file.parent / unquote(url.path)
                if not url.path: target = file
                if target.is_dir(): target /= 'index.html'
                self.assertTrue(target.exists(), f'{file}: missing {ref}')
                if url.fragment and target.suffix == '.html':
                    self.assertIn(unquote(url.fragment), Page(target.read_text(encoding='utf-8')).ids, f'{file}: {ref}')
    def test_deployment_metadata_and_legacy_anchors(self):
        for name in ['index.html','team/index.html','papers/index.html','codes/index.html','join-us/index.html']:
            html = (ROOT / name).read_text(encoding='utf-8')
            self.assertNotIn('localhost:1313', html)
            self.assertNotIn('livereload', html)
            self.assertIn('TMM Group', html)
        for anchor in ['research-areas','1-photovoltaics','2-ferroelectrics-and-piezoelectrics','3-machine-learning']:
            self.assertIn(anchor, Page((ROOT/'index.html').read_text(encoding='utf-8')).ids)
        for anchor in ['1. mlrap','2. DieDatabase','3. NepTrainKit']:
            self.assertIn(anchor, Page((ROOT/'codes/index.html').read_text(encoding='utf-8')).ids)

if __name__ == '__main__': unittest.main()
