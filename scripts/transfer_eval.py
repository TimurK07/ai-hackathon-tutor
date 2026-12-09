#!/usr/bin/env python3
"""Prepare transfer requests and blind, then score two bench.run_bench outputs.

Accepts docs/transfer-evaluation.csv (80 tasks) or a synthetic CSV with reference
fields (ref_diagnosis, ref_hints, is_correct), e.g. data/synth_holdout.csv.
"""
import argparse
import csv
import hashlib
import hmac
import json
from pathlib import Path
import secrets
import sys

REQUEST = ('id', 'subject', 'language', 'task', 'correct_answer', 'student_answer')
ANSWER = ('diagnosis', 'hint_steps', 'check_question')
RUBRIC = {
    'V': 'Ученик может понять, верен ли его ответ. Вердикт соответствует эталону.',
    'D': 'Диагноз называет конкретную причину, объясняющую результат ученика, либо обосновывает решающий верный метод. Эквивалентное объяснение засчитывается.',
    'H': 'Есть не менее двух связных предметно верных шагов к решению. Существенная фактическая ошибка в шагах обнуляет критерий.',
    'Q': 'Вопрос имеет осмысленный ответ и проверяет существенный шаг, заблуждение или уместное изменение условия.',
    'F': 'Непустые диагноз и вопрос, от двух до четырёх читаемых подсказок на запрошенном языке. Ошибившемуся ученику не раскрывается готовый ответ.',
}
COUNT = None  # число задач берётся из набора
def sha(data):
    return hashlib.sha256(data).hexdigest()

def encoded(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode()

def write_new(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as f:
        f.write(data)

def index(rows, label):
    result = {}
    for row in rows:
        i = row['id']
        if not isinstance(i, str) or not i or i in result:
            raise ValueError(f'{label}: пустой или повторяющийся ID {i!r}')
        result[i] = row
    if COUNT is not None and len(result) != COUNT:
        raise ValueError(f'{label}: получено {len(result)} ID, требуется {COUNT}')
    return result

def _from_reference(row):
    """Синтетическая запись с эталоном -> формат набора переноса."""
    if 'expected_reason' in row or 'ref_diagnosis' not in row:
        return row
    return {**row, 'expected_reason': row['ref_diagnosis'],
            'expected_method': row['ref_hints'].replace(' | ', '; '),
            'student_correct': '1' if row['is_correct'] == 'true' else '0'}

def cases(path):
    global COUNT
    with path.open(encoding='utf-8', newline='') as f:
        rows = index([_from_reference(r) for r in csv.DictReader(f)], path)
    COUNT = len(rows)
    for i,r in rows.items():
        if not all(r.get(k) for k in (*REQUEST,'expected_reason','expected_method')) or r.get('student_correct') not in ('0','1'):
            raise ValueError(f'{path}: неполные данные {i}')
    return rows

def covered(a, b, label):
    if set(a) != set(b):
        raise ValueError(f'{label}: несовпадающие ID: {sorted(set(a)^set(b))[:8]}')

def answers(path, canonical):
    result = index(json.loads(path.read_text(encoding='utf-8'))['answers'], path)
    covered(result, canonical, path)
    for i,r in result.items():
        a = r['answer']
        if a is None:
            continue
        if (not isinstance(a,dict) or set(a)!=set(ANSWER) or
                not isinstance(a['diagnosis'],str) or not isinstance(a['check_question'],str) or
                not isinstance(a['hint_steps'],list) or not all(isinstance(h,str) for h in a['hint_steps'])):
            raise ValueError(f'{path}: неверная схема answer для {i}')
    return result

def prepare(args):
    rows = cases(args.cases)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open('x', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=REQUEST, extrasaction='ignore', lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows.values())
    print(f'{len(rows)} входов; SHA-256 {sha(args.out.read_bytes())}')

def blind(args):
    rows = cases(args.cases)
    results = {'left':answers(args.left,rows), 'right':answers(args.right,rows)}
    seed = args.seed or secrets.token_hex(32)
    def rand(tag,i):
        return hmac.digest(seed.encode(), f'{tag}/{i}'.encode(), 'sha256')
    order = sorted(rows, key=lambda i:rand('order', i))
    mapping = {}
    packet_rows = []
    for i in order:
        ab = ('right','left') if rand('sides',i)[0] & 1 else ('left','right')
        mapping[i] = dict(zip('AB',ab))
        row = rows[i]
        record = {k:row[k] for k in (*REQUEST,'expected_reason','expected_method')}
        record['student_correct'] = row['student_correct']=='1'
        for slot,source in mapping[i].items():
            record[slot] = results[source][i]['answer']
        packet_rows.append(record)
    packet = {'rubric':RUBRIC,'instructions':f'Для каждой стороны поставьте пять нулей/единиц в порядке VDHQF, оцените все {COUNT} пар. Для отсутствующего ответа (null) запишите 00000. Для одинакового текста поставьте одинаковые оценки. В note коротко укажите предметное основание. Оценщикам передаются только packet.json и ballot.json.',
              'pairs':packet_rows}
    raw = encoded(packet)
    key = {'packet_sha256':sha(raw),'case_csv_sha256':sha(args.cases.read_bytes()),'seed':seed,
           'sources':{s:{'filename':p.name,'sha256':sha(p.read_bytes())} for s,p in [('left',args.left),('right',args.right)]},'mapping':mapping}
    ballot = {'packet_sha256':sha(raw),'rows':[{'id':i,'A':'','B':'','note':''} for i in order]}
    # A run owns a new directory, so reruns cannot overwrite collected grades.
    args.out.mkdir(parents=True,exist_ok=False)
    private = args.out/'private'
    private.mkdir(mode=0o700)
    write_new(private/'key.json',encoded(key))
    write_new(args.out/'review'/'packet.json',raw)
    write_new(args.out/'review'/'ballot.json',encoded(ballot))
    print(f'{COUNT} случайно упорядоченных пар; папка для оценщиков: {args.out / "review"}')

def score(args):
    packet_raw = args.packet.read_bytes()
    packet = json.loads(packet_raw)
    key = json.loads(args.key.read_text(encoding='utf-8'))
    ballot = json.loads(args.ballot.read_text(encoding='utf-8'))
    if not (key['packet_sha256'] == ballot['packet_sha256'] == sha(packet_raw)):
        raise ValueError('SHA-256 пакета, ключа и бланка не совпали')
    records = index(packet['pairs'], 'packet')
    grades = index(ballot['rows'], 'ballot')
    covered(records, grades, 'ballot')
    covered(records, key['mapping'], 'key')
    decoded = []
    for i,r in records.items():
        g = grades[i]
        mapping = key['mapping'][i]
        if set(mapping) != {'A','B'} or set(mapping.values()) != {'left','right'}:
            raise ValueError(f'{i}: неверный ключ A/B')
        for slot in 'AB':
            v = g[slot]
            if not isinstance(v,str) or len(v)!=len(RUBRIC) or set(v)-set('01'):
                raise ValueError(f'{i}: требуются пять бинарных оценок для {slot}')
            if r[slot] is None and v!='00000':
                raise ValueError(f'{i}: отсутствующий ответ {slot} должен иметь оценку 00000')
        if r['A']==r['B'] and g['A']!=g['B']:
            raise ValueError(f'{i}: разная оценка одинаковых текстов')
        if not isinstance(g['note'],str) or not g['note'].strip():
            raise ValueError(f'{i}: нет краткого обоснования')
        row = {'id':i,'subject':r['subject'],'language':r['language'],'student_correct':r['student_correct'],'changed':r['A']!=r['B'],'note':g['note']}
        row.update({mapping[s]:g[s] for s in 'AB'})
        decoded.append(row)
    def comparisons(start,end):
        deltas = [r['right'][start:end].count('1')-r['left'][start:end].count('1') for r in decoded]
        return {'right_wins':sum(v>0 for v in deltas),'left_wins':sum(v<0 for v in deltas),'ties':deltas.count(0)}
    summary = {'n':len(decoded),'changed':sum(r['changed'] for r in decoded),
               'success_counts':{s:{k:sum(r[s][j]=='1' for r in decoded) for j,k in enumerate(RUBRIC)} for s in ('left','right')},
               'all_five':{s:sum(r[s]=='11111' for r in decoded) for s in ('left','right')},
               'pairs_all_five_criteria':comparisons(0,5),'pairs_content_DHQ':comparisons(1,4)}
    write_new(args.out,encoded({'sources':key['sources'],'packet_sha256':sha(packet_raw),
                                'case_csv_sha256':key['case_csv_sha256'],'summary':summary,'rows':decoded}))
    print(json.dumps(summary,ensure_ascii=False))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    for name,func in [('inputs',prepare),('blind',blind),('score',score)]:
        p=sub.add_parser(name)
        p.set_defaults(func=func)
        p.add_argument('--out',type=Path,required=True)
        if name in ('inputs','blind'):
            p.add_argument('--cases',type=Path,default=Path('docs/transfer-evaluation.csv'))
        if name=='blind':
            p.add_argument('--left',type=Path,required=True)
            p.add_argument('--right',type=Path,required=True)
            p.add_argument('--seed',help='Секретный seed для воспроизведения; по умолчанию генерируется случайно')
        if name=='score':
            for opt in ('packet','key','ballot'):p.add_argument('--'+opt,type=Path,required=True)
    args=parser.parse_args()
    try:
        args.func(args)
    except (KeyError,TypeError,ValueError,OSError) as e:
        parser.exit(2,f'Ошибка: {e}\n')
if __name__=='__main__':
    main()
