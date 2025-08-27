import dns.message
import dns.query
import dns.rdatatype
import dns.name
from app.config import UPSTREAM_IP, UPSTREAM_PORT, UPSTREAM_PROTO, TIMEOUT

def _normalize_fqdn(name: str) -> str:
    n = name.lower().rstrip(".")
    return n + "."

def _extract_qname(q: dns.message.Message) -> str:
    if not q.question:
        return None
    return _normalize_fqdn(q.question[0].name.to_text())

def _forward_upstream(q_wire: bytes) -> bytes:
    q = dns.message.from_wire(q_wire)
    if UPSTREAM_PROTO.lower() == "tcp":
        r = dns.query.tcp(q, UPSTREAM_IP, port=UPSTREAM_PORT, timeout=TIMEOUT)
    else:
        r = dns.query.udp(q, UPSTREAM_IP, port=UPSTREAM_PORT, timeout=TIMEOUT, ignore_unexpected=True)
    return r.to_wire()

def _extract_ips(resp: dns.message.Message) -> list:
    ips = []
    for rrset in resp.answer:
        if rrset.rdtype in (dns.rdatatype.A, dns.rdatatype.AAAA):
            for rdata in rrset:
                ip = getattr(rdata, "address", None)
                if ip:
                    ips.append(ip)
    return ips
