"""Local transactional-outbox and effect-reconciliation demonstration.

Two SQLite databases model independently committed application and provider state.
No external systems, real payments, credentials or network are involved.
"""
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


class Conflict(Exception):
    """The same business operation was presented with different parameters."""


class SimulatedCrash(Exception):
    """Process stops after provider commit, before local receipt persistence."""


@dataclass(frozen=True)
class AuthorizedAction:
    # Supplied by a trusted, independent authorization adapter, not the model.
    # The adapter is outside this sample's scope.
    tenant: str
    case_id: str
    payment: str
    cents: int
    currency: str
    principal: str
    agent: str
    purpose: str
    policy_version: str
    approval_id: str

    def key(self) -> str:
        # The business identifier is independent of retry count and model output.
        return canonical([self.tenant, "refund", self.case_id])


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def connect(path):
    conn = sqlite3.connect(path, isolation_level=None, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def transaction(conn):
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        conn.rollback()
        raise
    else:
        conn.commit()


def payment_fields(action):
    return {key: action[key] for key in ("tenant", "payment", "cents", "currency")}


class Provider:
    """Simulated provider with persistent business-key idempotency semantics."""
    def __init__(self, path):
        self.db = connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS payments(
                tenant TEXT, payment TEXT, currency TEXT,
                balance INTEGER CHECK(balance >= 0),
                PRIMARY KEY(tenant, payment));
            CREATE TABLE IF NOT EXISTS effects(
                operation_key TEXT PRIMARY KEY,
                payment_json TEXT NOT NULL,
                receipt TEXT NOT NULL);
            INSERT OR IGNORE INTO payments VALUES ('shop-a','p-903','USD',30000);
        """)

    def close(self):
        self.db.close()

    def balance(self):
        return self.db.execute("SELECT balance FROM payments").fetchone()[0]

    def find(self, key):
        row = self.db.execute("SELECT receipt FROM effects WHERE operation_key=?",
                              (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def all_receipts(self):
        return {row[0]: json.loads(row[1]) for row in
                self.db.execute("SELECT operation_key, receipt FROM effects")}

    def submit(self, key, payment, *, lose_response=False):
        if type(payment["cents"]) is not int or payment["cents"] <= 0:
            raise ValueError("invalid cents")
        body = canonical(payment)
        with transaction(self.db):
            old = self.db.execute(
                "SELECT payment_json, receipt FROM effects WHERE operation_key=?",
                (key,)).fetchone()
            if old:
                if old["payment_json"] != body:
                    raise Conflict("provider key reused with different parameters")
                receipt = json.loads(old["receipt"])
            else:
                # Authoritative, conditional balance check and mutation in one DB.
                cursor = self.db.execute("""
                    UPDATE payments SET balance=balance-?
                    WHERE tenant=? AND payment=? AND currency=? AND balance>=?
                """, (payment["cents"], payment["tenant"], payment["payment"],
                      payment["currency"], payment["cents"]))
                status = "CONFIRMED" if cursor.rowcount == 1 else "REJECTED"
                receipt = dict(payment, operation_key=key, status=status,
                               provider_reference="rf-" + digest(key)[:12])
                self.db.execute("INSERT INTO effects VALUES (?,?,?)",
                                (key, body, canonical(receipt)))
        # The simulated transport can lose the response AFTER a durable commit.
        if lose_response:
            raise TimeoutError("provider response lost")
        return receipt


class Journal:
    """Application operation ledger, outbox and evidence events."""
    def __init__(self, path):
        self.db = connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS operations(
                operation_key TEXT PRIMARY KEY, action_json TEXT NOT NULL,
                action_hash TEXT NOT NULL,
                state TEXT NOT NULL CHECK(state IN
                    ('PENDING','SUBMITTED','UNKNOWN','CONFIRMED','REJECTED')),
                receipt TEXT);
            CREATE TABLE IF NOT EXISTS outbox(
                operation_key TEXT PRIMARY KEY REFERENCES operations(operation_key),
                state TEXT NOT NULL CHECK(state IN ('READY','CLAIMED','DONE')));
            CREATE TABLE IF NOT EXISTS evidence(
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                operation_key TEXT NOT NULL REFERENCES operations(operation_key),
                event TEXT NOT NULL, detail TEXT NOT NULL,
                observed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        """)

    def close(self):
        self.db.close()

    def _event(self, key, event, detail):
        # Called inside a local transaction. This is an application-level log,
        # not a tamper-proof journal against a privileged database administrator.
        self.db.execute(
            "INSERT INTO evidence(operation_key,event,detail) VALUES (?,?,?)",
            (key, event, canonical(detail)))

    def accept(self, action: AuthorizedAction):
        """Trusted authorization adapter only. No authorization from a string."""
        data = asdict(action)
        if (type(action.cents) is not int or action.cents <= 0 or
                any(not isinstance(v, str) or not v for k, v in data.items()
                    if k != "cents")):
            raise ValueError("invalid action shape")
        key, body = action.key(), canonical(data)
        with transaction(self.db):
            old = self.db.execute("SELECT action_json FROM operations WHERE operation_key=?",
                                  (key,)).fetchone()
            if old:
                if old[0] != body:
                    raise Conflict("operation key reused with different action")
                return key  # idempotent acceptance
            self.db.execute("INSERT INTO operations VALUES (?,?,?,'PENDING',NULL)",
                            (key, body, digest(body)))
            self.db.execute("INSERT INTO outbox VALUES (?,'READY')", (key,))
            self._event(key, "ACCEPTED", {"action_hash": digest(body),
                        "policy_version": action.policy_version,
                        "approval_id": action.approval_id})
        return key

    def status(self, key):
        row = self.db.execute("SELECT * FROM operations WHERE operation_key=?",
                              (key,)).fetchone()
        if row is None:
            raise KeyError(key)
        return dict(row)

    def events(self, key):
        return [row[0] for row in self.db.execute(
            "SELECT event FROM evidence WHERE operation_key=? ORDER BY seq", (key,))]

    def _receipt_valid(self, row, receipt):
        action = json.loads(row["action_json"])
        return (digest(row["action_json"]) == row["action_hash"]
                and receipt.get("operation_key") == row["operation_key"]
                and receipt.get("status") in ("CONFIRMED", "REJECTED")
                and bool(receipt.get("provider_reference"))
                and all(receipt.get(k) == v for k, v in payment_fields(action).items()))

    def _record_receipt(self, key, receipt):
        with transaction(self.db):
            row = self.status(key)
            if not self._receipt_valid(row, receipt):
                raise Conflict("provider receipt does not match authorized action")
            if row["state"] in ("CONFIRMED", "REJECTED"):
                if json.loads(row["receipt"]) != receipt:
                    raise Conflict("terminal receipt changed")
                return receipt
            if row["state"] not in ("SUBMITTED", "UNKNOWN"):
                raise Conflict("receipt without recorded submission")
            self.db.execute("UPDATE operations SET state=?,receipt=? WHERE operation_key=?",
                            (receipt["status"], canonical(receipt), key))
            self.db.execute("UPDATE outbox SET state='DONE' WHERE operation_key=?", (key,))
            self._event(key, receipt["status"], receipt)
        return receipt

    def _unknown(self, key):
        with transaction(self.db):
            if self.status(key)["state"] == "SUBMITTED":
                self.db.execute("UPDATE operations SET state='UNKNOWN' WHERE operation_key=?",
                                (key,))
                self._event(key, "UNKNOWN", {"reason": "no observed provider result"})

    def dispatch(self, key, provider, *, lose_response=False, crash=False):
        # Claim one operation BEFORE external work. No transaction remains open
        # across the downstream call. Duplicate delivery never issues a new key.
        with transaction(self.db):
            row = self.status(key)
            first = row["state"] == "PENDING"
            if first:
                cur = self.db.execute("UPDATE outbox SET state='CLAIMED' "
                                      "WHERE operation_key=? AND state='READY'", (key,))
                if cur.rowcount != 1:
                    raise Conflict("outbox and operation disagree")
                self.db.execute("UPDATE operations SET state='SUBMITTED' WHERE operation_key=?",
                                (key,))
                self._event(key, "SUBMITTED", {})
        if not first:
            return self.reconcile(key, provider)
        try:
            receipt = provider.submit(key, payment_fields(json.loads(row["action_json"])),
                                      lose_response=lose_response)
        except TimeoutError:
            self._unknown(key)
            return None
        if crash:
            raise SimulatedCrash("after provider commit; local receipt missing")
        return self._record_receipt(key, receipt)

    def reconcile(self, key, provider):
        row = self.status(key)
        if row["state"] in ("CONFIRMED", "REJECTED"):
            return json.loads(row["receipt"])
        if row["state"] == "PENDING":
            # Not yet dispatched: do not discover/accept a surprise effect.
            return None
        receipt = provider.find(key)
        if receipt is None:
            # An absent read is not necessarily proof the first call did not
            # commit, especially with real eventually consistent providers.
            self._unknown(key)
            return None
        return self._record_receipt(key, receipt)

    def coverage(self, provider):
        """Reconcile this demo's entire authoritative provider effect population."""
        observed = provider.all_receipts()
        rows = {r["operation_key"]: dict(r) for r in
                self.db.execute("SELECT * FROM operations")}
        missing, mismatch, unrecorded = [], [], []
        for key, receipt in observed.items():
            row = rows.get(key)
            if row is None:
                unrecorded.append(key)
            elif (row["state"] != receipt["status"] or row["receipt"] is None):
                missing.append(key)
            elif (not self._receipt_valid(row, receipt)
                  or json.loads(row["receipt"]) != receipt):
                mismatch.append(key)
        for key, row in rows.items():
            if row["state"] in ("CONFIRMED", "REJECTED") and key not in observed:
                mismatch.append(key)
        return {
            "provider_effects": len(observed),
            "missing_receipts": sorted(missing),
            "unrecorded_effects": sorted(unrecorded),
            "mismatches": sorted(mismatch),
            "unresolved_operations": sorted(k for k, r in rows.items()
                if r["state"] not in ("CONFIRMED", "REJECTED")),
        }


def fixture(case_id="case-4821", cents=12_000):
    # Synthetic authorized action. IDs are fictional; no actual approval
    # service, IAM identity, or cryptographic binding is implemented here.
    return AuthorizedAction("shop-a", case_id, "p-903", cents, "USD",
                            "clerk-184", "billing-agent", "duplicate-charge",
                            "refund-v8", "approval-771")


def main():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        provider = Provider(root / "provider.db")
        journal = Journal(root / "journal.db")
        action = fixture()
        key = journal.accept(action)
        journal.dispatch(key, provider, lose_response=True)
        print("Lost provider response:", journal.status(key)["state"])
        print("Provider refund count:", len(provider.all_receipts()))
        print("Missing receipts:", len(journal.coverage(provider)["missing_receipts"]))
        journal.close()
        # Re-open persistent application state, simulating a new worker.
        journal = Journal(root / "journal.db")
        print("Reconcile:", journal.reconcile(key, provider)["status"])
        print("Duplicate delivery:", journal.dispatch(key, provider)["status"])
        print("Provider refund count:", len(provider.all_receipts()))
        print("Remaining refundable balance:", provider.balance(), "cents")
        coverage = journal.coverage(provider)
        print("Evidence gaps:", sum(len(coverage[k]) for k in (
            "missing_receipts", "unrecorded_effects", "mismatches")))
        print("Evidence trail:", " -> ".join(journal.events(key)))
        journal.close()
        provider.close()


if __name__ == "__main__":
    main()
