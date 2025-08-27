import time
import tempfile
from fastapi.responses import JSONResponse
from botocore.exceptions import ClientError
from app.config import USERS_TABLE, DNS_TABLE, S3_BUCKET, ANALYTICS_TMP_DIR
from app.rules import _dynamo
from app.logging_config import logger
from app.dns_utils import _forward_upstream
import dns.message
import dns.rdatatype

def healthz():
    checks = {}
    overall_ok = True
    t0 = time.perf_counter()
    try:
        _dynamo.describe_table(TableName=USERS_TABLE)
        _dynamo.describe_table(TableName=DNS_TABLE)
        ok = True
        details = "ok"
    except ClientError as e:
        ok = False
        details = f"dynamodb error: {e.response.get('Error', {}).get('Message','')}"
        logger.error("health dynamodb error: %s", details)
    checks["dynamodb"] = {"ok": ok, "details": details, "dur_ms": round((time.perf_counter() - t0)*1000, 2)}
    overall_ok &= ok
    t0 = time.perf_counter()
    s3_ok = True
    s3_details = "ok"
    key = f"healthcheck/{int(time.time())}.txt"
    try:
        from app.analytics import _s3
        _s3.head_bucket(Bucket=S3_BUCKET)
        _s3.put_object(Bucket=S3_BUCKET, Key=key, Body=b"ok")
        _s3.delete_object(Bucket=S3_BUCKET, Key=key)
    except ClientError as e:
        s3_ok = False
        s3_details = f"s3 error: {e.response.get('Error', {}).get('Message','')}"
        logger.error("health s3 error: %s", s3_details)
    checks["s3"] = {"ok": s3_ok, "details": s3_details, "dur_ms": round((time.perf_counter() - t0)*1000, 2)}
    overall_ok &= s3_ok
    t0 = time.perf_counter()
    up_ok = True
    up_details = "ok"
    try:
        q = dns.message.make_query("example.com", dns.rdatatype.A)
        _ = _forward_upstream(q.to_wire())
    except Exception as e:
        up_ok = False
        up_details = f"upstream error: {e}"
        logger.error("health upstream error: %s", up_details)
    checks["upstream"] = {"ok": up_ok, "details": up_details, "dur_ms": round((time.perf_counter() - t0)*1000, 2)}
    overall_ok &= up_ok
    t0 = time.perf_counter()
    tmp_ok = True
    tmp_details = "ok"
    try:
        with tempfile.NamedTemporaryFile(dir=ANALYTICS_TMP_DIR, prefix="hc_", suffix=".tmp", delete=True) as f:
            f.write(b"ok"); f.flush()
    except Exception as e:
        tmp_ok = False
        tmp_details = f"tmp error: {e}"
        logger.error("health tmp error: %s", tmp_details)
    checks["tmpdir"] = {"ok": tmp_ok, "details": tmp_details, "dur_ms": round((time.perf_counter() - t0)*1000, 2)}
    overall_ok &= tmp_ok
    status = "ok" if overall_ok else "fail"
    code = 200 if overall_ok else 503
    return JSONResponse({"status": status, "checks": checks}, status_code=code)
