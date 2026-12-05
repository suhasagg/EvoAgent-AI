"""Single-node durable SQLite registry; transactional CAS promotion."""
from contextlib import contextmanager
from datetime import datetime,timezone
import json
import os
import sqlite3
from uuid import uuid4
from .domain import Skill, Dataset, Example, Task
from .evaluate import fingerprint,validate_dataset,task_id

SCHEMA="""
CREATE TABLE IF NOT EXISTS skills(
 id TEXT PRIMARY KEY, tenant TEXT NOT NULL, parent TEXT, body TEXT NOT NULL,
 created TEXT NOT NULL, origin TEXT NOT NULL, FOREIGN KEY(parent) REFERENCES skills(id)
);
CREATE TABLE IF NOT EXISTS active(
 tenant TEXT PRIMARY KEY, skill_id TEXT NOT NULL REFERENCES skills(id)
);
CREATE TABLE IF NOT EXISTS datasets(
 id TEXT PRIMARY KEY, tenant TEXT NOT NULL, body TEXT NOT NULL, digest TEXT NOT NULL,
 UNIQUE(tenant,digest)
);
CREATE TABLE IF NOT EXISTS trials(
 id TEXT PRIMARY KEY, tenant TEXT NOT NULL, base TEXT NOT NULL REFERENCES skills(id),
 candidate TEXT NOT NULL REFERENCES skills(id), dataset TEXT NOT NULL REFERENCES datasets(id),
 report TEXT NOT NULL, passed INTEGER NOT NULL, created TEXT NOT NULL,
 UNIQUE(tenant,dataset)
);
CREATE TABLE IF NOT EXISTS episodes(
 id TEXT PRIMARY KEY, tenant TEXT NOT NULL, skill TEXT NOT NULL REFERENCES skills(id),
 task TEXT NOT NULL, answer TEXT NOT NULL, trace TEXT NOT NULL, created TEXT NOT NULL,
 expected TEXT, labelled INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS memory_lookup ON episodes(tenant,labelled,created);
CREATE TABLE IF NOT EXISTS audit(
 seq INTEGER PRIMARY KEY AUTOINCREMENT, tenant TEXT NOT NULL,
 kind TEXT NOT NULL, body TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS deployments(
 id TEXT PRIMARY KEY, tenant TEXT NOT NULL, skill TEXT NOT NULL REFERENCES skills(id),
 previous TEXT NOT NULL REFERENCES skills(id), kind TEXT NOT NULL, created TEXT NOT NULL
);
"""
class Missing(Exception): pass
class Conflict(Exception): pass
def now():
    return datetime.now(timezone.utc).isoformat()
def uid(): return str(uuid4())
def dump(v): return json.dumps(v,ensure_ascii=False,sort_keys=True)
def path(): return os.getenv("EVO_DB","evoagent.db")

@contextmanager
def connect(write=False):
    c=sqlite3.connect(path(),timeout=15,isolation_level=None)
    c.row_factory=sqlite3.Row
    try:
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA busy_timeout=15000")
        c.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally: c.close()

def init():
    with sqlite3.connect(path(),timeout=15) as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)

def audit(c,tenant,kind,body):
    c.execute("INSERT INTO audit(tenant,kind,body,created) VALUES(?,?,?,?)",(tenant,kind,dump(body),now()))

def bootstrap(tenant):
    with connect(True) as c:
        row=c.execute("SELECT skill_id FROM active WHERE tenant=?",(tenant,)).fetchone()
        if row: return row["skill_id"]
        key=uid()
        c.execute("INSERT INTO skills VALUES(?,?,?,?,?,?)",(key,tenant,None,dump(Skill().model_dump()),now(),"bootstrap"))
        c.execute("INSERT INTO active VALUES(?,?)",(tenant,key))
        audit(c,tenant,"bootstrap",{"skill":key})
        return key

def active(tenant):
    with connect() as c:
        row=c.execute("SELECT s.* FROM skills s JOIN active a ON a.skill_id=s.id WHERE a.tenant=? AND s.tenant=?",(tenant,tenant)).fetchone()
        if not row: raise Missing("No active skill")
        return row["id"],Skill.model_validate_json(row["body"])

def register(tenant,dataset):
    validate_dataset(dataset)
    body=dataset.model_dump()
    # Fingerprint holdout instances and labels, irrespective of order/name.
    digest=fingerprint(sorted((e.model_dump() for e in dataset.holdout),key=fingerprint))
    with connect(True) as c:
        # Prevent trivial renaming, reshuffling and reuse of previously registered holdout tasks.
        new_hold={task_id(e) for e in dataset.holdout}
        new_train={task_id(e) for e in dataset.train}
        for row in c.execute("SELECT body FROM datasets WHERE tenant=?",(tenant,)):
            old=Dataset.model_validate_json(row["body"])
            old_hold={task_id(e) for e in old.holdout}
            old_train={task_id(e) for e in old.train}
            if new_hold & (old_hold|old_train) or new_train & old_hold:
                raise Conflict("Dataset overlaps protected previous evaluation data")
        for row in c.execute("SELECT task FROM episodes WHERE tenant=? AND labelled=1",(tenant,)):
            if fingerprint(json.loads(row["task"])) in new_hold:
                raise Conflict("Holdout overlaps labelled memory")
        key=uid()
        c.execute("INSERT INTO datasets VALUES(?,?,?,?)",(key,tenant,dump(body),digest))
        audit(c,tenant,"dataset_registered",{"dataset":key,"holdout_digest":digest})
        return key

def load_dataset(tenant,key):
    with connect() as c:
        row=c.execute("SELECT body FROM datasets WHERE tenant=? AND id=?",(tenant,key)).fetchone()
        if not row: raise Missing("Dataset not found")
        if c.execute("SELECT 1 FROM trials WHERE tenant=? AND dataset=?",(tenant,key)).fetchone():
            raise Conflict("Holdout already consumed")
        return Dataset.model_validate_json(row["body"])

def episode(tenant,skill,task,answer,trace):
    key=uid()
    with connect(True) as c:
        c.execute("INSERT INTO episodes(id,tenant,skill,task,answer,trace,created) VALUES(?,?,?,?,?,?,?)",
          (key,tenant,skill,dump(task.model_dump()),dump(answer),dump(trace),now()))
    return key

def feedback(tenant,key,expected):
    with connect(True) as c:
        row=c.execute("SELECT task,labelled,expected FROM episodes WHERE tenant=? AND id=?",(tenant,key)).fetchone()
        if not row: raise Missing("Episode not found")
        if row["labelled"]:
            if row["expected"]!=dump(expected): raise Conflict("Label is immutable")
            return
        h=fingerprint(json.loads(row["task"]))
        for ds in c.execute("SELECT body FROM datasets WHERE tenant=?",(tenant,)):
            if h in {task_id(x) for x in Dataset.model_validate_json(ds["body"]).holdout}:
                raise Conflict("Protected holdout cannot enter development memory")
        c.execute("UPDATE episodes SET expected=?,labelled=1 WHERE tenant=? AND id=?",(dump(expected),tenant,key))
        audit(c,tenant,"episode_labelled",{"episode":key})

def memory(tenant,limit=50):
    with connect() as c:
        rows=c.execute("SELECT task,answer,expected FROM episodes WHERE tenant=? AND labelled=1 ORDER BY created DESC LIMIT ?",(tenant,limit)).fetchall()
        return [{"task":json.loads(r["task"]),"observed":json.loads(r["answer"]),"expected":json.loads(r["expected"])} for r in rows]

def save_trial(tenant,base,skill,dataset,report,origin):
    with connect(True) as c:
        current=c.execute("SELECT skill_id FROM active WHERE tenant=?",(tenant,)).fetchone()
        if not current or current["skill_id"]!=base: raise Conflict("Active version changed")
        if not c.execute("SELECT 1 FROM datasets WHERE tenant=? AND id=?",(tenant,dataset)).fetchone():
            raise Missing("Dataset not found")
        if c.execute("SELECT 1 FROM trials WHERE tenant=? AND dataset=?",(tenant,dataset)).fetchone():
            raise Conflict("Holdout already consumed")
        candidate,trial=uid(),uid()
        c.execute("INSERT INTO skills VALUES(?,?,?,?,?,?)",(candidate,tenant,base,dump(skill.model_dump()),now(),origin))
        c.execute("INSERT INTO trials VALUES(?,?,?,?,?,?,?,?)",
          (trial,tenant,base,candidate,dataset,dump(report),int(report["gate"]["passed"]),now()))
        audit(c,tenant,"trial_completed",{"trial":trial,"candidate":candidate,"passed":report["gate"]["passed"]})
        return {"trial":trial,"candidate":candidate,"base":base,"report":report}

def deploy(tenant,expected,target,kind):
    with connect(True) as c:
        row=c.execute("SELECT skill_id FROM active WHERE tenant=?",(tenant,)).fetchone()
        if not row or row["skill_id"]!=expected: raise Conflict("Active version changed")
        if target==expected: raise Conflict("Already active")
        if kind=="promotion":
            approved=c.execute("SELECT 1 FROM trials WHERE tenant=? AND base=? AND candidate=? AND passed=1",(tenant,expected,target)).fetchone()
            if not approved: raise Conflict("Candidate has not passed against active version")
        elif kind=="rollback":
            approved=c.execute("SELECT 1 FROM deployments WHERE tenant=? AND (skill=? OR previous=?)",(tenant,target,target)).fetchone()
            if not approved: raise Conflict("Rollback target was never active")
        else: raise ValueError("Unknown deployment operation")
        changed=c.execute("UPDATE active SET skill_id=? WHERE tenant=? AND skill_id=?",(target,tenant,expected)).rowcount
        if changed!=1: raise Conflict("Concurrent deployment")
        c.execute("INSERT INTO deployments VALUES(?,?,?,?,?,?)",(uid(),tenant,target,expected,kind,now()))
        audit(c,tenant,kind,{"previous":expected,"active":target})
        return {"previous":expected,"active":target}

def history(tenant,after=0,limit=100):
    with connect() as c:
        rows=c.execute("SELECT seq,kind,body,created FROM audit WHERE tenant=? AND seq>? ORDER BY seq LIMIT ?",(tenant,after,limit)).fetchall()
        return [{**dict(r),"body":json.loads(r["body"])} for r in rows]

def versions(tenant):
    with connect() as c:
        rows=c.execute("SELECT id,parent,body,created,origin FROM skills WHERE tenant=? ORDER BY created DESC LIMIT 100",(tenant,)).fetchall()
        return [{**dict(r),"body":json.loads(r["body"])} for r in rows]

def metrics(tenant):
    with connect() as c:
        counts={}
        for table in ("skills","episodes","trials","deployments"):
            counts[table]=c.execute("SELECT count(*) FROM "+table+" WHERE tenant=?",(tenant,)).fetchone()[0]
        counts["labelled"]=c.execute("SELECT count(*) FROM episodes WHERE tenant=? AND labelled=1",(tenant,)).fetchone()[0]
        counts["passed_trials"]=c.execute("SELECT count(*) FROM trials WHERE tenant=? AND passed=1",(tenant,)).fetchone()[0]
        return counts
