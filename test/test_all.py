import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
import build

D = json.loads((ROOT / 'data/result.json').read_text(encoding='utf-8'))
PAGE = (ROOT / 'index.html').read_text(encoding='utf-8')
README = (ROOT / 'README.md').read_text(encoding='utf-8')


class Rules(unittest.TestCase):
    def test_group_edges(self):
        self.assertEqual([build.group(x) for x in (0, .05, .1, .19, .2, 4)], ['0', '0.1 미만', '0.1~0.2 미만', '0.1~0.2 미만', '0.2 이상', '0.2 이상'])

    def test_region_names_join_over_years(self):
        self.assertEqual(build.region('전남광주통합특별시  순천시'), build.region('전라남도 순천시'))
        self.assertEqual(build.region('강원도 정선군'), build.region('강원특별자치도 정선군'))
        self.assertEqual(build.region('대구광역시', '경상북도 군위군 고로면'), '대구 군위군')

    def test_or_known_value(self):
        row = lambda cl, tc: {'region': 'a', 'year': '1', 'cl': cl, 'tc': tc}
        rows = [row(0, True)] * 2 + [row(0, False)] * 8 + [row(1, True)] * 1 + [row(1, False)] * 9
        self.assertAlmostEqual(build.stratified_or(rows), 2 * 9 / (8 * 1))


    def test_again_counts(self):
        h = {'a': {2015: True, 2016: True, 2017: True, 2018: True}, 'b': {2015: False, 2017: True}}
        a = build.again(h)
        self.assertEqual((a['지난해 부족'], a['지난해 충분'], a['3번'], a['0번']), ([3, 3], [0, 0], [1, 1], [0, 0]))

    def test_even_needs_ten_and_above_limit(self):
        row = lambda cl: {'region': 'a', 'year': '1', 'cl': cl}
        self.assertEqual(build.even([row(.15)] * 10 + [row(0)])[0], {'a': {'1': [.15, .15, 10, 10]}})
        self.assertEqual(build.even([row(.15)] * 9)[0], {})
        self.assertEqual(build.even([row(.06)] * 10)[0], {})

    def test_swings(self):
        self.assertEqual(build.swings({'a': {'2015': [10, 0], '2016': [10, 9], '2018': [10, 0]}, 'b': {'2015': [9, 0], '2016': [9, 9]}}), [1, 1])


class Numbers(unittest.TestCase):
    def test_again_text(self):
        for part, col in (('again_old', 1), ('again_new', 2)):
            for k in ('0번', '1번', '2번', '3번'):
                n, c = D[part][k]
                self.assertIn(f'{100 * c / n:.0f}% ({c}/{n:,})', README)
        n, c = D['again_new']['3번']; m, e = D['again_new']['0번']
        self.assertEqual((round(100 * c / n), round(100 * e / m), D['swings']), (80, 14, [317, 63]))
        b = D['region']['경북 봉화군']
        text = ', '.join(f'{y}년 {b[y][0]}곳 중 {b[y][1]}곳' for y in ('2023', '2024', '2025'))
        for s in (text, '317번 중 63번', f"{D['even_of'][0]}번 있습니다"):
            self.assertIn(s, PAGE); self.assertIn(s, README)

    def test_totals_agree(self):
        n = sum(x['n'] for x in D['dose'].values())
        self.assertEqual(n, 13460)
        self.assertEqual(n, sum(c[0] for c in D['year'].values()))
        self.assertEqual(sum(x['tc'] for x in D['dose'].values()), sum(c[3] for c in D['year'].values()))
        self.assertEqual(D['year']['2025'][:2], [1164, 361])

    def test_text_matches_data(self):
        d = D['dose']; w = D['without_jeongseon']; pc = lambda x, k: 100 * x['tc'] / x['n'] if k is None else 100 * x[k] / x['n']
        self.assertEqual(f"{pc(d['0'], None):.1f} {pc(d['0.2 이상'], None):.2f} {pc(d['0'], 'thm'):.0f}", '3.8 0.15 27')
        self.assertEqual(f"{pc(w['0'], None):.1f} {pc(w['0.2 이상'], None):.2f}", '3.1 0.15')
        self.assertEqual(round(100 * sum(c[1] for c in D['year'].values()) / 13460), 39)
        p = D['same_place']
        self.assertEqual((p[0], f'{100*p[2]/p[1]:.1f}', f'{100*p[4]/p[3]:.1f}'), (1623, '3.5', '0.1'))
        self.assertEqual(D['kind2025'], {'마을상수도': [183, 40, 2], '소규모급수시설': [981, 321, 4]})
        g = D['region']['경남 거창군']
        self.assertEqual([round(100 * g[y][1] / g[y][0]) for y in ('2016', '2017', '2018')], [47, 53, 38])
        self.assertTrue(all(g[str(y)][1] == 0 for y in range(2019, 2026)))
        self.assertEqual(D['region']['강원 인제군']['2024'][0], 50)
        self.assertNotIn('2025', D['region']['강원 인제군'])
        self.assertEqual((D['ground2024']['0']['n'], D['ground2024']['0']['tc'], D['ground2024']['0.2 이상']['n'], D['ground2024']['0.2 이상']['tc']), (1283, 10, 4604, 0))
        for s in ('13,460', '3.8%', '0.15%', '1,623곳', '3.5%'):
            self.assertIn(s, PAGE); self.assertIn(s, README)

    def test_no_facility_names(self):
        self.assertTrue(all(re.fullmatch(r'[가-힣]+( [가-힣]+)?', k) for k in D['region']))
        self.assertNotIn('place', json.dumps(D['region']))


if __name__ == '__main__':
    unittest.main()
