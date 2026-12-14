"""Local bilingual issue vocabulary; no network or AI calls."""
import re
import unicodedata

VERSION = '1.1'
# Each entry: Korean label, aliases used both for detection and matching.
GROUPS = {
 '중국': ['중국','china','chinese','hong kong'],
 '미국': ['미국','united states','u.s.','us'],
 '반도체': ['반도체','semiconductor','semiconductors','chip','chips','gpu','gpus','advanced computing'],
 '수출': ['수출','export','exports','export control','export controls','export restrictions','export licensing','export license'],
 '규제': ['규제','regulation','regulations','restrictions','licensing requirements','export controls','export administration regulations','bureau of industry and security','trade restrictions'],
 '실적': ['실적','earnings','revenue','net income','profit','gross margin','operating income'],
 '공급망': ['공급망','supply chain','manufacturing','inventory','suppliers'],
 '인공지능': ['인공지능','ai','artificial intelligence','ai accelerator'],
 '경쟁': ['경쟁','competition','competitor','competitors','market share'],
 '데이터센터': ['데이터센터','데이터 센터','data center','data centers','datacenter','datacenters','data-center','data-centers'],
 '수요': ['수요','demand','orders','order backlog','customer demand'],
 '공급': ['공급','supply','capacity','production'],
 '부족': ['부족','shortage','shortages','supply constraint','supply constraints','supply constrained'],
 '금리': ['금리','interest rate','interest rates','policy rate','federal funds rate'],
 '인하': ['인하','rate cut','rate cuts','rate reduction','lower rates','easing'],
 '인상': ['인상','increase','hike','rate hike','higher rates'],
 '관세': ['관세','tariff','tariffs','import duty','import duties'],
 '전망': ['전망','outlook','forecast','forecasts','guidance'],
 '시장': ['시장','market','markets'],
 '위험': ['위험','risk factors','material adverse effect','uncertainty'],
 '투자': ['투자','investment','capital expenditure','capex'],
 '물가': ['물가','inflation','consumer price index','cpi'],
 '환율': ['환율','exchange rate','foreign exchange','currency'],
 '성장': ['성장','growth','expansion'],
 '엔비디아': ['엔비디아','nvidia','nvda'],
}
CONTEXT = {'엔비디아','미국'}
STOP = {'the','and','for','with','of','in','on','to','a','an','is','are','관련','분석','대한','영향','이슈','현황','및'}

def normalize(value):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', str(value)).casefold()).strip()

def contains_keyword(text, keyword):
    text, keyword = normalize(text), normalize(keyword)
    if not keyword: return False
    if re.search('[가-힣]', keyword): return keyword in text
    return bool(re.search(r'(?<!\w)'+re.escape(keyword)+r'(?!\w)', text))

def parse_issue(issue):
    text = normalize(issue)
    if not text: raise ValueError('분석 이슈를 입력해주세요.')
    groups, context, spans = {}, {}, []
    # Prefer long matches so 공급망 does not activate 공급 as a second concept.
    aliases = sorted(((normalize(a),k) for k, values in GROUPS.items() for a in values), key=lambda x: -len(x[0]))
    for alias, label in aliases:
        pattern = re.escape(alias) if re.search('[가-힣]',alias) else r'(?<!\w)'+re.escape(alias)+r'(?!\w)'
        for m in re.finditer(pattern,text):
            if any(m.start()<b and m.end()>a for a,b in spans): continue
            spans.append(m.span())
            (context if label in CONTEXT else groups)[label] = GROUPS[label][:]
    residue = ''.join(' ' if any(a<=i<b for a,b in spans) else ch for i,ch in enumerate(text))
    unknown = []
    for token in re.findall(r'[가-힣]+|[a-z][a-z0-9-]*', residue):
        if token in STOP or len(token)<2: continue
        if token not in unknown: unknown.append(token)
    # Literal fallback preserves unknown terms; does not pretend to translate them.
    for token in unknown: groups.setdefault(token,[token])
    if not groups: groups = dict(context)
    if not groups: groups = {text:[text]}
    return {'groups':groups,'context':context,'unknown_terms':unknown,
            'untranslated_terms':[x for x in unknown if re.search('[가-힣]',x)], 'additional_api_tokens':0}

def extract_keyword_groups(issue):
    return parse_issue(issue)['groups']

def english_terms(issue):
    return list(dict.fromkeys(a for values in extract_keyword_groups(issue).values() for a in values if not re.search('[가-힣]',a)))

def government_terms(issue):
    groups=extract_keyword_groups(issue)
    preferred={'수출':['export controls','export restrictions'],'규제':['export administration regulations'],'반도체':['semiconductor','advanced computing'],'인공지능':['artificial intelligence'],'데이터센터':['data center','datacenter'],'수요':[],'시장':[],'성장':[],'실적':[],'전망':[],'금리':['interest rates','federal funds rate'],'인하':[],'인상':[],'관세':['tariffs'],'공급':[],'부족':[],'중국':['China'],'공급망':['supply chain']}
    terms=[]
    for label, aliases in groups.items():
        terms.extend(preferred.get(label,[a for a in aliases if not re.search('[가-힣]',a)][:1]))
    return list(dict.fromkeys(terms))[:8]

def self_test():
    for issue in ['중국 반도체 수출 규제','엔비디아 AI 데이터센터 수요','엔비디아 실적 전망','미국 금리 인하','GPU 공급 부족','반도체 관세 인상','AI 반도체 시장 경쟁','양자컴퓨팅','quantum computing']:
        print(issue, '=>', list(extract_keyword_groups(issue)))
    assert set(extract_keyword_groups('엔비디아 AI 데이터센터 수요')) == {'인공지능','데이터센터','수요'}
    assert '공급' not in extract_keyword_groups('공급망')
    assert not contains_keyword('said','ai')
    assert parse_issue('양자컴퓨팅')['untranslated_terms'] == ['양자컴퓨팅']
    print('SELF TEST PASS - API calls: 0')

if __name__=='__main__': self_test()
