"""Offline CodePipeline event triage: a bounded, read-only diagnostic envelope."""
import json
import re

EVENT = {
    "version": "0", "id": "local-event-1",
    "detail-type": "CodePipeline Pipeline Execution State Change",
    "source": "aws.codepipeline", "account": "111111111111",
    "region": "us-west-2", "time": "2026-12-28T12:00:00Z",
    "resources": ["arn:aws:codepipeline:us-west-2:111111111111:orders"],
    "detail": {"pipeline": "orders", "execution-id": "12345678-1234-5678-abcd-12345678abcd",
               "state": "FAILED", "version": 4.0, "pipeline-execution-attempt": 1.0}
}
# Pre-classified synthetic evidence. No raw logs, prompts or secrets are forwarded.
EVIDENCE = ["TEST_FAILURE", "UNTRUSTED_RAW_LOG", "DEPENDENCY_TIMEOUT"]
ALLOWED = {"TEST_FAILURE", "DEPENDENCY_TIMEOUT", "BUILD_TIMEOUT"}
MAX_EVIDENCE = 2
MAX_BYTES = 512


def diagnostic_envelope(event, evidence):
    detail = event.get("detail", {})
    if (event.get("source") != "aws.codepipeline"
            or event.get("detail-type") != "CodePipeline Pipeline Execution State Change"
            or detail.get("state") != "FAILED"):
        return None
    # This local allowlist represents upstream verified event scope.
    if (event.get("account"), event.get("region"), detail.get("pipeline")) != (
            "111111111111", "us-west-2", "orders"):
        raise ValueError("event outside allowed scope")
    execution_id = detail.get("execution-id", "")
    if not isinstance(execution_id, str) or not re.fullmatch(
            r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", execution_id):
        raise ValueError("invalid execution ID")
    attempt = detail.get("pipeline-execution-attempt")
    if type(attempt) not in {int, float} or not 1 <= attempt <= 1000 or attempt != int(attempt):
        raise ValueError("invalid execution attempt")
    facts = sorted(set(x for x in evidence if isinstance(x, str) and x in ALLOWED))
    envelope = {"pipeline": detail["pipeline"], "execution_id": execution_id,
                "attempt": int(attempt), "evidence_codes": facts[:MAX_EVIDENCE],
                "permission": "ADVISE_ONLY"}
    if len(json.dumps(envelope).encode("utf-8")) > MAX_BYTES:
        raise ValueError("diagnostic envelope exceeds byte budget")
    return envelope


def deterministic_stub(envelope):
    """A local stand-in for assistant review, NOT an Amazon Q API call."""
    if envelope is None:
        return {"route": "IGNORE"}
    codes = envelope["evidence_codes"]
    diagnosis = ("Review failed test report" if "TEST_FAILURE" in codes
                 else "Review dependency timeouts" if "DEPENDENCY_TIMEOUT" in codes
                 else "Inspect evidence manually")
    return {"diagnosis": diagnosis, "route": "HUMAN_REVIEW", "deployment_changed": False}


if __name__ == "__main__":
    envelope = diagnostic_envelope(EVENT, EVIDENCE)
    print(json.dumps({"envelope": envelope, "result": deterministic_stub(envelope)}, indent=2))
