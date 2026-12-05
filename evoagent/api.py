from contextlib import asynccontextmanager
from hmac import compare_digest
import json
import os
from fastapi import FastAPI,Depends,HTTPException,Query
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
from . import store,service
from .domain import Task,Feedback,EvolutionRequest,Promote,Rollback

def load_keys():
    raw=json.loads(os.environ["EVO_KEYS"])
    if not isinstance(raw,dict) or not raw: raise RuntimeError("Configure tenant keys")
    keys={}
    for name,roles in raw.items():
        if not name or not isinstance(roles,dict) or set(roles)!={"runner","operator"}:
            raise RuntimeError("Each tenant requires runner and operator roles")
        for role,secret in roles.items():
            if not isinstance(secret,str) or len(secret)<24 or secret in keys:
                raise RuntimeError("Use unique role secrets of at least 24 characters")
            keys[secret]=(name,role)
    return keys

@asynccontextmanager
async def lifespan(app):
    app.state.keys=load_keys()
    store.init()
    for name,_ in set(app.state.keys.values()): store.bootstrap(name)
    yield

app=FastAPI(title="EvoAgent AI",version="0.1.0",lifespan=lifespan)
bearer=HTTPBearer(auto_error=False)
def identity(auth:HTTPAuthorizationCredentials|None=Depends(bearer)):
    if auth:
        for secret,identity in app.state.keys.items():
            if compare_digest(secret.encode(),auth.credentials.encode()): return identity
    raise HTTPException(401,"Unauthorized",headers={"WWW-Authenticate":"Bearer"})

def runner(identity=Depends(identity)): return identity[0]
def operator(identity=Depends(identity)):
    if identity[1]!="operator": raise HTTPException(403,"Operator role required")
    return identity[0]

def invoke(fn,*args):
    try: return fn(*args)
    except store.Missing as e: raise HTTPException(404,str(e))
    except store.Conflict as e: raise HTTPException(409,str(e))
    except ValueError: raise HTTPException(422,"Invalid operation or no training improvement")

@app.get("/healthz")
def health(): return {"ok":True}

@app.get("/readyz")
def ready():
    try:
        with store.connect() as c: c.execute("SELECT 1 FROM active LIMIT 1")
        return {"ready":True}
    except Exception: raise HTTPException(503,"Database unavailable")

@app.post("/v1/run")
def run(req:Task,tenant=Depends(runner)): return invoke(service.run,tenant,req)

@app.post("/v1/episodes/{episode}/feedback")
def feedback(episode:str,req:Feedback,tenant=Depends(operator)):
    invoke(store.feedback,tenant,episode,req.expected)
    return {"labelled":True}

@app.get("/v1/skills")
def versions(tenant=Depends(operator)):
    active,_=invoke(store.active,tenant)
    return {"active":active,"versions":store.versions(tenant)}

@app.post("/v1/evolve")
def evolve(req:EvolutionRequest,tenant=Depends(operator)):
    return invoke(service.evolve,tenant,req.dataset_id,req.proposer)

@app.post("/v1/skills/{candidate}/promote")
def promote(candidate:str,req:Promote,tenant=Depends(operator)):
    return invoke(store.deploy,tenant,req.expected_active,candidate,"promotion")

@app.post("/v1/rollback")
def rollback(req:Rollback,tenant=Depends(operator)):
    return invoke(store.deploy,tenant,req.expected_active,req.target,"rollback")

@app.get("/v1/audit")
def audit(after:int=Query(0,ge=0),limit:int=Query(100,ge=1,le=200),tenant=Depends(operator)):
    return store.history(tenant,after,limit)

@app.get("/v1/metrics")
def metrics(tenant=Depends(operator)): return store.metrics(tenant)
