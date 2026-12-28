"""Offline account enrollment and declared control coverage check."""
import json

OU = "arn:aws:organizations::123456789012:ou/o-example1234/ou-abcd-efgh1234"
BASELINE = "arn:aws:controltower:us-east-1::baseline/EXAMPLE"
CONTROL = "arn:aws:controlcatalog:::control/EXAMPLE"
# Representative AWS API projections, entirely synthetic identifiers.
ACCOUNTS = {"Accounts": [
    {"Id": "111111111111", "Name": "orders", "State": "ACTIVE"},
    {"Id": "222222222222", "Name": "billing", "State": "ACTIVE"},
    {"Id": "333333333333", "Name": "legacy", "State": "SUSPENDED"},
]}
BASELINES = {"enabledBaselines": [
    {"targetIdentifier": "arn:aws:organizations::123456789012:account/o-example1234/111111111111",
     "baselineIdentifier": BASELINE, "statusSummary": {"status": "SUCCEEDED"}},
]}
CONTROLS = {"enabledControls": [
    {"targetIdentifier": OU, "controlIdentifier": CONTROL,
     "statusSummary": {"status": "SUCCEEDED"}, "driftStatusSummary": {"driftStatus": "IN_SYNC"}},
]}


def audit(accounts, baselines, controls):
    """Evaluate complete, single-OU inventory. Unknown evidence blocks PASS."""
    def incomplete(response, token):
        return bool(response.get(token))

    if (incomplete(accounts, "NextToken") or incomplete(baselines, "nextToken")
            or incomplete(controls, "nextToken")):
        raise ValueError("Inventory incomplete: retrieve all pages before auditing")
    active = [a for a in accounts["Accounts"] if a.get("State") == "ACTIVE"]
    unknown = [a["Id"] for a in accounts["Accounts"] if "State" not in a]
    result = []
    for account in sorted(active, key=lambda a: a["Id"]):
        target = ("arn:aws:organizations::123456789012:account/o-example1234/"
                  + account["Id"])
        records = [b for b in baselines["enabledBaselines"]
                   if b.get("targetIdentifier") == target
                   and b.get("baselineIdentifier") == BASELINE]
        reasons = []
        if len(records) != 1 or records[0].get("statusSummary", {}).get("status") != "SUCCEEDED":
            reasons.append("account baseline not confirmed")
        configured = [c for c in controls["enabledControls"]
                      if c.get("targetIdentifier") == OU and c.get("controlIdentifier") == CONTROL]
        if (len(configured) != 1
                or configured[0].get("statusSummary", {}).get("status") != "SUCCEEDED"
                or configured[0].get("driftStatusSummary", {}).get("driftStatus") != "IN_SYNC"):
            reasons.append("OU control not confirmed in sync")
        result.append({"account": account["Id"], "result": "REVIEW" if reasons else "PASS",
                       "reasons": reasons})
    for account_id in unknown:
        result.append({"account": account_id, "result": "REVIEW",
                       "reasons": ["account state unknown"]})
    return result


if __name__ == "__main__":
    print(json.dumps(audit(ACCOUNTS, BASELINES, CONTROLS), indent=2))
