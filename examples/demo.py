"""End-to-end local demonstration; use a fresh EVO_DB path for each run."""
import json
from evoagent import store,service
from evoagent.domain import Dataset,Task
from pathlib import Path

def main():
    store.init()
    tenant="demo"
    before=store.bootstrap(tenant)
    dataset=Dataset.model_validate_json(Path(__file__).with_name("dataset.json").read_text())
    key=store.register(tenant,dataset)
    task=Task(field="email",text="EMAIL=demo@example.test")
    old=service.run(tenant,task)
    store.feedback(tenant,old["episode"],"demo@example.test")
    trial=service.evolve(tenant,key)
    print("Before:",old["answer"])
    print(json.dumps(trial,indent=2))
    assert trial["report"]["gate"]["passed"]
    store.deploy(tenant,before,trial["candidate"],"promotion")
    new=service.run(tenant,task)
    print("After:",new["answer"])
    assert new["answer"]=="demo@example.test"
    store.deploy(tenant,trial["candidate"],before,"rollback")
    assert service.run(tenant,task)["answer"]==old["answer"]
    print("Rollback verified")

if __name__=="__main__": main()
