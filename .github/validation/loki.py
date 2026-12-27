import os, subprocess, sys, time, yaml, requests, json
from pathlib import Path
def k(*args, **kw): return subprocess.check_output(["kubectl","-n","monitoring",*args], text=True, **kw)
def docs(path): return [d for d in yaml.safe_load_all(Path(path).read_text()) if isinstance(d,dict)]
def key(d): return (d["kind"],d["metadata"].get("namespace","monitoring"),d["metadata"]["name"])
def loki(d):
    m=d["metadata"]
    return m.get("name","").startswith("central-monitoring-loki") or m.get("labels",{}).get("app.kubernetes.io/name")=="loki" or m.get("name")=="loki"
def replace_image(o):
    if isinstance(o,dict):
        return {k: ("LOKI_VERSION" if k=="app.kubernetes.io/version" and str(v) in ("3.7.3","3.7.11") else "LOKI_IMAGE" if k=="image" and isinstance(v,str) and ("grafana/loki:" in v or "grafana/loki@" in v or "grafana/loki-canary:" in v or "grafana/loki-canary@" in v) else replace_image(v)) for k,v in o.items()}
    if isinstance(o,list): return [replace_image(v) for v in o]
    return o
for region in ("uk","us"):
 for mode in ("central","spoke"):
    old={key(d):d for d in docs(f"/tmp/{region}-{mode}-old.yaml")}
    new={key(d):d for d in docs(f"/tmp/{region}-{mode}-new.yaml")}
    assert old.keys()==new.keys()
    for id,d in new.items():
        if d.get("kind") in ("Deployment","StatefulSet","DaemonSet","Service"):
            assert d["spec"].get("selector")==old[id]["spec"].get("selector"),id
        assert replace_image(d)==replace_image(old[id]), (region,mode,id)
    print(region,mode,len(new),"identities, selectors and configuration unchanged; only Loki images and version labels changed")
for label in ("old","new"):
    result=[]
    for d in docs(f"/tmp/uk-central-{label}.yaml"):
        if not loki(d): continue
        if d["kind"] in ("Ingress","PodDisruptionBudget","ServiceMonitor","PrometheusRule"): continue
        if d["kind"]=="ConfigMap" and "config.yaml" in d.get("data",{}):
            cfg=yaml.safe_load(d["data"]["config.yaml"]); print("Loki config keys",cfg.keys())
            def patch_s3(o):
                if isinstance(o,dict):
                    for key,v in list(o.items()):
                        if key in ("s3","aws") and isinstance(v,dict) and ("endpoint" in v or "bucketnames" in v):
                            v.update(endpoint="minio.monitoring.svc.cluster.local:9000",region="us-east-1",access_key_id="fixtureadmin",secret_access_key="fixturepassword123",s3forcepathstyle=True,insecure=True)
                            if "signature_version" in v: v.pop("signature_version")
                        patch_s3(v)
                elif isinstance(o,list):
                    for item in o: patch_s3(item)
            patch_s3(cfg)
            # Local fixture only: flush promptly to verify object-store reads after restart.
            cfg.setdefault("ingester",{}).update(chunk_idle_period="30s",max_chunk_age="1m")
            d["data"]["config.yaml"]=yaml.safe_dump(cfg)
        if d["kind"]=="ServiceAccount": d["metadata"].get("annotations",{}).pop("eks.amazonaws.com/role-arn",None)
        if d["kind"]=="StatefulSet":
            for claim in d["spec"].get("volumeClaimTemplates",[]):
                claim["spec"]["storageClassName"]="standard"
                claim["spec"]["resources"]["requests"]["storage"]="1Gi"
        result.append(d)
    assert len(result)>10
    assert any(d["kind"]=="ServiceAccount" and d["metadata"]["name"]=="loki" for d in result)
    assert any(d["kind"]=="ConfigMap" and "config.yaml" in d.get("data",{}) for d in result)
    Path(f"/tmp/loki-{label}.yaml").write_text(yaml.safe_dump_all(result))
