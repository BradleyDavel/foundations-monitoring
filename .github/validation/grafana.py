import json, sys, pathlib, subprocess, time, os, yaml, requests
from urllib.parse import urljoin, urlparse
from html.parser import HTMLParser
from contextlib import contextmanager

NS='monitoring'
def run(*args, input=None):
    return subprocess.run(args,input=input,text=True,check=True,capture_output=True).stdout

def read(path):
    return [d for d in yaml.safe_load_all(open(path)) if d and 'kind' in d]

def key(x): return x['kind'],x['metadata'].get('namespace',''),x['metadata']['name']

def render():
    for region in ('uk','us'):
        for mode in ('central','spoke'):
            a,b=[{key(d):d for d in read(f'/tmp/{region}-{mode}-{suffix}.yaml')} for suffix in ('old','new')]
            assert not [k for k in a.keys()^b.keys() if 'grafana' not in k[2]],(region,mode)
            assert not [k for k in a.keys()&b.keys() if 'grafana' not in k[2] and a[k]!=b[k]],(region,mode)
            if mode=='central':
                pvc=('PersistentVolumeClaim','monitoring','monitoring-grafana')
                assert a[pvc]['spec']==b[pvc]['spec']
                cm=('ConfigMap','monitoring','monitoring-grafana')
                for field in ('datasources.yaml','dashboardproviders.yaml'):
                    assert a[cm]['data'][field]==b[cm]['data'][field]
    for suffix in ('old','new'):
        ds=[]
        for d in read('/tmp/uk-central-'+suffix+'.yaml'):
            kind,name=d['kind'],d['metadata']['name']
            if 'grafana' not in name or kind in ('Ingress','Pod') or name.endswith('-test'):continue
            if kind=='PersistentVolumeClaim': d['spec']['storageClassName']='standard'
            if kind=='ConfigMap' and name=='monitoring-grafana':
                ini=d['data']['grafana.ini']
                replacements={
                'https://grafana.internal.foundations.cloud':'http://localhost:3000',
                'domain = grafana.internal.foundations.cloud':'domain = localhost',
                'cookie_secure = true':'cookie_secure = false',
                'https://sso.internal.foundations.cloud/auth':'http://localhost:18080/realms/fixture/protocol/openid-connect/auth',
                'https://sso.internal.foundations.cloud/token':'http://fixture-keycloak:8080/realms/fixture/protocol/openid-connect/token',
                'https://sso.internal.foundations.cloud/userinfo':'http://fixture-keycloak:8080/realms/fixture/protocol/openid-connect/userinfo'}
                for a,b in replacements.items(): assert a in ini,a; ini=ini.replace(a,b)
                d['data']['grafana.ini']=ini
            if kind=='Deployment':
                # Use the repo's actual rendered images and mounts; hosted runner lacks EKS config.
                pass
            ds.append(d)
        pathlib.Path('/tmp/grafana-'+suffix+'.yaml').write_text(yaml.safe_dump_all(ds))
    print('Four Helmfile renders checked, PVC and provisioning retained')

def oidc_fixture():
    realm={'realm':'fixture','enabled':True,'sslRequired':'none','accessTokenLifespan':30,'eventsEnabled':True,'enabledEventTypes':['LOGIN','CODE_TO_TOKEN','REFRESH_TOKEN'],'groups':[{'name':x} for x in ('Foundations:platform-team','Foundations:development-team','untrusted')],'clients':[{'clientId':'grafana-sso','secret':'fixture-secret','enabled':True,'protocol':'openid-connect','publicClient':False,'standardFlowEnabled':True,'fullScopeAllowed':True,'optionalClientScopes':['profile','email','groups','offline_access'],'redirectUris':['http://localhost:3000/login/generic_oauth'],'protocolMappers':[{'name':'groups','protocol':'openid-connect','protocolMapper':'oidc-group-membership-mapper','config':{'full.path':'false','claim.name':'groups','id.token.claim':'true','access.token.claim':'true','userinfo.token.claim':'true'}}, {'name':'fixture-email','protocol':'openid-connect','protocolMapper':'oidc-usermodel-property-mapper','config':{'user.attribute':'email','claim.name':'email','jsonType.label':'String','id.token.claim':'true','userinfo.token.claim':'true'}}, {'name':'fixture-login','protocol':'openid-connect','protocolMapper':'oidc-usermodel-property-mapper','config':{'user.attribute':'username','claim.name':'preferred_username','jsonType.label':'String','id.token.claim':'true','userinfo.token.claim':'true'}}, {'name':'fixture-name','protocol':'openid-connect','protocolMapper':'oidc-usermodel-property-mapper','config':{'user.attribute':'firstName','claim.name':'name','jsonType.label':'String','id.token.claim':'true','userinfo.token.claim':'true'}}]}],'users':[]}
    realm['clientScopes']=[{'name':scope,'protocol':'openid-connect','attributes':{'include.in.token.scope':'true'}} for scope in ('profile','email','groups','offline_access')]
    realm['scopeMappings']=[{'clientScope':'offline_access','roles':['offline_access']}]
    for name,grp in [('operator','Foundations:platform-team'),('developer','Foundations:development-team'),('outsider','untrusted')]:
        realm['users'].append({'username':name,'enabled':True,'emailVerified':True,'email':name+'@example.invalid','firstName':name,'lastName':'Fixture','groups':['/'+grp],'realmRoles':['offline_access'],'credentials':[{'type':'password','value':'fixture-password','temporary':False}]})
    cm={'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':'fixture-keycloak','namespace':NS},'data':{'realm.json':json.dumps(realm)}}
    dep={'apiVersion':'apps/v1','kind':'Deployment','metadata':{'name':'fixture-keycloak','namespace':NS},'spec':{'replicas':1,'selector':{'matchLabels':{'app':'fixture-keycloak'}},'template':{'metadata':{'labels':{'app':'fixture-keycloak'}},'spec':{'containers':[{'name':'keycloak','image':'quay.io/keycloak/keycloak:26.4.7','args':['start-dev','--hostname=http://localhost:18080','--import-realm'],'env':[{'name':'KC_BOOTSTRAP_ADMIN_USERNAME','value':'fixture-admin'},{'name':'KC_BOOTSTRAP_ADMIN_PASSWORD','value':'fixture-admin-password'}],'ports':[{'containerPort':8080}],'readinessProbe':{'httpGet':{'path':'/realms/fixture/.well-known/openid-configuration','port':8080},'initialDelaySeconds':10,'periodSeconds':5},'volumeMounts':[{'name':'realm','mountPath':'/opt/keycloak/data/import'}]}],'volumes':[{'name':'realm','configMap':{'name':'fixture-keycloak'}}]}}}}
    svc={'apiVersion':'v1','kind':'Service','metadata':{'name':'fixture-keycloak','namespace':NS},'spec':{'selector':{'app':'fixture-keycloak'},'ports':[{'port':8080,'targetPort':8080}]}}
    run('kubectl','apply','-f','-',input=yaml.safe_dump_all([cm,dep,svc]))

@contextmanager
def forwards():
    procs=[subprocess.Popen(['kubectl','-n',NS,'port-forward','svc/monitoring-grafana','3000:80']),subprocess.Popen(['kubectl','-n',NS,'port-forward','svc/fixture-keycloak','18080:8080'])]
    try:
        for _ in range(90):
            try:
                r=requests.get('http://localhost:3000/api/health',timeout=3)
                k=requests.get('http://localhost:18080/realms/fixture/.well-known/openid-configuration',timeout=3)
                if r.status_code==k.status_code==200: break
            except requests.RequestException:pass
            time.sleep(2)
        else: raise RuntimeError('port forwards unavailable')
        yield
    finally:
        for p in procs: p.terminate()
        for p in procs: p.wait(timeout=15)

class Form(HTMLParser):
    action=None
    def handle_starttag(self, tag, attrs):
        if tag=='form' and self.action is None:
            a=dict(attrs)
            if a.get('id')=='kc-form-login':self.action=a.get('action')

def login_user(name,role):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='chrome',headless=True,args=['--no-sandbox'])
        context=browser.new_context()
        page=context.new_page()
        page.goto('http://localhost:3000/login/generic_oauth',wait_until='domcontentloaded',timeout=30000)
        from urllib.parse import parse_qs
        params=parse_qs(urlparse(page.url).query)
        assert params.get('code_challenge_method')==['S256']
        assert set(params['scope'][0].split())=={'openid','profile','email','groups','offline_access'}
        page.locator('#username').fill(name)
        page.locator('#password').fill('fixture-password')
        page.locator('#kc-login').click()
        page.wait_for_url('http://localhost:3000/**',timeout=30000)
        user=context.request.get('http://localhost:3000/api/user')
        if role is None: assert user.status in (401,403),(name,user.status)
        else:
            assert user.status==200,(name,user.status)
            orgs=context.request.get('http://localhost:3000/api/user/orgs')
            assert orgs.status==200
            assert any(o['role']==role for o in orgs.json()),(name,orgs.json())
            if name=='operator':
                time.sleep(35)
                assert context.request.get('http://localhost:3000/api/user').status==200
        browser.close()
    print('OIDC role check:',name,role)

def api(method,path,**kwargs):
    r=requests.request(method,'http://localhost:3000'+path,auth=('admin','fixture-admin-password'),timeout=15,**kwargs)
    r.raise_for_status();return r.json()

def panels(dashboard):
    def count(items):
        return sum((0 if p.get('type')=='row' else 1)+count(p.get('panels',[])) for p in items)
    return count(dashboard.get('panels',[]))

def scope_check():
    with forwards():
        for name,role in [('operator','Admin'),('developer','Viewer'),('outsider',None)]:login_user(name,role)
        args=('kubectl','-n',NS,'exec','deploy/fixture-keycloak','--','/opt/keycloak/bin/kcadm.sh')
        run(*args,'config','credentials','--server','http://localhost:8080','--realm','master','--user','fixture-admin','--password','fixture-admin-password')
        events=json.loads(run(*args,'get','events','-r','fixture','-q','type=REFRESH_TOKEN'))
        assert events,'No refresh token event observed after access token expiry'
        print('Original OIDC scope request, group role checks, and real refresh token exchange passed')

def provision_update():
    with forwards():
        key='foundations-auth.json'
        uid='foundations-auth'
        config=json.loads(run('kubectl','-n',NS,'get','cm','grafana-foundations-dashboards','-o','json'))
        original=config['data'][key]
        replacement=json.loads(original); oldtitle=replacement['title']; newtitle=oldtitle+' (fixture update)'
        replacement['title']=newtitle
        def patch(value):
            run('kubectl','-n',NS,'patch','cm','grafana-foundations-dashboards','--type','merge','-p',json.dumps({'data':{key:value}}))
        def wait_title(expected):
            for _ in range(90):
                d=api('GET','/api/dashboards/uid/'+uid)['dashboard']
                if d['title']==expected: return
                time.sleep(3)
            raise AssertionError((expected,d['title']))
        try:
            patch(json.dumps(replacement));wait_title(newtitle)
            print('Provisioned ConfigMap dashboard update applied automatically')
        finally:
            patch(original);wait_title(oldtitle)
            print('Provisioned source restoration applied automatically')

def datasource_fixture():
    src="import json, time\nfrom http.server import BaseHTTPRequestHandler,ThreadingHTTPServer\nfrom urllib.parse import urlparse, parse_qs\nclass Handler(BaseHTTPRequestHandler):\n    def do_POST(self): self.do_GET()\n    def do_GET(self):\n        p=urlparse(self.path).path; now=int(time.time())\n        v={'status':'success','data':{}}\n        if p.endswith('/api/v1/query') and '/loki/' not in p:\n            v['data']={'resultType':'vector','result':[{'metric':{'__name__':'up','job':'fixture'},'value':[now,'1']}]}\n        elif p.endswith('/api/v1/query_range') and '/loki/' not in p:\n            v['data']={'resultType':'matrix','result':[{'metric':{'__name__':'up','job':'fixture'},'values':[[now-60,'1'],[now,'1']]}]}\n        elif p.endswith('/api/v1/labels'):v['data']=['__name__','job']\n        elif p.endswith('/api/v1/label/job/values'):v['data']=['fixture']\n        elif p.endswith('/api/v1/status/buildinfo'):v['data']={'version':'3.8.0'}\n        elif p.endswith('/api/v1/series'):v['data']=[{'job':'fixture'}]\n        elif p.endswith('/loki/api/v1/query') or p.endswith('/loki/api/v1/query_range'):\n            v['data']={'resultType':'streams','result':[{'stream':{'job':'fixture'},'values':[[str(now*10**9),'fixture log line']]}],'stats':{}}\n        elif p.endswith('/loki/api/v1/labels'):v['data']=['job']\n        elif p.endswith('/loki/api/v1/label/job/values'):v['data']=['fixture']\n        elif p.endswith('/api/search'):v={'traces':[],'metrics':{'inspectedTraces':0}}\n        elif p.endswith('/api/search/tags'):v={'tagNames':['service.name']}\n        elif p.endswith('/api/echo'):v='echo'\n        elif p.endswith('/ready'):v='ready'\n        elif p.endswith('/api/status/buildinfo'):v={'version':'3.7.3'}\n        out=(v if isinstance(v,str) else json.dumps(v)).encode()\n        self.send_response(200); self.send_header('Content-Type','text/plain' if isinstance(v,str) else 'application/json'); self.end_headers();self.wfile.write(out)\nThreadingHTTPServer(('0.0.0.0',8080),Handler).serve_forever()\n"
    cm={'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':'fixture-sources','namespace':NS},'data':{'server.py':src}}
    def deployment(name,image,port,extra):
        c={'name':name,'image':image,'ports':[{'containerPort':port}],**extra}
        return {'apiVersion':'apps/v1','kind':'Deployment','metadata':{'name':name,'namespace':NS},'spec':{'replicas':1,'selector':{'matchLabels':{'app':name}},'template':{'metadata':{'labels':{'app':name}},'spec':{'containers':[c]}}}}
    def svc(name,app,port,target):
        return {'apiVersion':'v1','kind':'Service','metadata':{'name':name,'namespace':NS},'spec':{'selector':{'app':app},'ports':[{'port':port,'targetPort':target}]}}
    d=deployment('fixture-sources','python:3.13-alpine',8080,{'command':['python','/fixture/server.py'],'volumeMounts':[{'name':'fixture','mountPath':'/fixture'}],'readinessProbe':{'httpGet':{'path':'/ready','port':8080}}})
    d['spec']['template']['spec']['volumes']=[{'name':'fixture','configMap':{'name':'fixture-sources'}}]
    p=deployment('fixture-pyroscope','grafana/pyroscope:2.1.0',4040,{'args':['-usage-stats.enabled=false'],'readinessProbe':{'httpGet':{'path':'/ready','port':4040},'initialDelaySeconds':10}})
    run('kubectl','apply','-f','-',input=yaml.safe_dump_all([cm,d,p,svc('monitoring-mimir-nginx','fixture-sources',80,8080),svc('central-monitoring-loki-gateway','fixture-sources',80,8080),svc('monitoring-tempo','fixture-sources',3200,8080),svc('pyroscope','fixture-pyroscope',4040,4040)]))

def datasource_checks():
    with forwards():
        a=api('GET','/api/datasources/proxy/uid/prometheus/api/v1/query?query=up')
        assert a['data']['result'][0]['value'][1]=='1',a
        a=api('GET','/api/datasources/proxy/uid/loki/loki/api/v1/query_range?query=%7Bjob%3D%22fixture%22%7D')
        assert 'fixture log line' in a['data']['result'][0]['values'][0],a
        a=api('GET','/api/datasources/proxy/uid/tempo/api/search')
        assert 'traces' in a,a
        health=api('GET','/api/datasources/uid/pyroscope/health')
        assert health.get('status','').lower()=='ok',health
        print('Prometheus and Loki mocked query payloads, Tempo search, and real Pyroscope health passed')

def verify(version=None,seed=False):
    with forwards():
        h=api('GET','/api/health'); assert h['database']=='ok',h
        if version: assert h['version'].startswith(version.replace('-security','+security')) or h['version'].startswith(version),h
        dashboards=api('GET','/api/search?type=dash-db')
        assert len(dashboards)>=8,(h,dashboards)
        ds=api('GET','/api/datasources')
        assert {'prometheus','loki','tempo','pyroscope'} <= {x['uid'] for x in ds},ds
        actual_panels={x['uid']:panels(api('GET','/api/dashboards/uid/'+x['uid'])['dashboard']) for x in dashboards if x['uid']!='fixture-persisted'}
        if seed: pathlib.Path('/tmp/dashboard-panel-counts.json').write_text(json.dumps(actual_panels))
        else: assert actual_panels==json.loads(pathlib.Path('/tmp/dashboard-panel-counts.json').read_text()),actual_panels
        if seed:
            api('POST','/api/dashboards/db',json={'dashboard':{'uid':'fixture-persisted','title':'Fixture persisted','schemaVersion':39,'panels':[]},'overwrite':True})
        assert api('GET','/api/dashboards/uid/fixture-persisted')['dashboard']['title']=='Fixture persisted'
        print('health, dashboards, datasource identities and persisted dashboard checks passed',h['version'])
if sys.argv[1]=='render':render()
elif sys.argv[1]=='oidc-fixture':oidc_fixture()
elif sys.argv[1]=='seed':verify(seed=True)
elif sys.argv[1]=='verify':verify(sys.argv[2])
elif sys.argv[1]=='scope-check': scope_check()
elif sys.argv[1]=='provision-update': provision_update()
elif sys.argv[1]=='datasource-fixture': datasource_fixture()
elif sys.argv[1]=='datasource-checks': datasource_checks()
