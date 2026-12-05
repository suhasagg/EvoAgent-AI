from . import store
from .agent import execute
from .evaluate import score,gate
from .propose import choose

def run(tenant,task):
    key,skill=store.active(tenant)
    answer,trace=execute(skill,task)
    episode=store.episode(tenant,key,task,answer,trace)
    return {"episode":episode,"skill":key,"answer":answer,"trace":trace}

def evolve(tenant,dataset_id,proposer="search"):
    base_id,base=store.active(tenant)
    dataset=store.load_dataset(tenant,dataset_id)
    memory=store.memory(tenant,8)
    candidate,train_base,train_new=choose(base,dataset.train,proposer,memory)
    # Search/proposer has returned exactly one candidate before holdout is read by scorer.
    base_score=score(base,dataset.holdout)
    new_score=score(candidate,dataset.holdout)
    report={"train":{"base":train_base,"candidate":train_new},
            "holdout":{"base":base_score,"candidate":new_score},
            "gate":gate(base_score,new_score)}
    return store.save_trial(tenant,base_id,candidate,dataset_id,report,proposer)
