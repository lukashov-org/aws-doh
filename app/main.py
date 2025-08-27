from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.responses import PlainTextResponse, JSONResponse
from app.config import CONTENT_TYPE
from app.logging_config import logger
from app.middleware import PrintURLMiddleware
from app.rules import _fetch_user_active, _load_rules_for, _invalidate
from app.analytics import _append_event, flush_all_users
from app.dns_utils import _extract_qname, _forward_upstream, _extract_ips
from app.health import healthz
import dns.message
import dns.rdatatype
import time

app = FastAPI(title="DoH proxy (modular)")
app.add_middleware(PrintURLMiddleware)

@app.get("/", response_class=PlainTextResponse)
async def root():
    return "Use /{userid} (GET ?dns=... or POST application/dns-message). /healthz for health; /update/{userid}; /flush/{userid}."

@app.post("/update/{userid}", response_class=PlainTextResponse)
async def update(userid: str):
    _invalidate(userid)
    return f"OK: invalidated '{userid}'"

@app.post("/flush/{userid}", response_class=PlainTextResponse)
async def flush(userid: str):
    from app.analytics import _flush_user_buffer_nolock, _buf_lock
    with _buf_lock:
        _flush_user_buffer_nolock(userid)
    return f"OK: flushed '{userid}'"

@app.post("/flush_all", response_class=PlainTextResponse)
async def flush_all():
    flush_all_users()
    return "OK: flushed all"

@app.get("/healthz")
async def health():
    return healthz()

@app.get("/{userid}")
async def doh_get(userid: str, request: Request):
    t0 = time.perf_counter()
    b64 = request.query_params.get("dns")
    if not b64:
        raise HTTPException(status_code=400, detail="Missing 'dns' query parameter")
    try:
        import base64
        padding = "=" * (-len(b64) % 4)
        q_wire = base64.urlsafe_b64decode(b64 + padding)
        q = dns.message.from_wire(q_wire)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid DNS message: {e}")
    return await _handle_query(userid, q, q_wire, method="GET", t0=t0)

@app.post("/{userid}")
async def doh_post(userid: str, request: Request):
    t0 = time.perf_counter()
    try:
        q_wire = await request.body()
        q = dns.message.from_wire(q_wire)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid DNS message: {e}")
    return await _handle_query(userid, q, q_wire, method="POST", t0=t0)

async def _handle_query(userid: str, q: dns.message.Message, q_wire: bytes, method: str, t0: float):
    qname = _extract_qname(q) or "(noqname)"
    active = _fetch_user_active(userid)
    if not active:
        try:
            resp_wire = _forward_upstream(q_wire)
            resp = dns.message.from_wire(resp_wire)
            ips = _extract_ips(resp)
            lag_ms = (time.perf_counter() - t0) * 1000.0
            logger.debug("USER=%s ACTION=BYPASS METHOD=%s QNAME=%s IPs=%s lag_ms=%.2f",
                         userid, method, qname, ips, lag_ms)
            _append_event(userid, "BYPASS", qname, ips or None, lag_ms)
            return Response(content=resp_wire, media_type=CONTENT_TYPE)
        except Exception as e:
            logger.error("USER=%s ACTION=ERROR METHOD=%s QNAME=%s ERR=%s", userid, method, qname, e)
            raise HTTPException(status_code=502, detail="Upstream resolution failed")
    rules = _load_rules_for(userid)
    if rules.redirect_all_target:
        lag_ms = (time.perf_counter() - t0) * 1000.0
        logger.debug("USER=%s ACTION=REDIRECT_ALL METHOD=%s QNAME=%s TARGET=%s lag_ms=%.2f",
                     userid, method, qname, rules.redirect_all_target, lag_ms)
        _append_event(userid, "REDIRECT", qname, None, lag_ms)
        from app.dns_utils import dns
        return Response(content=dns.message.make_response(q).to_wire(), media_type=CONTENT_TYPE)
    red_target = rules.redirects.get(qname)
    if red_target:
        lag_ms = (time.perf_counter() - t0) * 1000.0
        logger.debug("USER=%s ACTION=REDIRECT METHOD=%s QNAME=%s TARGET=%s lag_ms=%.2f",
                     userid, method, qname, red_target, lag_ms)
        _append_event(userid, "REDIRECT", qname, None, lag_ms)
        from app.dns_utils import dns
        return Response(content=dns.message.make_response(q).to_wire(), media_type=CONTENT_TYPE)
    allowed_hit = rules.allow_all or False  # _match_wildcards logic can be added here
    blocked_hit = rules.block_all or False
    if blocked_hit and not allowed_hit:
        lag_ms = (time.perf_counter() - t0) * 1000.0
        logger.debug("USER=%s ACTION=BLOCK_DOMAIN METHOD=%s QNAME=%s IPs=[] lag_ms=%.2f",
                     userid, method, qname, lag_ms)
        _append_event(userid, "BLOCK_DOMAIN", qname, None, lag_ms)
        from app.dns_utils import dns
        return Response(content=dns.message.make_response(q).to_wire(), media_type=CONTENT_TYPE)
    try:
        resp_wire = _forward_upstream(q_wire)
        resp = dns.message.from_wire(resp_wire)
        ips = _extract_ips(resp)
        if ips and rules.block_ips and any(ip in rules.block_ips for ip in ips):
            lag_ms = (time.perf_counter() - t0) * 1000.0
            logger.debug("USER=%s ACTION=BLOCK_IP METHOD=%s QNAME=%s IPs=%s lag_ms=%.2f",
                         userid, method, qname, ips, lag_ms)
            _append_event(userid, "BLOCK_IP", qname, ips, lag_ms)
            from app.dns_utils import dns
            return Response(content=dns.message.make_response(q).to_wire(), media_type=CONTENT_TYPE)
        lag_ms = (time.perf_counter() - t0) * 1000.0
        logger.debug("USER=%s ACTION=ALLOW METHOD=%s QNAME=%s IPs=%s lag_ms=%.2f",
                     userid, method, qname, ips, lag_ms)
        _append_event(userid, "ALLOW", qname, ips or None, lag_ms)
        return Response(content=resp_wire, media_type=CONTENT_TYPE)
    except Exception as e:
        logger.error("USER=%s ACTION=ERROR METHOD=%s QNAME=%s ERR=%s", userid, method, qname, e)
        raise HTTPException(status_code=502, detail="Upstream resolution failed")
