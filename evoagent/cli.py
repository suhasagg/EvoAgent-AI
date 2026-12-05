import argparse
import json
from pathlib import Path
from . import store,service
from .domain import Dataset,Task

def main():
    parser=argparse.ArgumentParser(description="EvoAgent operator CLI (trusted local access)")
    parser.add_argument("--tenant",default="demo")
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("init")
    register=sub.add_parser("register"); register.add_argument("file")
    run=sub.add_parser("run"); run.add_argument("field"); run.add_argument("text")
    evolve=sub.add_parser("evolve"); evolve.add_argument("dataset"); evolve.add_argument("--proposer",choices=["search","llm"],default="search")
    promote=sub.add_parser("promote"); promote.add_argument("candidate"); promote.add_argument("expected_active")
    rollback=sub.add_parser("rollback"); rollback.add_argument("target"); rollback.add_argument("expected_active")
    sub.add_parser("skills")
    sub.add_parser("metrics")
    args=parser.parse_args()
    store.init(); tenant=args.tenant; active=store.bootstrap(tenant)
    if args.command=="init": result={"active":active}
    elif args.command=="register": result={"dataset":store.register(tenant,Dataset.model_validate_json(Path(args.file).read_text()))}
    elif args.command=="run": result=service.run(tenant,Task(field=args.field,text=args.text))
    elif args.command=="evolve": result=service.evolve(tenant,args.dataset,args.proposer)
    elif args.command=="promote": result=store.deploy(tenant,args.expected_active,args.candidate,"promotion")
    elif args.command=="rollback": result=store.deploy(tenant,args.expected_active,args.target,"rollback")
    elif args.command=="skills": result={"active":active,"versions":store.versions(tenant)}
    else: result=store.metrics(tenant)
    print(json.dumps(result,indent=2,ensure_ascii=False))

if __name__=="__main__": main()
