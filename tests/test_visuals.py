"""Visualizations (features/visuals.py): reading the numbers, drawing every kind of chart, custom ones made of uploaded files,
and where they end up, from the outside.

    python3 -m unittest discover tests
"""
import html
import io
import json
import pathlib
import re
import sys
import unittest
import urllib.parse
import zipfile
import xml.etree.ElementTree as ET

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from features import _charts as charts, _custom_visuals as custom, visuals  # noqa: E402
from tests import test_mcp as base  # noqa: E402

COLORS = {'colors': {}}


def chart(kind, cells, **more):
    return {'id': 'x', 'name': 'X', 'title': 'Title', 'type': kind, 'cells': cells, **COLORS, **more}


def svgs(html):
    return [ET.fromstring(s) for s in re.findall(r'<svg.*?</svg>', html, re.S)]


class Numbers(unittest.TestCase):
    def test_numbers_as_people_type_them(self):
        for typed, want in (('1200', 1200), ('1,200', 1200), ('1,234,567.5', 1234567.5), ('1.234,50', 1234.5), ('3,5', 3.5), ('$4.50', 4.5),
                            ('12%', 12), ('-3', -3), ('−3', -3), ('1 200', 1200), ('', None), ('–', None)):
            self.assertEqual(charts.number(typed)[0], want, typed)
        for wrong in ('abc', '12 apples', '1e9', 'nan', 'inf', '1/2', '٣'):
            with self.assertRaises(ValueError, msg=wrong):
                charts.number(wrong)

    def test_signs_and_decimals_are_taken_from_the_cells(self):
        d = charts.read(chart('column', [['', 'Price'], ['A', '$4.50'], ['B', '$12']]))
        self.assertEqual([charts.fmt(x, d) for x in d['series'][0][1]], ['$4.50', '$12.00'])

    def test_what_cannot_be_drawn_is_said_in_words(self):
        for kind, cells, more, words in (
                ('column', [['', 'A'], ['Jan', 'many']], {}, '“many” in the row “Jan”'),
                ('column', [['', 'A']], {}, 'at least one row'),
                ('pie', [['', 'A'], ['x', '-1'], ['y', '2']], {}, 'below zero'),
                ('pie', [['', 'A'], ['x', '0']], {}, 'above zero'),
                ('column', [['', 'A', 'B'], ['x', '-1', '2']], {'stacked': True}, 'stacking'),
                ('line', [[''] + list('abcdefghi'), ['x'] + ['1'] * 9], {}, 'up to 8 series'),
                ('bar', [['', 'A']] + [[str(i), '1'] for i in range(41)], {}, 'Up to 40 bars')):
            with self.assertRaises(ValueError) as e:
                charts.check(chart(kind, cells, **more))
            self.assertIn(words, str(e.exception))


class Drawing(unittest.TestCase):
    TABLES = {
        'one': [['', 'A'], ['Jan', '5'], ['Feb', '9'], ['Mar', '7']],
        'many': [['', 'A', 'B', 'C'], ['Jan', '5', '1', '3'], ['Feb', '9', '', '2'], ['Mar', '7', '4', '6']],
        'single row': [['', 'A'], ['Jan', '5']],
        'zeros': [['', 'A'], ['Jan', '0'], ['Feb', '0']],
        'below zero': [['', 'A', 'B'], ['Jan', '-5', '2'], ['Feb', '9', '-1']],
        'all below zero': [['', 'A'], ['Jan', '-5'], ['Feb', '-9']],
        'tiny': [['', 'A'], ['Jan', '0.0001'], ['Feb', '0.0003']],
        'huge': [['', 'A'], ['Jan', '900000000000000'], ['Feb', '1']],
        'flat and high': [['', 'A'], ['Jan', '100'], ['Feb', '100']],
        'gaps': [['', 'A'], ['Jan', ''], ['Feb', '3'], ['Mar', ''], ['Apr', '4'], ['May', '5'], ['Jun', '']],
        'long names': [['', 'A']] + [[f'A rather long name for number {i}', str(i + 1)] for i in range(30)],
        'days': [['', 'A', 'B']] + [[f'2026-01-{i:02}', str(i), str(40 - i)] for i in range(1, 32)],
    }

    def test_every_kind_draws_every_table_inside_its_box(self):
        for name, cells in self.TABLES.items():
            for kind in ('column', 'bar', 'line', 'area'):
                for stacked in (False, True):
                    if stacked and 'below zero' in name:
                        continue
                    with self.subTest(table=name, kind=kind, stacked=stacked):
                        pictures = svgs(charts.draw(chart(kind, cells, stacked=stacked)))
                        self.assertEqual(len(pictures), 2)
                        for s in pictures:
                            _, _, w, h = map(float, s.get('viewBox').split())
                            for el in s.iter():
                                self.assertNotRegex(' '.join(el.attrib.values()), r'nan|inf')
                                if el.tag == 'text':
                                    self.assertTrue(-1 <= float(el.get('x')) <= w + 1, el.attrib)
                                if el.tag == 'rect':
                                    self.assertGreater(float(el.get('width')), 0)
                                    self.assertLessEqual(float(el.get('y')) + float(el.get('height')), h + 1)

    def test_bars_start_at_zero_and_empty_cells_are_gaps(self):
        self.assertEqual(charts.span(charts.read(chart('column', [['', 'A'], ['a', '90'], ['b', '100']])), False), (0, 100))
        line = charts.draw(chart('line', self.TABLES['gaps']))
        self.assertIn('Jan: –', line)
        self.assertNotIn('Jan: 0', line)

    def test_a_pie_folds_its_smallest_parts_and_keeps_the_total(self):
        d = charts.read(chart('pie', [['', 'A']] + [[f'p{i}', str(v)] for i, v in enumerate((50, 1, 20, 10, 9, 6, 4))]))
        parts = charts.slices(d)
        self.assertEqual(parts, [('p0', 50), ('p2', 20), ('p3', 10), ('p4', 9), ('p5', 6), ('Other', 5)])
        whole = charts.draw(chart('pie', [['', 'A'], ['all', '3']]))
        self.assertIn('<circle', whole)

    def test_words_from_the_table_are_escaped(self):
        bad = '<script>alert(1)</script>"&'
        for kind in charts.TYPE_IDS:
            html = charts.draw(chart(kind, [['', bad], [bad, '1'], ['b', '2']], title=bad, tableLabel=bad, prefix='<b>', suffix='"'))
            self.assertNotIn('<script', html)
            self.assertNotIn('<b>', html)
            svgs(html)

    def test_dark_templates_get_the_colours_made_for_them(self):
        for bg, dark in (('#111318', True), ('rgb(20, 20, 30)', True), ('#fff', False), ('#f4f1ea', False), ('', False)):
            self.assertEqual(visuals.is_dark({'resolved': {'bg': bg}}), dark, bg)
        two = chart('column', self.TABLES['many'])
        self.assertIn(charts.DARK[1], charts.draw(two, True))
        self.assertIn(charts.LIGHT[1], charts.draw(two, False))

    def test_a_number_that_is_words_stays_as_typed(self):
        html = charts.draw(chart('numbers', [['', '', ''], ['Support', '24/7', 'all year'], ['Saved', '1250', '']], prefix='$'))
        self.assertIn('>24/7<', html)
        self.assertIn('>$1,250<', html)


def zipped(**files):
    """A zip with a folder around the files, as most tools make them. __ in a name is a folder."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        for name, text in files.items():
            z.writestr('dist/' + name.replace('__', '/').replace('_', '.'), text if isinstance(text, (str, bytes)) else json.dumps(text))
    return out.getvalue()


FIELDS = [{'key': 'question', 'label': 'Question', 'default': 'Why?'}, {'key': 'to', 'type': 'link', 'default': '/pricing'},
          {'key': 'loud', 'type': 'check'}, {'key': 'size', 'type': 'choice', 'options': ['Small', 'Large']}]
WIDGET = {'visual_json': {'name': 'Ask', 'description': 'A question and its answer', 'fields': FIELDS},
          'widget_js': 'window.started = document.currentScript.dataset.visual;', 'widget_css': '.ask{color:teal}', 'img__logo_png': b'\x89PNG',
          'static_html': '<div class="ask"><img src="./img/logo.png" alt=""><a href="{{to}}">{{question}}</a> {{unknown}}</div>', 'notes_md': 'x'}
FRAME = b'<!doctype html><html><head><title>Loop</title></head><body><h1>{{question}}</h1><script>const t = "{{question}}";</script></body></html>'


class CustomUploads(unittest.TestCase):
    def bad(self, says, **files):
        with self.assertRaises(ValueError) as e:
            custom.unpack(zipped(**files), 'x.zip')
        self.assertIn(says, str(e.exception))

    def test_a_build_is_read_without_its_folder(self):
        d, files, left = custom.unpack(zipped(**WIDGET), 'ask.zip')
        self.assertEqual((d['script'], d['style'], sorted(files), left), ('widget.js', 'widget.css', ['img/logo.png', 'widget.css', 'widget.js'], ['notes.md']))
        self.assertEqual([f['default'] for f in d['fields']], ['Why?', '/pricing', False, 'Small'])

    def test_one_html_file_is_shown_in_a_frame(self):
        d, files, _ = custom.unpack(FRAME, 'loop.html')
        self.assertEqual((bool(d['page']), d['static'], files), (True, '', {}))

    def test_what_is_wrong_is_said(self):
        self.bad('2 .js files', a_js='1', b_js='2')
        self.bad('no script and no HTML', a_css='a{}')
        self.bad('Take the <script> out', a_html='<p>x</p><script>1</script>')
        self.bad('not in the upload', a_js='1', visual_json={'script': 'other.js'})
        self.bad('not valid JSON', a_js='1', visual_json='{')
        self.bad('event handler', a_html='<b onclick="go(\'{{q}}\')">x</b>', visual_json={'fields': [{'key': 'q'}]})
        self.bad('used as an address', a_html='<a href="{{q}}">x</a>', visual_json={'fields': [{'key': 'q'}]})
        self.bad('between two tags', a_html='<b title="{{t}}">x</b>', visual_json={'fields': [{'key': 't', 'type': 'table'}]})
        self.bad('needs "options"', a_js='1', visual_json={'fields': [{'key': 'q', 'type': 'choice'}]})
        for data, name in ((b'', 'a.zip'), (b'PK nonsense', 'a.zip'), (b'hello', 'a.txt')):
            with self.assertRaises(ValueError):
                custom.unpack(data, name)

    def test_no_file_leaves_its_folder(self):
        for name in ('../../evil.js', '/evil.js', 'a/../../evil.js', 'a\\..\\evil.js'):
            out = io.BytesIO()
            with zipfile.ZipFile(out, 'w') as z:
                z.writestr(zipfile.ZipInfo(name), 'x')
                z.writestr('ok.js', 'x')
            try:
                _, files, _ = custom.unpack(out.getvalue(), 'x.zip')
            except ValueError:
                continue
            self.assertFalse([n for n in files if '..' in n or n.startswith('/') or '\\' in n], name)

    def test_values_are_checked(self):
        by = {k: {'key': 'x', 'label': 'X', 'type': k, 'options': ['A']} for k in custom.FIELD_TYPES}
        for kind, v in (('link', 'javascript:alert(1)'), ('link', '//evil.com'), ('link', '/\\evil.com'), ('link', ' java\tscript:x'), ('image', 'data:text/html,x'),
                        ('color', 'red'), ('number', '1e999'), ('number', 'nan'), ('choice', 'B')):
            with self.assertRaises(ValueError, msg=(kind, v)):
                custom.value(by[kind], v)
        for kind, v, want in (('table', [['a', 1], 'x'], [['a', '1']]), ('link', 'https://a.example/x?y=1', 'https://a.example/x?y=1'), ('link', '/a', '/a'), ('number', '2.50', 2.5), ('check', 'true', True), ('choice', '', 'A')):
            self.assertEqual(custom.value(by[kind], v), want)


class OnTheSite(unittest.TestCase):
    CELLS = [['Quarter', '2025', '2026'], ['Q1', '42', '51'], ['Q4', '57', '74']]

    @classmethod
    def setUpClass(cls):
        base.setUpModule()
        cls.owner = base.owner

    @classmethod
    def tearDownClass(cls):
        base.tearDownModule()

    def place(self, vid='charts', who=None, **settings):
        """The marker a page or a post keeps for these settings."""
        return (who or self.owner).post('visuals/preview', {'id': vid, 'settings': settings})['marker']

    def put_on_home(self, html):
        page = self.owner.get('file?path=index.html')
        s, _, raw = base.request('POST', '/admin/api/file?path=index.html', re.sub(r'</main>|</body>', lambda m: html + m.group(0), page, count=1).encode(),
                                 {'X-CMS': '1', 'Cookie': self.owner.cookie})
        self.assertEqual(s, 200, raw)
        self.addCleanup(lambda: base.request('POST', '/admin/api/file?path=index.html', page.encode(), {'X-CMS': '1', 'Cookie': self.owner.cookie}))

    def post_with(self, slug, html):
        return self.owner.post('blog/item', {'coll': 'posts', 'item': {'title': slug.title(), 'slug': slug, 'status': 'published', 'excerpt': 'x',
                                                                       'body': f'<p>Before</p><div class="cms-html">{html}</div><p>After</p>'}})

    def publish(self):
        self.owner.post('publish', {'note': 'test'})
        return pathlib.Path(base.home) / 'published'

    def upload(self, data, who=None, **q):
        s, _, raw = base.request('POST', '/admin/api/visuals/upload?' + urllib.parse.urlencode(q), data, {'X-CMS': '1', 'Cookie': (who or self.owner).cookie})
        return s, json.loads(raw)

    def uploaded(self, data, **q):
        s, v = self.upload(data, **q)
        self.assertEqual(s, 200, v)
        return v

    def test_charts_is_in_the_library_from_the_start(self):
        self.assertEqual(self.owner.get('visuals')['visuals'][0]['id'], 'charts')
        for kind in charts.TYPE_IDS:
            self.assertIn(f'cmsv--{kind}', self.owner.post('visuals/preview', {'id': 'charts', 'settings': {'kind': kind}})['html'])

    def test_two_charts_on_one_page_have_numbers_of_their_own_and_no_script(self):
        self.put_on_home(self.place(cells=self.CELLS) + self.place(kind='pie', cells=[['', 'A'], ['Only <b>', '77.5']], title="It's \"quoted\""))
        page = self.owner.page('/admin/preview/')
        self.assertIn('Q4', page)
        self.assertIn('77.5', page)
        self.assertIn('It&#x27;s &quot;quoted&quot;', page)
        self.assertNotIn('data-settings', page)
        self.assertNotIn('_cms/visuals', page)

    def test_a_broken_or_lost_marker_leaves_nothing(self):
        self.put_on_home('<figure data-cms-visual="gone"><figcaption>Gone</figcaption></figure><figure data-cms-visual="charts" data-settings=\'{"cells":[["","A"],["x","many"]]}\'>'
                         '<figcaption>Broken</figcaption></figure><figure data-cms-visual="charts" data-settings="{nonsense"><figcaption>Sample</figcaption></figure>')
        page = self.owner.page('/admin/preview/')
        self.assertNotIn('Gone</figcaption>', page)
        self.assertNotIn('Broken</figcaption>', page)
        self.assertIn('cmsv--column', page)

    def test_what_cannot_be_drawn_is_said(self):
        s, out = self.owner.call('POST', 'visuals/preview', {'id': 'charts', 'settings': {'cells': [['', 'A'], ['x', 'many']]}})
        self.assertNotEqual(s, 200)
        self.assertIn('“many”', str(out))

    def test_a_post_keeps_the_settings_and_drops_the_rest(self):
        marker = self.place(cells=self.CELLS, title='A & "B"')
        it = self.owner.post('blog/item', {'coll': 'posts', 'item': {'title': 'Charted', 'slug': 'charted', 'status': 'draft',
                                                                     'body': f'<p>Before</p><div class="cms-html">{marker}</div>' + marker.replace('><', ' onclick="x()"><script>bad()</script><', 1)}})
        stored = (it.get('item') or it)['body']
        for m in re.findall(r'data-settings=("[^"]*"|\'[^\']*\')', stored):
            self.assertEqual(json.loads(html.unescape(m[1:-1]))['title'], 'A & "B"')
        self.assertEqual(stored.count('data-settings='), 2)
        self.assertNotIn('onclick', stored)
        self.assertNotIn('bad()', stored)
        self.assertIn('“Charted”', self.owner.get('visuals')['usedOn']['charts'])

    def test_the_published_site_has_the_chart_and_feeds_have_its_numbers(self):
        marker = self.place(cells=self.CELLS)
        self.put_on_home(marker)
        self.post_with('out-now', marker)
        out = self.publish()
        for page in ('index.html', 'blog/out-now/index.html'):
            text = (out / page).read_text(encoding='utf-8')
            chart_ = text[text.index('class="cmsv '):]
            self.assertEqual(len(svgs(chart_[:chart_.index('</figure>')])), 2, page)
            self.assertIn('@container', text)
            self.assertIn('>74</td>', text)
            self.assertIn('| Q4 | 57 | 74 |', (out / page).with_suffix('.md').read_text(encoding='utf-8'))
        for feed in ('blog/feed.xml', 'blog/feed.json'):
            text = (out / feed).read_text(encoding='utf-8')
            self.assertIn('74</td>', text)
            self.assertNotIn('data-cms-visual', text)
            self.assertNotIn('<svg', text)

    def test_only_real_colours_are_kept(self):
        v = self.owner.post('visuals/preview', {'id': 'charts', 'settings': {'colors': {'2025': 'red;background:url(//x)', '2026': '#112233'}}})
        self.assertIn('#112233', v['html'])
        self.assertNotIn('url(', v['html'] + v['marker'])

    # ---- uploaded ones

    def test_an_uploaded_one_is_published_with_its_files_only_where_it_is(self):
        v = self.uploaded(zipped(**WIDGET), file='ask.zip', name='Ask them')
        self.assertEqual((v['name'], v['left']), ('Ask them', ['notes.md']))
        first, second = self.place(v['id'], values={'question': 'Is it <b>safe</b>?', 'to': '/about'}), self.place(v['id'], values={'question': 'Another'})
        self.assertNotIn('<script', self.owner.post('visuals/preview', {'id': v['id'], 'settings': {}})['html'])
        self.put_on_home(first + second)
        self.post_with('custom', first)
        draft = self.owner.page('/admin/preview/')
        self.assertEqual(draft.count(f'src="/admin/preview/_cms/visuals/{v["id"]}/widget.js"'), 1)
        s, head, raw = base.request('GET', f'/admin/preview/_cms/visuals/{v["id"]}/widget.js', headers={'Cookie': self.owner.cookie})
        self.assertEqual((s, b'currentScript' in raw, 'javascript' in head['content-type']), (200, True, True))
        out = self.publish()
        self.assertEqual((out / f'_cms/visuals/{v["id"]}/img/logo.png').read_bytes(), b'\x89PNG')
        for page in ('index.html', 'blog/custom/index.html'):
            text = (out / page).read_text(encoding='utf-8')
            self.assertEqual(len(re.findall(r'<script[^>]+/widget[^>]*[.]js', text)), 1, page)
            self.assertIn('Is it &lt;b&gt;safe&lt;/b&gt;?</a> {{unknown}}', text)
            mounts = [json.loads(html.unescape(m[1:-1])) for m in re.findall(r'data-values=("[^"]*"|\'[^\']*\')', text)]
            self.assertEqual(mounts[0], {'question': 'Is it <b>safe</b>?', 'to': '/about', 'loud': False, 'size': 'Small'})
            self.assertEqual([m['question'] for m in mounts[1:]], ['Another'] if page == 'index.html' else [])
            self.assertTrue((out / page).parent.joinpath(re.search(r'<img[^>]+src="([^"]*logo[^"]*)"', text).group(1).split('?')[0]).exists(), page)
        others = [p for p in out.rglob('*.html') if 'data-visual=' not in p.read_text(encoding='utf-8')]
        self.assertTrue(others)
        self.assertFalse([p for p in others if f'visuals/{v["id"]}' in p.read_text(encoding='utf-8')])
        feed = (out / 'blog/feed.xml').read_text(encoding='utf-8')
        self.assertIn('A question and its answer', feed)
        self.assertNotIn('data-visual', feed)

    def test_a_whole_document_goes_in_a_frame_and_is_no_page_of_its_own(self):
        v = self.uploaded(zipped(index_html=FRAME, visual_json={'fields': [{'key': 'question', 'default': 'A & "B"'}]}), file='loop.zip', name='Loop')
        self.put_on_home(self.place(v['id']))
        out = self.publish()
        doc = html.unescape(re.search(r'srcdoc="([^"]*)"', (out / 'index.html').read_text(encoding='utf-8')).group(1))
        self.assertIn('<h1>A &amp; &quot;B&quot;</h1>', doc)
        self.assertIn('const t = "{{question}}";', doc)
        self.assertIn('{"question":"A & \\"B\\""}', doc)
        self.assertFalse(list((out / '_cms').rglob('*.html')))

    def test_a_table_field_is_a_table_without_the_script(self):
        v = self.uploaded(zipped(bars_js='1', bars_html='<div>{{rows}}</div>', visual_json={'fields': [{'key': 'rows', 'type': 'table', 'default': [['Name', 'Amount'], ['A', 1]]}]}), file='b.zip')
        out = self.owner.post('visuals/preview', {'id': v['id'], 'settings': {'values': {'rows': [['Name', 'Amount'], ['<i>', '9']]}}})
        self.assertIn('<tr><td>&lt;i&gt;</td><td>9</td></tr>', out['html'])
        self.assertEqual(out['settings']['values']['rows'][1], ['<i>', '9'])

    def test_new_files_reach_every_place_and_keep_its_words(self):
        v = self.uploaded(zipped(**WIDGET), file='a.zip', name='Again')
        self.put_on_home(self.place(v['id'], values={'question': 'Mine', 'size': 'Large'}))
        s, v2 = self.upload(zipped(new_js='1', new_html='<p>{{question}}/{{size}}</p>', visual_json={'fields': [FIELDS[0], {'key': 'size', 'type': 'number', 'default': 3}]}), file='b.zip', id=v['id'])
        self.assertEqual((s, v2['name'], v2['files']), (200, 'Again', ['new.js']))
        self.assertIn('<p>Mine/3</p>', self.owner.page('/admin/preview/'))
        kept = pathlib.Path(base.home) / 'cms-data' / 'visual-files' / v['id']
        self.assertEqual(sorted(p.name for p in kept.rglob('*')), ['new.js'])
        s, out = self.owner.call('POST', 'visuals/delete', {'id': v['id']})
        self.assertNotEqual(s, 200)
        self.assertIn('on /', str(out))

    def test_data_files_of_an_upload_are_not_records(self):
        v = self.uploaded(zipped(a_js='1', a_json={'id': 'fake', 'files': []}), file='a.zip', name='With data')
        ids = [x['id'] for x in self.owner.get('visuals')['visuals']]
        self.assertIn(v['id'], ids)
        self.assertNotIn('fake', ids)

    def test_deleting_takes_the_files_away(self):
        v = self.uploaded(zipped(**WIDGET), file='a.zip', name='Short lived')
        self.owner.post('visuals/delete', {'id': v['id']})
        self.assertFalse((pathlib.Path(base.home) / 'cms-data' / 'visual-files' / v['id']).exists())
        self.assertNotEqual(self.owner.call('POST', 'visuals/delete', {'id': 'charts'})[0], 200)

    def test_only_people_with_code_access_change_the_library(self):
        v = self.uploaded(zipped(**WIDGET), file='a.zip', name='Guarded')
        editor, reviewer = base.Person(base.EDITOR), base.Person(base.REVIEWER)
        for who in (editor, reviewer):
            self.assertEqual(self.upload(zipped(a_js='1'), who=who, file='a.zip', name='Mine')[0], 403)
            self.assertEqual(self.upload(zipped(a_js='1'), who=who, file='a.zip', id=v['id'])[0], 403)
            for route in ('visuals/save', 'visuals/delete'):
                self.assertEqual(who.call('POST', route, {'id': v['id'], 'name': 'x'})[0], 403)
            self.assertFalse(who.get('visuals')['canUpload'])
        self.assertIn('Edited', self.place(v['id'], who=editor, values={'question': 'Edited'}))
        s, out = editor.call('POST', 'visuals/preview', {'id': v['id'], 'settings': {'values': {'to': 'javascript:alert(1)'}}})
        self.assertNotEqual(s, 200)
        self.assertIn('not an address', str(out))
        self.assertNotEqual(base.request('GET', '/admin/api/visuals')[0], 200)
        # written into a page by hand, a bad address is the default again
        self.put_on_home(f'<figure data-cms-visual="{v["id"]}" data-settings=\'{{"values":{{"to":"javascript:alert(1)"}}}}\'></figure>')
        page = self.owner.page('/admin/preview/')
        self.assertNotIn('javascript:alert', page)
        self.assertIn('/pricing', page)


if __name__ == '__main__':
    unittest.main()
