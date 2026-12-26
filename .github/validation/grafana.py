import json, sys, pathlib, subprocess, time, os, yaml, requests
from urllib.parse import urljoin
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
    realm={'realm':'fixture','enabled':True,'sslRequired':'none','groups':[{'name':x} for x in ('Foundations:platform-team','Foundations:development-team','untrusted')],'clients':[{'clientId':'grafana-sso','secret':'fixture-secret','enabled':True,'protocol':'openid-connect','publicClient':False,'standardFlowEnabled':True,'redirectUris':['http://localhost:3000/login/generic_oauth'],'protocolMappers':[{'name':'groups','protocol':'openid-connect','protocolMapper':'oidc-group-membership-mapper','config':{'full.path':'false','claim.name':'groups','id.token.claim':'true','access.token.claim':'true','userinfo.token.claim':'true'}}]}],'users':[]}
    for name,grp in [('operator','Foundations:platform-team'),('developer','Foundations:development-team'),('outsider','untrusted')]:
        realm['users'].append({'username':name,'enabled':True,'emailVerified':True,'email':name+'@example.invalid','firstName':name,'lastName':'Fixture','groups':['/'+grp],'credentials':[{'type':'password','value':'fixture-password','temporary':False}]})
    cm={'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':'fixture-keycloak','namespace':NS},'data':{'realm.json':json.dumps(realm)}}
    dep={'apiVersion':'apps/v1','kind':'Deployment','metadata':{'name':'fixture-keycloak','namespace':NS},'spec':{'replicas':1,'selector':{'matchLabels':{'app':'fixture-keycloak'}},'template':{'metadata':{'labels':{'app':'fixture-keycloak'}},'spec':{'containers':[{'name':'keycloak','image':'quay.io/keycloak/keycloak:26.3.3','args':['start-dev','--import-realm'],'ports':[{'containerPort':8080}],'readinessProbe':{'httpGet':{'path':'/realms/fixture/.well-known/openid-configuration','port':8080},'initialDelaySeconds':10,'periodSeconds':5},'volumeMounts':[{'name':'realm','mountPath':'/opt/keycloak/data/import'}]}],'volumes':[{'name':'realm','configMap':{'name':'fixture-keycloak'}}]}}}}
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
    session=requests.Session()
    r=session.get('http://localhost:3000/login/generic_oauth',timeout=20);r.raise_for_status()
    form=Form();form.feed(r.text)
    assert form.action,(name,r.url)
    r=session.post(urljoin(r.url,form.action),data={'username':name,'password':'fixture-password','credentialId':''},timeout=30)
    user=session.get('http://localhost:3000/api/user',timeout=10)
    if role is None:
        assert user.status_code in (401,403),(name,user.status_code)
    else:
        user.raise_for_status()
        orgs=session.get('http://localhost:3000/api/user/orgs',timeout=10);orgs.raise_for_status()
        assert any(o['role']==role for o in orgs.json()),(name,orgs.json())
    print('OIDC role check:',name,role)

def api(method,path,**kwargs):
    r=requests.request(method,'http://localhost:3000'+path,auth=('admin','fixture-admin-password'),timeout=15,**kwargs)
    r.raise_for_status();return r.json()

def verify(version=None,seed=False):
    with forwards():
        h=api('GET','/api/health'); assert h['database']=='ok',h
        if version: assert h['version'].startswith(version.replace('-security','+security')) or h['version'].startswith(version),h
        dashboards=api('GET','/api/search?type=dash-db')
        assert len(dashboards)>=8,(h,dashboards)
        ds=api('GET','/api/datasources')
        assert {'prometheus','loki','tempo','pyroscope'} <= {x['uid'] for x in ds},ds
        if seed:
            api('POST','/api/dashboards/db',json={'dashboard':{'uid':'fixture-persisted','title':'Fixture persisted','schemaVersion':39,'panels':[]},'overwrite':True})
        assert api('GET','/api/dashboards/uid/fixture-persisted')['dashboard']['title']=='Fixture persisted'
        for name,role in [('operator','Admin'),('developer','Viewer'),('outsider',None)]:login_user(name,role)
        print('health, dashboards, datasource identities, persisted dashboard and OIDC role checks passed',h['version'])
if sys.argv[1]=='render':render()
elif sys.argv[1]=='oidc-fixture':oidc_fixture()
elif sys.argv[1]=='seed':verify(seed=True)
elif sys.argv[1]=='verify':verify(sys.argv[2])
