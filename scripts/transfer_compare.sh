#!/usr/bin/env bash
# Run from the repository root on the experiment branch.
set -euo pipefail
: "${TRANSFER_IMAGE:?Set TRANSFER_IMAGE to the immutable image ID}"
[[ "$TRANSFER_IMAGE" =~ ^sha256:[0-9a-f]{64}$ ]]
out=transfer-results
mkdir -p "$out"
stage=$(mktemp -d)
cid=
cleanup() {
  if [[ -n "$cid" ]]; then docker rm -f "$cid" >/dev/null 2>&1 || true; fi
  rm -rf "$stage"
}
trap cleanup EXIT

# Freeze the inputs before either model starts, using ONLY the 16 predeclared strata.
python3 - "$out/inputs.json" <<'PY'
import csv, hashlib, itertools, json, sys
from pathlib import Path
source = Path('docs/transfer-evaluation.csv')
with source.open(encoding='utf-8', newline='') as stream:
    rows = list(csv.DictReader(stream))
assert len(rows) == len({r['id'] for r in rows}) == 80
fields = ('id', 'subject', 'language', 'task', 'correct_answer', 'student_answer')
selected = []
for subject, lang, correct in itertools.product(('math','physics','chemistry','informatics'), ('ru','kk'), ('0','1')):
    group = [r for r in rows if (r['subject'],r['language'],r['student_correct']) == (subject,lang,correct)]
    rank = lambda r: hashlib.sha256(('paired-v1/'+r['id']).encode()).hexdigest()
    row = min(group, key=lambda r: (rank(r),r['id']))
    selected.append({'request':{k:row[k] for k in fields}, 'selection_sha256':rank(row),
                     'student_correct':correct=='1','expected_reason':row['expected_reason'],
                     'expected_method':row['expected_method']})
assert len({r['request']['id'] for r in selected}) == 16
result = {'source':str(source),'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
          'selection':'Minimum SHA256(UTF8("paired-v1/" + id)) per subject, language and correctness. Same order for both models.',
          'records':selected}
Path(sys.argv[1]).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
PY

# Temporary loopback recorder. /tutor runs the shipped uvicorn service and calls
# the shipped llama-server. The recorder preserves the request body and saves
# its raw reply before forwarding it. Evaluation-only reference explanations stay on the host.
cat > "$stage/client.py" <<'PY'
import hashlib
import http.server
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

upstream = 'http://127.0.0.1:8081'
pending = Path('/tmp/paired-current')

def digest(data):
    return hashlib.sha256(data).hexdigest()

def context_file(i):
    return Path('/tmp')/('paired-context-'+i+'.json')

class Recorder(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()

    def do_POST(self):
        if self.path != '/v1/chat/completions':
            self.send_error(404)
            return
        ident = pending.read_text()
        body = self.rfile.read(int(self.headers['Content-Length']))
        try:
            try:
                with urllib.request.urlopen(urllib.request.Request(upstream+self.path,data=body,headers={'Content-Type':'application/json'}),timeout=65) as resp:
                    status, reply = resp.status, resp.read()
            except urllib.error.HTTPError as exc:
                status, reply = exc.code, exc.read()
        except (OSError, TimeoutError) as exc:
            status, reply = 502, json.dumps({'error':str(exc)}).encode()
        try:
            raw = json.loads(reply)['choices'][0]['message']['content']
        except (KeyError,IndexError,TypeError,ValueError):
            raw = None
        record={'llama_http_status':status,'request_sha256':digest(body),'raw':raw,
                'upstream_error':None if status==200 else reply.decode(errors='replace')[:1200]}
        dest=context_file(ident)
        temp=dest.with_suffix('.tmp')
        temp.write_text(json.dumps(record,ensure_ascii=False))
        temp.replace(dest)
        self.send_response(status)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(reply)))
        self.end_headers()
        try:
            self.wfile.write(reply)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self,*args):
        pass

def fallback_trace(req,actual,raw,backend_error):
    # Exercise the service offline twice with the captured raw. The second pass
    # marks only fields that were actually copied from fallback_answer().
    if raw is None and not backend_error:
        return {'state':'unknown','reason':'upstream response not captured'}
    from unittest.mock import patch
    sys.path.insert(0,'/srv/tutor')
    from app import tutor
    service=tutor.Tutor(backend='llamacpp',fewshot_k=0)
    service.backend.generate=lambda *_: 'ERROR: recorded backend failure' if backend_error else raw
    original=service.answer(req)[0].to_dict()
    if actual != original:
        return {'state':'unknown','reason':'raw replay did not reproduce public response'}
    template=tutor.fallback_answer(req)
    marker='___paired_fallback___'
    tagged=tutor.TutorAnswer(marker+'D',[marker+str(i) for i in range(len(template.hint_steps))],marker+'Q')
    with patch.object(tutor,'fallback_answer',return_value=tagged):
        trace=service.answer(req)[0].to_dict()
    used=[]
    if marker in trace['diagnosis']: used.append('diagnosis')
    used.extend('hint_steps['+str(i)+']' for i,h in enumerate(trace['hint_steps']) if marker in h)
    if marker in trace['check_question']: used.append('check_question')
    total=2+len(trace['hint_steps'])
    state='none' if not used else 'full' if len(used)==total else 'partial'
    return {'state':state,'fields':used,'replay_exact':True}

def run():
    inputs=json.load(sys.stdin)['records']
    for item in inputs:
        req=item['request']
        ident=req['id']
        pending.write_text(ident)
        packet=json.dumps(req,ensure_ascii=False).encode()
        headers={}
        status=None
        err=None
        actual=None
        start=time.monotonic()
        try:
            with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8000/tutor',data=packet,headers={'Content-Type':'application/json'}),timeout=75) as resp:
                status=resp.status
                headers=resp.headers
                actual=json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            status=exc.code
            headers=exc.headers
            err=exc.read().decode(errors='replace')[:1200]
        except (ValueError, OSError, TimeoutError) as exc:
            err=str(exc)
        elapsed=time.monotonic()-start
        ctx_path=context_file(ident)
        ctx=json.loads(ctx_path.read_text()) if ctx_path.is_file() else {}
        header=headers.get('X-Tutor-Backend-Error')
        try:
            trace=fallback_trace(req,actual,ctx.get('raw'),header=='1') if status==200 else {'state':'unknown','reason':'no successful tutor response'}
        except Exception as exc:
            trace={'state':'unknown','reason':type(exc).__name__+': '+str(exc)[:400]}
        line={'id':ident,'answer':actual,'http_status':status,'backend_error_header':header,
              'latency_s':elapsed,'client_error':err,'fallback':trace,
              'llama_http_status':ctx.get('llama_http_status'),'llama_request_sha256':ctx.get('request_sha256'),
              'llama_raw':ctx.get('raw'),'upstream_error':ctx.get('upstream_error')}
        print(json.dumps(line,ensure_ascii=False),flush=True)

def model():
    wanted = os.environ['MODEL_PATH']
    path = Path(wanted)
    def args(p):
        try: return p.read_bytes().decode(errors='replace').split('\0')
        except (FileNotFoundError,PermissionError,ProcessLookupError): return []
    observed=[a for f in Path('/proc').glob('[0-9]*/cmdline') if (a:=args(f)) and '-m' in a and a[a.index('-m')+1:a.index('-m')+2]==[wanted] and 'llama-server' in a[0]]
    if len(observed)!=1 or not path.is_file():
        raise RuntimeError('Requested MODEL_PATH does not match a running llama-server process')
    with path.open('rb') as f:
        hasher=hashlib.sha256()
        for chunk in iter(lambda:f.read(4*1024*1024),b''):
            hasher.update(chunk)
    print(json.dumps({'path':wanted,'sha256':hasher.hexdigest(),'bytes':path.stat().st_size,
                      'backend':os.environ['TUTOR_BACKEND'],'llama_argv':observed[0][:-1]}))

if __name__=='__main__':
    action=sys.argv[1]
    if action=='proxy':
        http.server.ThreadingHTTPServer(('127.0.0.1',8181),Recorder).serve_forever()
    elif action=='run': run()
    elif action=='model': model()
    else: raise ValueError(action)
PY

# --network none allows only loopback. The collector and proxy share the same
# 4 CPU / 8 GiB container. Only MODEL_PATH changes between the two invocations.
for variant in base q5; do
  case "$variant" in base) weights=/opt/models/base.gguf ;; q5) weights=/srv/tutor/models/model.gguf ;; esac
  cid=$(docker run -d --platform linux/amd64 --network none --cpuset-cpus=0-3 --cpus=4 \
       --memory=8g --memory-swap=8g --read-only --tmpfs /tmp:size=512m \
       --mount "type=bind,src=$stage/client.py,dst=/pair-client.py,readonly" \
       -e "MODEL_PATH=$weights" -e BASE_MODEL_PATH= -e LLAMA_URL=http://127.0.0.1:8181 \
       -e LLAMA_THREADS=4 -e FEWSHOT_K=0 -e JSON_MODE=grammar -e MAX_NEW_TOKENS=384 \
       "$TRANSFER_IMAGE")
  start=$SECONDS
  until docker exec "$cid" curl -fsS --max-time 1 http://127.0.0.1:8000/health >/dev/null 2>&1; do
    if (( SECONDS-start >= 90 )) || [[ $(docker inspect -f '{{.State.Running}}' "$cid") != true ]]; then
      docker logs --tail 30 "$cid" >&2
      exit 1
    fi
    sleep 1
  done
  docker exec "$cid" python3 /pair-client.py model > "$out/$variant-model.json"
  docker exec -d "$cid" python3 /pair-client.py proxy
  for _ in {1..10}; do
    if docker exec "$cid" curl -fsS --max-time 1 http://127.0.0.1:8181/ >/dev/null 2>&1; then break; fi
    sleep 1
  done
  docker exec "$cid" curl -fsS --max-time 1 http://127.0.0.1:8181/ >/dev/null
  docker exec -i "$cid" python3 /pair-client.py run < "$out/inputs.json" > "$out/$variant-responses.jsonl"
  docker rm -f "$cid" >/dev/null
  cid=
done

python3 - "$out" "$TRANSFER_IMAGE" <<'PY'
import collections, json, os, sys
from pathlib import Path
out=Path(sys.argv[1])
data=json.loads((out/'inputs.json').read_text())
models={k:json.loads((out/f'{k}-model.json').read_text()) for k in ('base','q5')}
assert models['q5']['sha256']=='6bbd83046844cc01dffc8ad88f6a49baf86f574224ccceec32355c6f2057cc03'
assert models['base']['sha256']!=models['q5']['sha256']
results={}
counts={}
ids=[r['request']['id'] for r in data['records']]
for k in models:
    rows=[json.loads(line) for line in (out/f'{k}-responses.jsonl').read_text().splitlines()]
    assert [r['id'] for r in rows]==ids
    results[k]={r['id']:r for r in rows}
    counts[k]={'fallback':dict(collections.Counter(r['fallback']['state'] for r in rows)),
               'backend_error_headers':sum(r['backend_error_header']=='1' for r in rows),
               'llama_200':sum(r['llama_http_status']==200 for r in rows),
               'tutor_200':sum(r['http_status']==200 for r in rows)}
pairs=[]
for row in data['records']:
    i=row['request']['id']
    a,b=results['base'][i],results['q5'][i]
    same=None if not a['llama_request_sha256'] or not b['llama_request_sha256'] else a['llama_request_sha256']==b['llama_request_sha256']
    pairs.append({**row,'llama_requests_identical':same,'base':a,'q5':b})
(out/'pairs').mkdir(exist_ok=True)
for pair in pairs:
    (out/'pairs'/(pair['request']['id']+'.json')).write_text(json.dumps(pair,ensure_ascii=False,indent=2)+'\n')
report={'revision':os.environ.get('GITHUB_SHA'),'run_id':os.environ.get('GITHUB_RUN_ID'),
        'service_image_id':sys.argv[2],'limits':{'cpus':4,'memory_bytes':8*1024**3,'tmpfs_bytes':512*1024**2,'network':'loopback only'},
        'models':models,'source_sha256':data['source_sha256'],'selection':data['selection'],
        'summary':counts,'pairs':pairs}
(out/'paired.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(counts))
print('16 selected pairs exported;',sum(r['llama_requests_identical'] is True for r in pairs),'confirmed identical backend request bodies')
PY
