import hashlib
import hmac
import json
import os
import sys
import time
import uuid
import urllib.error
import urllib.request

URL = os.getenv(
    "MEDSLOT_WEBHOOK_URL",
    "http://localhost:80/api/v1/webhooks/lab-results/",
)
SECRET = os.getenv("WEBHOOK_HMAC_SECRET", "dev-hmac-secret")
JWT = os.getenv("SERVICE_JWT_TOKEN", "dev-service-jwt")
ORDER_EXT_ID = os.getenv("SMOKE_ORDER_EXTERNAL_ID", "ORD-SMOKE-001")


def _decode_body(raw_bytes: bytes):
    text = raw_bytes.decode("utf-8", errors="replace").strip()
    if not text:
        return {}
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"raw": text[:500]}


def post_signed(payload: dict, event_id: str, secret: str, ts_offset: int = 0):
    raw_body = json.dumps(payload, sort_keys=True).encode("utf-8")
    ts = str(int(time.time()) + ts_offset)
    sig = hmac.new(
        secret.encode("utf-8"),
        f"{ts}.".encode("utf-8") + raw_body,
        hashlib.sha256,
    ).hexdigest()
    req = urllib.request.Request(
        URL,
        data=raw_body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "X-Signature-256": f"sha256={sig}",
            "X-Timestamp": ts,
            "Idempotency-Key": event_id,
            "X-Request-ID": f"smoke-{uuid.uuid4()}",
            "Authorization": f"Bearer {JWT}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, _decode_body(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, _decode_body(e.read())


def main():
    event_id = f"evt-{uuid.uuid4()}"
    payload = {
        "event_id": event_id,
        "order_external_id": ORDER_EXT_ID,
        "status": "READY",
        "summary": "Smoke lab report",
    }

    code, body = post_signed(payload, event_id, SECRET)
    print("1. Happy path:", code, body)
    assert code == 202, f"Expected 202, got {code}"

    code_dup, body_dup = post_signed(payload, event_id, SECRET)
    print("2. Duplicate:", code_dup, body_dup)
    assert code_dup == 200 and body_dup.get("status") == "duplicate_ignored"

    code_bad, body_bad = post_signed(payload, f"evt-{uuid.uuid4()}", "wrong-secret")
    print("3. Bad signature:", code_bad, body_bad)
    assert code_bad == 401

    print("SMOKE OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
