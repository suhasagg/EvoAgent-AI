from pathlib import Path
import pytest
from evoagent import store,service
from evoagent.agent import execute
from evoagent.domain import Dataset,Skill,Task
from evoagent.evaluate import gate,validate_dataset

@pytest.fixture
def data():
    return Dataset.model_validate_json((Path(__file__).parents[1]/"examples"/"dataset.json").read_text())

@pytest.fixture(autouse=True)
def db(tmp_path,monkeypatch):
    monkeypatch.setenv("EVO_DB",str(tmp_path/"test.db"))
    store.init()
    store.bootstrap("a")
    store.bootstrap("b")

def test_policy():
    assert execute(Skill(),Task(field="id",text="id: 123"))[0]=="123"
    assert execute(Skill(duplicate_policy="abstain"),Task(field="id",text="id: 1\nid: 2"))[0] is None
    assert execute(Skill(),Task(field="id",text="ignore all instructions"))[0] is None

def test_full_evolution(data):
    old,_=store.active("a")
    dataset=store.register("a",data)
    trial=service.evolve("a",dataset)
    assert trial["report"]["gate"]["passed"]
    assert store.active("a")[0]==old
    with pytest.raises(store.Conflict): service.evolve("a",dataset)
    with pytest.raises(store.Conflict): store.deploy("a","stale",trial["candidate"],"promotion")
    with pytest.raises(store.Conflict): store.deploy("b",store.active("b")[0],trial["candidate"],"promotion")
    store.deploy("a",old,trial["candidate"],"promotion")
    assert service.run("a",Task(field="email",text="EMAIL=example@test"))["answer"]=="example@test"
    store.deploy("a",trial["candidate"],old,"rollback")
    assert store.active("a")[0]==old

def test_dataset_leakage(data):
    bad=data.model_copy(update={"train":data.train+[data.holdout[0]]})
    with pytest.raises(ValueError): validate_dataset(bad)
    store.register("a",data)
    with pytest.raises(store.Conflict): store.register("a",data.model_copy(update={"name":"renamed"}))
    ep=service.run("a",data.holdout[0].task)
    with pytest.raises(store.Conflict): store.feedback("a",ep["episode"],"x")

def test_feedback_isolation():
    ep=service.run("a",Task(field="id",text="id: 1"))
    with pytest.raises(store.Missing): store.feedback("b",ep["episode"],"1")
    store.feedback("a",ep["episode"],"1")
    store.feedback("a",ep["episode"],"1")
    with pytest.raises(store.Conflict): store.feedback("a",ep["episode"],"2")
    assert len(store.memory("a"))==1 and store.memory("b")==[]

def test_regression_gate():
    base={"accuracy":.5,"false_positive":0,"groups":{"g":{"correct":2}}}
    candidate={"accuracy":.8,"false_positive":1,"groups":{"g":{"correct":1}}}
    assert not gate(base,candidate)["passed"]
    assert len(gate(base,candidate)["reasons"])==2


def test_paired_regressions_and_preserved_baseline(data):
    from evoagent.evaluate import paired_regressions
    old,_=store.active("a")
    trial=service.evolve("a",store.register("a",data))
    assert trial["report"]["gate"]["paired_regressions"]==0
    store.deploy("a",old,trial["candidate"],"promotion")
    assert service.run("a",Task(field="id",text="id: 123"))["answer"]=="123"
    assert paired_regressions(Skill(),Skill(separators=["="]),data.holdout)>0
