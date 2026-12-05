"""Bounded extraction agent: plan, observe, verify and return or abstain.

The skill is data, not executable source. No shell, filesystem, regex supplied
by a model, HTTP requests, or external mutations are available to the agent.
"""
from .domain import Skill, Task

def execute(skill: Skill, task: Task):
    target = task.field.strip()
    normalize_key = lambda s: s.strip().casefold() if skill.ignore_case else s.strip()
    trace = [{"stage":"plan","field":target,"separators":skill.separators}]
    matches = []
    for line in task.text.splitlines():
        positions = [(line.find(s),s) for s in skill.separators if s in line]
        if not positions:
            continue
        pos,sep = min(positions,key=lambda item:(item[0],-len(item[1])))
        if normalize_key(line[:pos]) != normalize_key(target):
            continue
        value=line[pos+len(sep):].strip()
        if skill.strip_quotes and len(value)>=2 and value[0]==value[-1] and value[0] in ("'",'"'):
            value=value[1:-1].strip()
        if skill.collapse_space:
            value=" ".join(value.split())
        if value and len(value)<=2000:
            matches.append(value)
    trace.append({"stage":"observe","matches":len(matches)})
    if not matches:
        result=None
    elif skill.duplicate_policy=="abstain" and len(set(matches))>1:
        result=None
    elif skill.duplicate_policy=="last":
        result=matches[-1]
    else:
        result=matches[0]
    trace.append({"stage":"verify","abstained":result is None})
    return result,trace
