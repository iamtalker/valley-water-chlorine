"""공공데이터포털에서 계곡수 수질검사 파일(지금 것과 지난 네 개)을 work/에 받는다. 다운로드 단추와 같은 순서를 따른다."""
import json
import urllib.parse
import urllib.request
from pathlib import Path

WORK = Path(__file__).parent / 'work'
SITE = 'https://www.data.go.kr'
PK = '15093949'
FILES = {  # 올린 해: 파일 번호
    '2021': 'd26b7945-b24b-42d0-be58-dbf25370ba57', '2022': '551d5c15-2683-446e-b889-e3fb24a14476',
    '2023': 'ad871e79-14f9-4741-9467-de7d5afa8e98', '2024': 'e54df24a-ce4e-4bce-b63d-e091179cff3f',
    '2025': '4001aa89-4ca8-4c67-8973-e7f93ec21872'}


def get(path, **q):
    r = urllib.request.Request(f'{SITE}{path}?{urllib.parse.urlencode(q)}', headers={'User-Agent': 'Mozilla/5.0', 'Referer': SITE + '/'})
    return urllib.request.urlopen(r, timeout=90).read()


if __name__ == '__main__':
    WORK.mkdir(exist_ok=True)
    for name, uddi in FILES.items():
        j = json.loads(get('/tcs/dss/selectFileDataDownload.do', publicDataPk=PK, publicDataDetailPk='uddi:' + uddi))
        b = get('/cmm/cmm/fileDownload.do', atchFileId=j['atchFileId'], fileDetailSn=j['fileDetailSn'], dataNm=j['dataSetFileDetailInfo']['dataNm'])
        (WORK / f'{name}.csv').write_bytes(b)
        print(name, len(b))
