"""Offline ASFF latest-observation deduplication with human review routing."""
import json
from datetime import datetime


def finding(identity, account, severity, updated, workflow="NEW", record="ACTIVE"):
    """Synthetic projected finding, not a BatchImportFindings request."""
    return {"ProductArn": "arn:aws:securityhub:us-east-1::product/aws/securityhub",
            "Id": identity, "AwsAccountId": account, "Region": "us-east-1",
            "Severity": {"Label": severity}, "Workflow": {"Status": workflow},
            "RecordState": record, "UpdatedAt": updated}


FINDINGS = [
    finding("example-1", "111111111111", "HIGH", "2026-12-28T12:00:00Z"),
    finding("example-1", "111111111111", "HIGH", "2026-12-28T11:00:00Z"),
    finding("example-2", "222222222222", "CRITICAL", "2026-12-28T11:00:00Z"),
    finding("example-2", "222222222222", "CRITICAL", "2026-12-28T12:00:00Z", "RESOLVED"),
    finding("example-3", "111111111111", "MEDIUM", "2026-12-28T12:00:00Z"),
]


def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timezone required")
    return dt


def review_queue(findings):
    latest = {}
    ambiguous = set()
    for f in findings:
        key = f["ProductArn"], f["Id"]
        t = timestamp(f["UpdatedAt"])
        old = latest.get(key)
        if old is None or t > old[0]:
            latest[key] = (t, f)
            ambiguous.discard(key)
        elif t == old[0] and f != old[1]:
            ambiguous.add(key)
    rows = []
    for key, (_, f) in sorted(latest.items()):
        severity = f.get("Severity", {}).get("Label")
        workflow = f.get("Workflow", {}).get("Status")
        state = f.get("RecordState")
        if key in ambiguous:
            # Do not silently pick one of two conflicting equal-time versions.
            route = "VERIFY_CONFLICT"
        elif state == "ARCHIVED" or workflow in {"RESOLVED", "SUPPRESSED"}:
            continue
        elif state != "ACTIVE" or workflow not in {"NEW", "NOTIFIED"}:
            route = "VERIFY_STATE"
        elif severity in {"CRITICAL", "HIGH"}:
            route = "SECURITY_REVIEW"
        else:
            route = "OWNER_REVIEW"
        rows.append({"product": key[0], "id": key[1], "route": route})
    return rows


if __name__ == "__main__":
    print(json.dumps(review_queue(FINDINGS), indent=2))
