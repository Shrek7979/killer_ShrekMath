"""8단계 분석 보강(rev). 기존 anatomy/<id>.json 을 읽어 풍부한 설명을 덧입힌다.
spec(json list) 항목:
 {"n":사이트번호, "wrong":"예상 오답 **숫자** — 이유", "intro":[문단,문단],
  "why":{"C1":"조건이 뜻하는 것·쓰이는 곳", ...}, "label":{"C3":"라벨"}(선택),
  "concepts":[[제목,[문단,...]],...], "traps":[[제목,"C2",[문단,...]],...],
  "v2":[제목,도입,본문,정답,힌트], "line":"한 줄 정리"(선택)}
풀이 단계는 건드리지 않되, '이다.'처럼 문장 중간에서 잘린 단계는 앞 단계에 붙인다.
검사: 조건마다 why, 개념 2개 이상·충분한 길이, 함정 2개 이상, 변형 2개, 오답에 숫자, KaTeX."""
import json,sys,subprocess,os,re
R='/home/claude/ks/'
FRAG=re.compile(r'^\s*(이다|이고|이며|이므로|이면|와 같다|과 같다|를 얻는다|을 얻는다|이 된다|가 된다|에서|이 성립|가 성립|따라서 이다)')
spec=json.load(open(os.path.join('/home/claude/tools',sys.argv[1]),encoding='utf-8'))
out=[];errs=[]
for it in spec:
    n=it['n']; d=json.load(open(f'{R}site/data/{n}.json',encoding='utf-8')); qid=d['id']
    A=json.load(open(f'{R}anatomy/{qid}.json',encoding='utf-8'))
    cids=[c['id'] for c in d['conds']]
    # 조각난 단계 병합: 원래 번호 → 새 번호
    st=[];m={}
    for i,s in enumerate(A['steps']):
        if st and FRAG.match(s['text']):
            p=st[-1]; p['text']=p['text'].rstrip()+' '+s['text'].lstrip(); p['uses']=sorted(set(p['uses'])|set(s['uses']))
        else: st.append(dict(s))
        m[i+1]=len(st)
    for c in A['conds'].values(): c['uses']=sorted(set(m[u] for u in c['uses'] if u in m))
    A['steps']=st
    w=it['wrong']
    if not re.search(r'\d',w): errs.append(f'#{n} 오답에 숫자 없음')
    A['wrong']=w
    A['intro']=it['intro']
    if len(it['intro'])<2: errs.append(f'#{n} 도입 2문단 미만')
    for k in cids:
        if k not in A['conds']: A['conds'][k]={'label':'','why':'','uses':[]}
        if k in it.get('label',{}): A['conds'][k]['label']=it['label'][k]
        if k not in it['why']: errs.append(f'#{n} {k} why 없음'); continue
        A['conds'][k]['why']=it['why'][k]
        if len(it['why'][k])<15: errs.append(f'#{n} {k} why 너무 짧음')
        if not A['conds'][k]['label']: errs.append(f'#{n} {k} 라벨 없음')
    A['concepts']=[{'h':h,'p':p} for h,p in it['concepts']]
    if len(A['concepts'])<2 or sum(len(''.join(c['p'])) for c in A['concepts'])<200: errs.append(f'#{n} 개념 부족')
    A['traps']=[{'h':h,'cond':c,'text':t} for h,c,t in it['traps']]
    for t in A['traps']:
        if t['cond'] not in cids: errs.append(f"#{n} 함정 cond {t['cond']} 없음")
    if len(A['traps'])<2 or sum(len(''.join(t['text'])) for t in A['traps'])<200: errs.append(f'#{n} 함정 부족')
    v1=A['variants'][0]
    h,lead,body,ans,hint=it['v2']
    A['variants']=[v1,{'h':h,'lead':lead,'body':[body],'answer':ans,'hint':hint}]
    if it.get('line'): A['line']=it['line']
    out.append((qid,A))
blob=json.dumps([a for _,a in out],ensure_ascii=False)
open('/tmp/_k.json','w',encoding='utf-8').write(blob)
r=subprocess.run(['node','/home/claude/tools/kcheck.js'],capture_output=True,text=True)
if r.stdout.strip(): errs+=r.stdout.strip().split('\n')
if errs: print('\n'.join(errs)); sys.exit(1)
for i,A in out: json.dump(A,open(f'{R}anatomy/{i}.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
print('OK',len(out),'개 보강:',', '.join(i for i,_ in out))
