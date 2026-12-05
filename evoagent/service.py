from . import store
from .agent import execute
from .evaluate import score,gate,paired_regressions,task_id
from .domain import Example,Task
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
    # Curated training examples take precedence over duplicate development feedback.
    train=list(dataset.train)
    seen={task_id(e) for e in train+dataset.holdout}
    for item in memory:
        example=Example(task=Task.model_validate(item["task"]),expected=item["expected"],group="experience")
        key=task_id(example)
        if key not in seen:
            train.append(example)
            seen.add(key)
    candidate,train_base,train_new=choose(base,train,proposer,memory)
    # Search/proposer has returned exactly one candidate before holdout is read by scorer.
    base_score=score(base,dataset.holdout)
    new_score=score(candidate,dataset.holdout)
    report={"train":{"base":train_base,"candidate":train_new},
            "holdout":{"base":base_score,"candidate":new_score},
            "gate":gate(base_score,new_score,paired_regressions(base,candidate,dataset.holdout))}
    return store.save_trial(tenant,base_id,candidate,dataset_id,report,proposer)
