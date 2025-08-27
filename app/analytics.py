import threading
import time
from typing import Dict, Tuple, Any, Optional, List
import pyarrow as pa
import pyarrow.parquet as pq
from app.config import ANALYTICS_FLUSH_SECONDS, ANALYTICS_MAX_RECORDS, ANALYTICS_TMP_DIR, S3_BUCKET
from app.logging_config import logger
import boto3
from app.models import Rules

_s3 = boto3.client("s3")
_buffers: Dict[str, Dict[str, Any]] = {}
_buf_lock = threading.Lock()

def _append_event(userid: str, action: str, qname: str, ips: Optional[List[str]], lag_ms: float):
    epoch = int(time.time())
    keys = []
    if ips:
        for ip in ips:
            keys.append((action, qname, ip))
    else:
        keys.append((action, qname, None))
    with _buf_lock:
        buf = _buffers.setdefault(userid, {"agg": {}, "last": epoch, "events": 0})
        agg: Dict[Tuple[str, str, Optional[str]], Dict[str, Any]] = buf["agg"]
        for k in keys:
            slot = agg.get(k)
            if slot:
                slot["count"] += 1
                slot["lag_sum_ms"] += float(lag_ms)
                if epoch > slot["epoch"]:
                    slot["epoch"] = epoch
            else:
                agg[k] = {"count": 1, "epoch": epoch, "lag_sum_ms": float(lag_ms)}
        buf["events"] += 1
        if (epoch - buf["last"] >= ANALYTICS_FLUSH_SECONDS) or (buf["events"] >= ANALYTICS_MAX_RECORDS):
            _flush_user_buffer_nolock(userid)

def _flush_user_buffer_nolock(userid: str):
    buf = _buffers.get(userid)
    if not buf:
        return
    agg: Dict[Tuple[str, str, Optional[str]], Dict[str, Any]] = buf.get("agg", {})
    if not agg:
        buf["last"] = int(time.time())
        buf["events"] = 0
        return
    rows: List[Dict[str, Any]] = []
    for (action, url, ip), payload in agg.items():
        cnt = int(payload["count"])
        lag_avg = float(payload["lag_sum_ms"]) / cnt if cnt > 0 else 0.0
        rows.append({
            "action": action,
            "url": url,
            "ip": ip,
            "epoch": int(payload["epoch"]),
            "count": cnt,
            "lag_ms_avg": lag_avg
        })
    flush_epoch = int(time.time())
    table = pa.Table.from_pylist(rows, schema=pa.schema([
        pa.field("action", pa.string()),
        pa.field("url", pa.string()),
        pa.field("ip", pa.string()),
        pa.field("epoch", pa.int64()),
        pa.field("count", pa.int64()),
        pa.field("lag_ms_avg", pa.float64()),
    ]))
    fname = f"{ANALYTICS_TMP_DIR}/dns_{userid}_{flush_epoch}.parquet"
    pq.write_table(table, fname, compression="snappy")
    key = f"userid={userid}/{flush_epoch}.parquet"
    _s3.upload_file(fname, S3_BUCKET, key)
    logger.debug("Analytics flush: user=%s groups=%d rows=%d s3://%s/%s",
                 userid, len(agg), len(rows), S3_BUCKET, key)
    _buffers[userid] = {"agg": {}, "last": flush_epoch, "events": 0}

def flush_all_users():
    with _buf_lock:
        for uid in list(_buffers.keys()):
            _flush_user_buffer_nolock(uid)
