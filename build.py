"""work/의 원자료를 시군별 합계로 줄여 data/result.json을 만든다. 시설 이름과 주소는 싣지 않는다."""
import collections
import csv
import io
import json
import re
from pathlib import Path

HERE = Path(__file__).parent
YEARS = [str(y) for y in range(2015, 2026)]
# 같은 해가 여러 파일에 있으면 그 해를 가장 많이 담은 파일을 쓴다
SOURCE = {y: '2022' for y in YEARS[:7]} | {'2022': '2023', '2023': '2023', '2024': '2024', '2025': '2025'}
LOW = 0.1
SHORT = {'강원특별자치도': '강원', '강원도': '강원', '경기도': '경기', '경상남도': '경남', '경상북도': '경북', '전라남도': '전남',
         '전남광주통합특별시': '전남', '전라북도': '전북', '전북특별자치도': '전북', '충청남도': '충남', '충청북도': '충북'}


def region(name, addr=''):
    name = re.sub(r'\s+', ' ', name).strip()
    if '군위군' in name or '군위군' in addr:
        return '대구 군위군'
    head, _, tail = name.partition(' ')
    return f'{SHORT[head]} {tail}' if head in SHORT else name.replace('광역시', '')


def group(cl):
    return '0' if cl == 0 else '0.1 미만' if cl < LOW else '0.1~0.2 미만' if cl < 0.2 else '0.2 이상'


def parse(raw, src):
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = raw.decode('cp949')
    for r in csv.DictReader(io.StringIO(text)):
        y = r['검사년도'].strip()[:4]
        yield {'year': y, 'src': src, 'water': r['수원'].strip(), 'kind': (r.get('시설구분') or r.get('수도규모')).strip(),
               'region': region(r.get('수도사업자') or r.get('지역'), r.get('소재지') or r.get('시설주소') or ''),
               'place': (r['시설명'].strip(), (r.get('소재지') or r.get('시설주소') or '').strip()),
               'cl': float(r['잔류염소']), 'tc': r['총대장균군'].strip() == '검출', 'thm': float(r['총트리할로메탄'] or 0) > 0}


def load():
    return [r for f in sorted(set(SOURCE.values())) for r in parse((HERE / 'work' / f'{f}.csv').read_bytes(), f)]


def stratified_or(rows):
    """같은 시군, 같은 해 안에서만 견준 승산비(Mantel-Haenszel)."""
    s = collections.defaultdict(lambda: [0, 0, 0, 0])
    for r in rows:
        s[r['region'], r['year']][(0 if r['cl'] < LOW else 2) + (0 if r['tc'] else 1)] += 1
    return sum(a * d / (a + b + c + d) for a, b, c, d in s.values()) / sum(b * c / (a + b + c + d) for a, b, c, d in s.values())


def summary(rows):
    valley = [r for r in rows if r['water'] == '계곡수' and SOURCE.get(r['year']) == r['src']]
    ground = [r for r in rows if r['water'] == '지하수' and r['src'] == '2024' and r['year'] == '2024']

    def dose(rs):
        out = {g: {'n': 0, 'tc': 0, 'thm': 0} for g in ('0', '0.1 미만', '0.1~0.2 미만', '0.2 이상')}
        for r in rs:
            o = out[group(r['cl'])]
            o['n'] += 1; o['tc'] += r['tc']; o['thm'] += r['thm']
        return out

    reg = collections.defaultdict(dict)
    for r in valley:
        # [시설 수, 0.1 미만, 정확히 0, 균 검출]
        c = reg[r['region']].setdefault(r['year'], [0, 0, 0, 0])
        c[0] += 1; c[1] += r['cl'] < LOW; c[2] += r['cl'] == 0; c[3] += r['tc']
    year = {y: [sum(v[y][i] for v in reg.values() if y in v) for i in range(4)] for y in YEARS}
    h = histories(valley)
    ev, ev_of = even(valley)
    kinds = {}
    for k in ('마을상수도', '소규모급수시설'):
        rs = [r for r in valley if r['year'] == '2025' and r['kind'] == k]
        kinds[k] = [len(rs), sum(r['cl'] < LOW for r in rs), sum(r['tc'] for r in rs)]
    return {'dose': dose(valley), 'ground2024': dose(ground), 'or': round(stratified_or(valley), 1), 'same_place': same_place(valley), 'year': year, 'again': again(h), 'again_new': again(h, 2023), 'again_old': again(h, 2016, 2022),
            'swings': swings(reg), 'even': ev, 'even_of': [sum(map(len, ev.values())), ev_of], 'kind2025': kinds,
            'without_jeongseon': dose([r for r in valley if r['region'] != '강원 정선군']),
            'region': {k: reg[k] for k in sorted(reg) if max(c[0] for c in reg[k].values()) >= 5},
            'small_regions': sum(max(c[0] for c in v.values()) < 5 for v in reg.values())}


def village(addr):
    m = re.findall(r'[가-힣0-9]+(?:읍|면|동|리|가)(?=\s|$|\d)', addr)
    return m[-1] if m else addr


def histories(rows):
    """{(시군, 이름, 마을): {해: 염소가 0.1 미만인가}}. 같은 해에 여러 줄이면 하나라도 미만이면 미만."""
    h = collections.defaultdict(dict)
    for r in rows:
        name, addr = r['place']
        d = h[r['region'], re.sub(r'\s', '', name), village(addr)]
        d[int(r['year'])] = d.get(int(r['year']), False) or r['cl'] < LOW
    return h


def again(h, first=2016, last=2025):
    """앞 결과에 따라 다음이 부족한 비율 [수, 부족]. '앞 세 번'은 앞선 네 해 안의 가장 가까운 세 기록이다."""
    out = {k: [0, 0] for k in ('지난해 부족', '지난해 충분', '0번', '1번', '2번', '3번')}
    for d in h.values():
        for y, low in d.items():
            if not first <= y <= last:
                continue
            keys = [] if y - 1 not in d else ['지난해 부족' if d[y - 1] else '지난해 충분']
            before = [z for z in sorted(d) if y - 4 <= z < y][-3:]
            if len(before) == 3:
                keys.append(f'{sum(d[z] for z in before)}번')
            for k in keys:
                out[k][0] += 1; out[k][1] += low
    return out


def swings(region, least=10, jump=.3):
    """이어진 두 해에 모두 least곳 이상인 시군·해 짝과, 부족 비율이 jump 넘게 바뀐 짝의 수."""
    ch = [abs(v[y][1] / v[y][0] - v[z][1] / v[z][0]) for v in region.values() for y in v for z in [str(int(y) + 1)]
          if z in v and v[y][0] >= least and v[z][0] >= least]
    return [len(ch), sum(c > jump for c in ch)]


def even(rows, least=10, width=.05, share=.9):
    """0이 아닌 값이 least개 이상이고 그 share 이상이 0.1 이상에서 폭 width 안에 모인 시군·해: {시군: {해: [가장 낮은 값, 가장 높은 값, 안에 든 수, 0이 아닌 수]}}"""
    g = collections.defaultdict(list)
    for r in rows:
        if r['cl'] > 0:
            g[r['region'], r['year']].append(round(r['cl'], 3))
    out = collections.defaultdict(dict)
    for (k, y), v in sorted(g.items()):
        inside = max(([x for x in v if a <= x <= round(a + width, 3)] for a in sorted(set(v)) if a >= LOW), key=len, default=[])
        if len(v) >= least and len(inside) >= share * len(v):
            out[k][y] = [min(inside), max(inside), len(inside), len(v)]
    return dict(out), sum(len(v) >= least for v in g.values())


def same_place(rows):
    """염소가 0.1 미만인 해와 이상인 해가 모두 있는 시설만 골라 견준다: [시설, 미만 기록, 균, 이상 기록, 균]"""
    f = collections.defaultdict(list)
    for r in rows:
        f[r['region'], r['place']].append(r)
    both = [v for v in f.values() if len({r['cl'] < LOW for r in v}) == 2]
    low = [r for v in both for r in v if r['cl'] < LOW]
    ok = [r for v in both for r in v if r['cl'] >= LOW]
    return [len(both), len(low), sum(r['tc'] for r in low), len(ok), sum(r['tc'] for r in ok)]


def patterns(region):
    """줄어든 곳: 첫 세 기록 가운데 20곳 이상, 20% 이상인 해가 있고 최근 다섯 기록이 모두 5% 이하.
    이어지는 곳: 최근 네 해 모두 10곳 이상이고 해마다 절반 이상."""
    better, stay = [], []
    for k, v in region.items():
        ys = sorted(v)
        last = ys[-5:]
        if len(ys) >= 8 and ys[-1] == '2025' and any(v[y][0] >= 20 and v[y][1] / v[y][0] >= .2 for y in ys[:3]) and all(v[y][1] / v[y][0] <= .05 for y in last):
            better.append(k)
        if all(y in v and v[y][0] >= 10 and v[y][1] / v[y][0] >= .5 for y in YEARS[-4:]):
            stay.append(k)
    return better, stay


if __name__ == '__main__':
    d = summary(load())
    d['better'], d['stay'] = patterns(d['region'])
    (HERE / 'data').mkdir(exist_ok=True)
    (HERE / 'data/result.json').write_text(json.dumps(d, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print({k: v for k, v in d.items() if k != 'region'})
    for k in d['better'] + d['stay']:
        print(k, {y[2:]: f'{c[1]}/{c[0]}' for y, c in d['region'][k].items()})
