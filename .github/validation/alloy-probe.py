import json, urllib.request, urllib.parse, time, os
phase=os.environ['PHASE']
token='fixture-trace-'+phase
def post(url,data,ctype):
    req=urllib.request.Request(url,data=data,headers={'Content-Type':ctype})
    return urllib.request.urlopen(req,timeout=15).read()
urllib.request.urlopen('http://localhost:18080/clear').read()
urllib.request.urlopen('http://localhost:18080/marker/alloy-fixture-log-'+phase).read()
now=time.time_ns()
trace={'resourceSpans':[{'resource':{'attributes':[{'key':'service.name','value':{'stringValue':'fixture-service'}}]},'scopeSpans':[{'spans':[{'traceId':'12345678901234567890123456789012','spanId':'1234567890123456','name':token,'kind':1,'startTimeUnixNano':str(now-1000000),'endTimeUnixNano':str(now)}]}]}]}
post('http://localhost:14318/v1/traces',json.dumps(trace).encode(),'application/json')
# A simple folded profile is valid for the ingest extension.
t=int(time.time())
post(f'http://localhost:14040/ingest?name=fixture-profile-{phase}.cpu&from={t-1}&until={t}&format=folded&sampleRate=100&spyName=python',b'fixture;work 3\n','application/octet-stream')
for _ in range(120):
    d=json.load(urllib.request.urlopen('http://localhost:18080/received',timeout=10))
    def includes(path,*markers):
        return any(all(m.encode() in bytes.fromhex(v) for m in markers) for v in d.get(path,[]))
    metrics=includes('/api/v1/push','alloy_fixture_counter','fixture-cluster','fixture-env')
    logs=includes('/loki/api/v1/push','alloy-fixture-log-'+phase,'fixture-cluster')
    traces=includes('/v1/traces',token,'fixture-cluster','fixture-env','fixture-account')
    profiles=any(('PusherService' in k and any(('fixture-profile-'+phase).encode() in bytes.fromhex(v) and b'fixture-cluster' in bytes.fromhex(v) for v in vals)) or (k.startswith('/ingest?') and 'fixture-profile-'+phase in urllib.parse.unquote(k) and 'cluster=fixture-cluster' in urllib.parse.unquote(k) and any(bytes.fromhex(v) for v in vals)) for k,vals in d.items())
    if all((metrics,logs,traces,profiles)):
        print('PASS metrics, logs, OTLP traces, profile forwarding and cluster labels:',phase)
        break
    time.sleep(2)
else:
    raise AssertionError((metrics,logs,traces,profiles,list(d)))
