import time
from typing import Dict, Tuple, Any, List, Optional
import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError
from app.config import AWS_REGION, USERS_TABLE, DNS_TABLE, CACHE_TTL
from app.models import Rules
from app.dns_utils import _normalize_fqdn

_boto_cfg = BotoConfig(retries={"max_attempts": 3})
_dynamo = boto3.client("dynamodb", region_name=AWS_REGION, config=_boto_cfg)
_rules_cache: Dict[str, Tuple[float, Rules]] = {}

def _parse_rule_list_with_star(lst: List[Dict]) -> Tuple[set, List[str], bool]:
    exact, suffix, all_flag = set(), [], False
    for item in lst or []:
        s = (item.get("S") or "").strip().lower()
        if not s:
            continue
        if s == "*":
            all_flag = True
            continue
        if s.startswith("*."):
            suffix.append(_normalize_fqdn(s[2:]))
        else:
            exact.add(_normalize_fqdn(s))
    return exact, suffix, all_flag

def _parse_ip_list(lst: List[Dict]) -> set:
    out = set()
    for item in lst or []:
        s = (item.get("S") or "").strip()
        if s:
            out.add(s)
    return out

def _parse_redirects_with_star(m: Dict) -> Tuple[Dict[str, str], Optional[str]]:
    exact: Dict[str, str] = {}
    redirect_all = None
    if not isinstance(m, dict):
        return exact, redirect_all
    for k, v in m.items():
        target = (v.get("S") or "").strip().lower()
        if not target:
            continue
        if k == "*":
            redirect_all = target
        else:
            exact[_normalize_fqdn(k)] = target
    return exact, redirect_all

def _cache_get(key: str) -> Optional[Rules]:
    now = time.time()
    tup = _rules_cache.get(key)
    if not tup:
        return None
    ts, rules = tup
    if now - ts > CACHE_TTL:
        return None
    return rules

def _cache_set(key: str, rules: Rules):
    _rules_cache[key] = (time.time(), rules)

def _fetch_user_active(userid: str) -> bool:
    try:
        resp = _dynamo.get_item(
            TableName=USERS_TABLE,
            Key={"userid": {"S": userid}},
            ConsistentRead=False,
        )
    except ClientError as e:
        return False
    item = resp.get("Item")
    if not item:
        return False
    status = item.get("status", {}).get("BOOL")
    return bool(status)

def _fetch_rules_raw(userid: str) -> Dict:
    try:
        resp = _dynamo.get_item(
            TableName=DNS_TABLE,
            Key={"userid": {"S": userid}},
            ConsistentRead=False,
        )
    except ClientError as e:
        return {}
    return resp.get("Item") or {}

def _extract_rules_struct(raw: Dict) -> Tuple[Rules, bool]:
    r = Rules()
    rules_map = raw.get("rules", {}).get("M", {}) if raw else {}
    allowlist = rules_map.get("allowlist", {}).get("L", [])
    blocklist = rules_map.get("blocklist", {}).get("L", [])
    redirects = rules_map.get("redirects", {}).get("M", {})
    blockip   = rules_map.get("blockip", {}).get("L", [])
    kids_flag = rules_map.get("kids", {}).get("BOOL", False)
    a_ex, a_suf, a_all = _parse_rule_list_with_star(allowlist)
    b_ex, b_suf, b_all = _parse_rule_list_with_star(blocklist)
    red_exact, red_all = _parse_redirects_with_star(redirects)
    bip = _parse_ip_list(blockip)
    r.allow_exact, r.allow_suffix, r.allow_all = a_ex, a_suf, a_all
    r.block_exact, r.block_suffix, r.block_all = b_ex, b_suf, b_all
    r.redirects, r.redirect_all_target = red_exact, red_all
    r.block_ips = bip
    return r, bool(kids_flag)

def _load_rules_for(userid: str) -> Rules:
    r_cached = _cache_get(userid)
    if r_cached:
        return r_cached
    raw_all = _fetch_rules_raw("all")
    raw_user = _fetch_rules_raw(userid)
    R_all, _ = _extract_rules_struct(raw_all)
    R_user, user_kids_flag = _extract_rules_struct(raw_user)
    if user_kids_flag:
        raw_kids = _fetch_rules_raw("kids")
        R_kids, _ = _extract_rules_struct(raw_kids)
    else:
        R_kids = Rules()
    merged = Rules()
    merged.allow_exact = R_all.allow_exact | R_kids.allow_exact | R_user.allow_exact
    merged.allow_suffix = list(set(R_all.allow_suffix) | set(R_kids.allow_suffix) | set(R_user.allow_suffix))
    merged.allow_all = R_all.allow_all or R_kids.allow_all or R_user.allow_all
    merged.block_exact = R_all.block_exact | R_kids.block_exact | R_user.block_exact
    merged.block_suffix = list(set(R_all.block_suffix) | set(R_kids.block_suffix) | set(R_user.block_suffix))
    merged.block_all = R_all.block_all or R_kids.block_all or R_user.block_all
    merged.redirects = {**R_all.redirects, **R_kids.redirects, **R_user.redirects}
    merged.redirect_all_target = R_user.redirect_all_target or R_kids.redirect_all_target or R_all.redirect_all_target
    merged.block_ips = set(R_all.block_ips) | set(R_kids.block_ips) | set(R_user.block_ips)
    _cache_set(userid, merged)
    return merged

def _invalidate(userid: str):
    if userid in _rules_cache:
        del _rules_cache[userid]
