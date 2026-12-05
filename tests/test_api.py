from fastapi.testclient import TestClient
from evoagent.api import app
from evoagent import store

def test_auth_roles(tmp_path,monkeypatch):
    monkeypatch.setenv("EVO_DB",str(tmp_path/"api.db"))
    monkeypatch.setenv("EVO_KEYS",'{"a":{"runner":"aaaaaaaaaaaaaaaaaaaaaaaa","operator":"bbbbbbbbbbbbbbbbbbbbbbbb"}}')
    with TestClient(app) as client:
        payload={"field":"x","text":"x: value"}
        assert client.post("/v1/run",json=payload).status_code==401
        runner={"Authorization":"Bearer "+"a"*24}
        operator={"Authorization":"Bearer "+"b"*24}
        response=client.post("/v1/run",json=payload,headers=runner)
        assert response.status_code==200 and response.json()["answer"]=="value"
        assert client.get("/v1/skills",headers=runner).status_code==403
        assert client.get("/v1/skills",headers=operator).status_code==200
        assert client.get("/readyz").status_code==200
