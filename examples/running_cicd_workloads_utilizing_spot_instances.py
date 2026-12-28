"""Offline CI checkpoint simulation. No EC2, Jenkins API, or cloud resources."""
from __future__ import annotations

from decimal import Decimal
import hashlib
from pathlib import Path
import sqlite3
import tempfile

STAGES = (("compile", 360), ("test", 240), ("package", 180))
RATES = {"spot": Decimal(".18"), "on-demand": Decimal(".60")}  # fictional USD/hour

def digest(previous: str, stage: str):
    return hashlib.sha256((previous + "|" + stage).encode()).hexdigest()

class Interrupted(RuntimeError):
    pass

class BuildStore:
    def __init__(self, path: Path):
        self.path=path
        with sqlite3.connect(path) as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS jobs(
                id TEXT PRIMARY KEY, revision TEXT NOT NULL, toolchain TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS checkpoints(
                job TEXT REFERENCES jobs(id), stage TEXT, artifact TEXT NOT NULL,
                PRIMARY KEY(job,stage)
            );
            CREATE TABLE IF NOT EXISTS attempts(
                id TEXT PRIMARY KEY, job TEXT REFERENCES jobs(id),
                worker TEXT, seconds INTEGER NOT NULL
            );
            """)
    def register(self, job, revision, toolchain):
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT OR IGNORE INTO jobs VALUES (?,?,?)",(job,revision,toolchain))
            row=db.execute("SELECT revision,toolchain FROM jobs WHERE id=?",(job,)).fetchone()
            if row != (revision,toolchain):
                raise ValueError("job identity conflicts with pinned source/toolchain")
    def seed(self, job):
        with sqlite3.connect(self.path) as db:
            row=db.execute("SELECT revision,toolchain FROM jobs WHERE id=?",(job,)).fetchone()
        if row is None: raise ValueError("unknown job")
        return digest(row[0],row[1])
    def completed(self, job):
        with sqlite3.connect(self.path) as db:
            return dict(db.execute("SELECT stage,artifact FROM checkpoints WHERE job=?",(job,)))
    def commit_stage(self, job, stage, artifact):
        # Serialize checkpoint validation and insertion; same result replay is safe.
        sequence=[name for name,_ in STAGES]
        if stage not in sequence: raise ValueError("unknown stage")
        i=sequence.index(stage)
        previous=self.seed(job)
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            observed=dict(db.execute("SELECT stage,artifact FROM checkpoints WHERE job=?",(job,)))
            for preceding in sequence[:i]:
                expected=digest(previous,preceding)
                if observed.get(preceding)!=expected:
                    raise ValueError("missing or invalid prerequisite")
                previous=expected
            if artifact!=digest(previous,stage):
                raise ValueError("artifact differs from pinned deterministic stage result")
            old=observed.get(stage)
            if old is not None and old != artifact: raise ValueError("conflicting replay")
            db.execute("INSERT OR IGNORE INTO checkpoints VALUES (?,?,?)",(job,stage,artifact))
    def record_usage(self, attempt, job, worker, seconds):
        if worker not in RATES or type(seconds) is not int or seconds<0:
            raise ValueError("invalid usage event")
        self.seed(job)  # reject unknown jobs
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT OR IGNORE INTO attempts VALUES (?,?,?,?)",(attempt,job,worker,seconds))
            row=db.execute("SELECT job,worker,seconds FROM attempts WHERE id=?",(attempt,)).fetchone()
            if row!=(job,worker,seconds):
                raise ValueError("conflicting duplicate usage record")
    def verified(self, job):
        # Controller recomputes the expected stage digests independently of a worker's success message.
        previous=self.seed(job)
        observed=self.completed(job)
        for stage,_ in STAGES:
            previous=digest(previous,stage)
            if observed.get(stage)!=previous:return False
        return True
    def run_attempt(self, job, attempt, worker, interrupt_before=None, drop_final_ack=False):
        """A local fixture worker; an interrupted stage never commits its result."""
        if worker not in RATES: raise ValueError("unknown worker type")
        if interrupt_before is not None and interrupt_before not in dict(STAGES):
            raise ValueError("unknown interruption stage")
        with sqlite3.connect(self.path) as db:
            if db.execute("SELECT 1 FROM attempts WHERE id=?",(attempt,)).fetchone():
                # A retry is a new execution attempt ID; duplicate events use record_usage.
                raise ValueError("execution attempt already metered")
        previous=self.seed(job)
        observed=self.completed(job)
        elapsed=0
        performed=[]
        try:
            for stage,seconds in STAGES:
                expected=digest(previous,stage)
                if observed.get(stage)==expected:
                    previous=expected
                    continue
                elapsed+=seconds
                if stage==interrupt_before:
                    raise Interrupted("interrupted before checkpoint: "+stage)
                self.commit_stage(job,stage,expected)
                previous=expected
                performed.append(stage)
            if drop_final_ack:
                raise Interrupted("final work committed, completion acknowledgement lost")
        finally:
            # The simulator records elapsed synthetic usage even on loss. Real usage comes
            # from cloud billing/telemetry, not a worker's finally block.
            self.record_usage(attempt,job,worker,elapsed)
        return performed
    def summary(self):
        with sqlite3.connect(self.path) as db:
            jobs=[row[0] for row in db.execute("SELECT id FROM jobs ORDER BY id")]
            rows=db.execute("SELECT worker,seconds FROM attempts").fetchall()
        total=sum((RATES[worker]*seconds/Decimal(3600) for worker,seconds in rows),Decimal(0))
        verified=sum(self.verified(job) for job in jobs)
        return {"jobs":len(jobs),"verified":verified,"attempts":len(rows),"cost":total,
                "unit":total/verified if verified else None}

def demo(path):
    store=BuildStore(path)
    for job in ("build-a","build-b","build-c"):
        store.register(job,"revision:"+job,"toolchain:v1")
    try: store.run_attempt("build-a","a-1","spot",interrupt_before="test")
    except Interrupted as exc: print(f"build-a: {exc}")
    print("build-a: saved checkpoints =", ", ".join(store.completed("build-a")))
    # Another worker opens the durable store, analogous to a new agent.
    store=BuildStore(path)
    try: store.run_attempt("build-a","a-2","spot",drop_final_ack=True)
    except Interrupted as exc: print(f"build-a: {exc}")
    # The controller sees committed evidence even though the acknowledgment was lost.
    print("build-a: verified after lost acknowledgement =",store.verified("build-a"))
    print("build-b: On-Demand fallback completed =",", ".join(store.run_attempt("build-b","b-1","on-demand")))
    try: store.run_attempt("build-c","c-1","spot",interrupt_before="compile")
    except Interrupted as exc: print(f"build-c: {exc}")
    store.record_usage("a-2","build-a","spot",420)  # duplicate billing replay
    r=store.summary()
    print(f"Attempted builds: {r['jobs']} | Verified builds: {r['verified']} | Metered attempts: {r['attempts']}")
    print(f"Simulated compute cost: ${r['cost']:.4f}")
    print("Cost per verified build: " + (f"${r['unit']:.4f}" if r["unit"] is not None else "undefined"))
    return r

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder:
        demo(Path(folder)/"checkpoints.db")
