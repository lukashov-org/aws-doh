import os

AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
USERS_TABLE = os.getenv("USERS_TABLE", "doh-users")
DNS_TABLE = os.getenv("DNS_TABLE", "doh-dns")
UPSTREAM_IP = os.getenv("UPSTREAM_IP", "8.8.8.8")
UPSTREAM_PORT = int(os.getenv("UPSTREAM_PORT", "53"))
UPSTREAM_PROTO = os.getenv("UPSTREAM_PROTO", "udp")
TIMEOUT = float(os.getenv("DNS_TIMEOUT", "3.0"))
CACHE_TTL = int(os.getenv("CACHE_TTL_SECONDS", "3600"))
CONTENT_TYPE = "application/dns-message"
S3_BUCKET = os.getenv("S3_BUCKET", "doh-dns-bucket")
ANALYTICS_FLUSH_SECONDS = int(os.getenv("ANALYTICS_FLUSH_SECONDS", "300"))
ANALYTICS_MAX_RECORDS = int(os.getenv("ANALYTICS_MAX_RECORDS", "100000"))
ANALYTICS_TMP_DIR = os.getenv("ANALYTICS_TMP_DIR", "/tmp")
LOG_LEVEL = os.getenv("LOG_LEVEL", "DEBUG").upper()
DISABLE_ACCESS_LOG = os.getenv("DISABLE_ACCESS_LOG", "true").lower() == "true"
