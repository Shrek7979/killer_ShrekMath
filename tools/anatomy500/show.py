"""python3 show.py A B : 문항·현재 분석 요약"""
import json,sys
R='/home/claude/ks/'
for n in range(int(sys.argv[1]),int(sys.argv[2])+1):
    d=json.load(open(f'{R}site/data/{n}.json',encoding='utf-8'));A=json.load(open(f"{R}anatomy/{d['id']}.json",encoding='utf-8'))
    print(f"=== #{n} {d['id']} | 답 {d['answer']} | {d['topic']}")
    for c in d['conds']: print(f"  {c['id']}[{A['conds'].get(c['id'],{}).get('label','')}]: {c['text']}")
    for i,s in enumerate(A['steps']): print(f"  ({i+1}){s['title']}: {s['text']}")
    v=A['variants'][0]; print('  V1:',v['h'],'|',v['answer'])
