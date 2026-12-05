"""Deterministic paired evaluation; no LLM judge controls promotion."""
from collections import defaultdict
from hashlib import sha256
import json
from .agent import execute

def fingerprint(obj):
    return sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()

def task_id(example):
    return fingerprint(example.task.model_dump())

def validate_dataset(dataset):
    train=[task_id(x) for x in dataset.train]
    holdout=[task_id(x) for x in dataset.holdout]
    if len(set(train))!=len(train) or len(set(holdout))!=len(holdout) or set(train)&set(holdout):
        raise ValueError("Duplicate or overlapping task instances")
    # Require diverse held-out categories; exact overlap checks cannot prove semantic independence.
    groups={x.group for x in dataset.holdout}
    if len(groups)<2 or any(sum(e.group==g for e in dataset.holdout)<3 for g in groups):
        raise ValueError("Holdout needs at least two groups with three cases each")
    if not any(e.expected is None for e in dataset.holdout):
        raise ValueError("Holdout must include abstention cases")

def score(skill,examples):
    groups=defaultdict(lambda:[0,0])
    correct=0
    false_positive=0
    for e in examples:
        answer,_=execute(skill,e.task)
        ok=answer==e.expected
        correct+=int(ok)
        false_positive+=int(e.expected is None and answer is not None)
        groups[e.group][0]+=int(ok)
        groups[e.group][1]+=1
    return {"correct":correct,"total":len(examples),"accuracy":correct/len(examples),
            "false_positive":false_positive,
            "groups":{g:{"correct":v[0],"total":v[1],"accuracy":v[0]/v[1]} for g,v in groups.items()}}

def paired_regressions(base,candidate,examples):
    return sum(execute(base,e.task)[0]==e.expected and execute(candidate,e.task)[0]!=e.expected for e in examples)

def gate(base,candidate,regressions=0):
    reasons=[]
    if candidate["accuracy"]-base["accuracy"] < .049999999:
        reasons.append("Held-out improvement below 5 percentage points")
    if candidate["false_positive"]>base["false_positive"]:
        reasons.append("Abstention safety regression")
    if any(candidate["groups"][g]["correct"]<v["correct"] for g,v in base["groups"].items()):
        reasons.append("Slice regression")
    if regressions:
        reasons.append("Previously correct held-out cases regressed")
    return {"passed":not reasons,"reasons":reasons,"paired_regressions":regressions,
            "delta":candidate["accuracy"]-base["accuracy"]}
