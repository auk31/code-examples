"""Local metering fixture: price observed usage events, not model estimates."""
from __future__ import annotations
import argparse
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path

MILLION = Decimal(1_000_000)
ZERO = Decimal(0)

def money(value) -> Decimal:
    # JSON strings are recommended for exact decimal rates.
    if isinstance(value, bool):
        raise ValueError("money must be numeric")
    try:
        amount = Decimal(str(value))
    except Exception as exc:
        raise ValueError("invalid monetary value") from exc
    if not amount.is_finite() or amount < ZERO:
        raise ValueError("money must be finite and nonnegative")
    return amount

def tokens(value) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("token counts must be nonnegative integers")
    return value

def identifier(value) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("identifier must be a nonempty string")
    return value

@dataclass(frozen=True)
class Usage:
    call_id: str
    task_id: str
    rate_id: str
    input_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    output_tokens: int

    @classmethod
    def from_dict(cls, row):
        u = cls(identifier(row["call_id"]), identifier(row["task_id"]),
                identifier(row["rate_id"]), tokens(row["input_tokens"]),
                tokens(row["cache_read_tokens"]), tokens(row["cache_write_tokens"]),
                tokens(row["output_tokens"]))
        if u.cache_read_tokens + u.cache_write_tokens > u.input_tokens:
            raise ValueError("cache read and write subsets exceed total input")
        return u

    @property
    def uncached(self):
        return self.input_tokens - self.cache_read_tokens - self.cache_write_tokens

@dataclass(frozen=True)
class Price:
    # All prices USD per million billable tokens; write/read are replacement rates.
    input: Decimal
    cache_read: Decimal
    cache_write: Decimal
    output: Decimal

    @classmethod
    def from_dict(cls, row):
        return cls(*(money(row[k]) for k in ("input", "cache_read", "cache_write", "output")))

    def charge(self, usage: Usage):
        return (usage.uncached*self.input + usage.cache_read_tokens*self.cache_read
                + usage.cache_write_tokens*self.cache_write + usage.output_tokens*self.output) / MILLION

def report(data: dict):
    prices = {}
    for p in data["prices"]:
        key = identifier(p["rate_id"])
        if key in prices:
            raise ValueError("duplicate price version")
        prices[key] = Price.from_dict(p)
    task_outcomes = {}
    task_other_cost = {}
    for t in data["tasks"]:
        task_id = identifier(t["task_id"])
        if task_id in task_outcomes:
            raise ValueError("duplicate task outcome")
        # The outcome must come from an independent verification source.
        if type(t["verified_success"]) is not bool:
            raise ValueError("verified_success must be a boolean")
        task_outcomes[task_id] = t["verified_success"]
        task_other_cost[task_id] = money(t["other_cost"]) + money(t["human_cost"])
    if not task_outcomes:
        raise ValueError("no attempted tasks")
    seen = {}
    per_task = defaultdict(lambda: ZERO)
    total_input = total_read = total_write = total_output = duplicates = 0
    for row in data["calls"]:
        u = Usage.from_dict(row)
        if u.call_id in seen:
            if seen[u.call_id] != u:
                raise ValueError("conflicting duplicate call ID: " + u.call_id)
            duplicates += 1
            continue
        if u.task_id not in task_outcomes or u.rate_id not in prices:
            raise ValueError("unknown task or pricing version")
        seen[u.call_id] = u
        per_task[u.task_id] += prices[u.rate_id].charge(u)
        total_input += u.input_tokens
        total_read += u.cache_read_tokens
        total_write += u.cache_write_tokens
        total_output += u.output_tokens
    inference = sum(per_task.values(), ZERO)
    other = sum(task_other_cost.values(), ZERO)
    verified = sum(task_outcomes.values())
    total = inference + other
    return {"tasks":len(task_outcomes),"verified":verified,"calls":len(seen),"duplicates":duplicates,
        "input":total_input,"uncached":total_input-total_read-total_write,"cache_read":total_read,
        "cache_write":total_write,"output":total_output,"inference":inference,"other":other,
        "total":total,"unit":total/verified if verified else None,
        "per_task":{k:per_task[k]+task_other_cost[k] for k in task_outcomes}}

def fixture():
    def call(call_id, task_id, inp, read, write, out):
        return dict(call_id=call_id, task_id=task_id,rate_id="model-v1/price-v1",
            input_tokens=inp,cache_read_tokens=read,cache_write_tokens=write,output_tokens=out)
    calls = [call("call-1","task-1",9000,2000,1000,600),
             call("call-2","task-2",4000,1000,0,400),
             call("call-3","task-2",6000,2000,0,500),
             call("call-4","task-3",7000,0,0,300)]
    calls.append(dict(calls[0]))  # duplicate delivery; not a distinct inference
    return {"prices":[dict(rate_id="model-v1/price-v1",input="3",cache_read=".3",cache_write="3.75",output="15")],
            "tasks":[dict(task_id="task-1",verified_success=True,other_cost=".01",human_cost="0"),
                dict(task_id="task-2",verified_success=True,other_cost=".02",human_cost="2"),
                dict(task_id="task-3",verified_success=False,other_cost=".01",human_cost="0")],
            "calls":calls}

def run(data):
    r = report(data)
    print(f"Attempted tasks: {r['tasks']} | Verified successes: {r['verified']}")
    print(f"Unique billed calls: {r['calls']} | Duplicate deliveries ignored: {r['duplicates']}")
    print(f"Input: {r['input']} = {r['uncached']} uncached + {r['cache_read']} cache-read + {r['cache_write']} cache-write")
    print(f"Billable output: {r['output']}")
    print(f"Inference cost: ${r['inference']:.6f}")
    print(f"Other + human cost: ${r['other']:.6f}")
    print(f"Total workload cost: ${r['total']:.6f}")
    print("Cost per verified success: " + (f"${r['unit']:.6f}" if r["unit"] is not None else "undefined (zero successes)"))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",type=Path,help="local JSON usage ledger in fixture schema")
    parser.add_argument("--fixture-json",action="store_true",help="print example input JSON")
    args = parser.parse_args()
    if args.fixture_json:
        print(json.dumps(fixture(),indent=2))
    else:
        data = json.loads(args.input.read_text(encoding="utf-8"),parse_float=Decimal) if args.input else fixture()
        run(data)
