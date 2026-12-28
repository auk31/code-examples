import unittest
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import redirect_stdout
from io import StringIO
from running_cicd_workloads_utilizing_spot_instances import BuildStore, Interrupted, digest, demo

class TestBuildStore(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.path=Path(self.tmp.name)/"state.db"
        self.store=BuildStore(self.path)
        self.store.register("build","rev","toolchain")
    def tearDown(self):self.tmp.cleanup()

    def test_checkpoint_resume(self):
        with self.assertRaises(Interrupted):self.store.run_attempt("build","a","spot",interrupt_before="test")
        self.assertEqual(set(self.store.completed("build")),{"compile"})
        reopened=BuildStore(self.path)
        self.assertEqual(reopened.run_attempt("build","b","spot"),["test","package"])
        self.assertTrue(reopened.verified("build"))
        self.assertEqual(reopened.summary()["cost"],Decimal(".051"))

    def test_lost_completion_ack(self):
        with self.assertRaises(Interrupted):self.store.run_attempt("build","a","spot",drop_final_ack=True)
        self.assertTrue(self.store.verified("build"))
        # New worker checks checkpoints; no need to redo any work.
        self.assertEqual(self.store.run_attempt("build","b","spot"),[])
        self.assertEqual(len(self.store.completed("build")),3)

    def test_duplicate_charge_and_conflict(self):
        self.store.record_usage("a","build","spot",60)
        self.store.record_usage("a","build","spot",60)
        self.assertEqual(self.store.summary()["attempts"],1)
        self.assertEqual(self.store.summary()["cost"],Decimal(".003"))
        with self.assertRaisesRegex(ValueError,"conflicting"):
            self.store.record_usage("a","build","spot",61)

    def test_missing_prerequisite(self):
        with self.assertRaisesRegex(ValueError,"prerequisite"):
            self.store.commit_stage("build","test","forged")

    def test_wrong_artifact(self):
        with self.assertRaisesRegex(ValueError,"differs"):
            self.store.commit_stage("build","compile","forged")

    def test_checkpoint_replay(self):
        value=digest(self.store.seed("build"),"compile")
        self.store.commit_stage("build","compile",value)
        self.store.commit_stage("build","compile",value)
        self.assertEqual(len(self.store.completed("build")),1)

    def test_conflicting_job_identity(self):
        with self.assertRaisesRegex(ValueError,"conflicts"):
            self.store.register("build","different","toolchain")

    def test_zero_verified(self):
        self.assertIsNone(self.store.summary()["unit"])

    def test_demo_cost(self):
        with redirect_stdout(StringIO()):
            r=demo(Path(self.tmp.name)/"demo.db")
        self.assertEqual((r["jobs"],r["verified"],r["attempts"]),(3,2,4))
        self.assertEqual(r["cost"],Decimal(".199"))
        self.assertEqual(r["unit"],Decimal(".0995"))

if __name__=="__main__":unittest.main()
