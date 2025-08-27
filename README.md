# aws-doh DoH Proxy

A FastAPI-based DNS-over-HTTPS (DoH) proxy with per-user rules, DynamoDB integration, S3 analytics, and Apple mobileconfig support.

## Features
- DNS-over-HTTPS proxy for Apple devices and others
- Per-user allow/block/redirect rules from DynamoDB
- Kids mode and wildcard support
- Block by IP address
- Analytics aggregation and upload to S3 (Parquet)
- Health checks for AWS and local resources
- Apple mobileconfig template for device configuration

## Installation

1. **Clone the repository**
   ```sh
   git clone <repo-url>
   cd aws-doh
   ```

2. **Install Python requirements**
   ```sh
   pip install -r requirements.txt
   ```

## Running the App

Use `uvicorn` to run the FastAPI app:
```sh
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## API Endpoints
- `/healthz` — Health check for DynamoDB, S3, upstream DNS, and tmp dir
- `/{userid}` — DNS-over-HTTPS GET/POST endpoint
- `/update/{userid}` — Invalidate user rules cache
- `/flush/{userid}` — Flush analytics buffer for user
- `/flush_all` — Flush analytics buffer for all users

## Testing

You can test endpoints using `curl`, Postman, or integration tests. Example:
```sh
curl -X GET "http://localhost:8000/healthz"
```

## DynamoDB Setup

Create two tables in DynamoDB:
- **Users Table**: `doh-users`
  - Partition key: `userid` (String)
  - Attribute: `status` (Boolean)
- **DNS Rules Table**: `doh-dns`
  - Partition key: `userid` (String)
  - Attribute: `rules` (Map)

You can use AWS Console or AWS CLI:
```sh
aws dynamodb create-table --table-name doh-users --attribute-definitions AttributeName=userid,AttributeType=S --key-schema AttributeName=userid,KeyType=HASH --billing-mode PAY_PER_REQUEST
aws dynamodb create-table --table-name doh-dns --attribute-definitions AttributeName=userid,AttributeType=S --key-schema AttributeName=userid,KeyType=HASH --billing-mode PAY_PER_REQUEST
```

## S3 Bucket Setup

Create an S3 bucket for analytics:
```sh
aws s3 mb s3://doh-dns-bucket
```

## Environment Variables

Set these variables as needed (defaults shown):
- `AWS_REGION=us-east-1`
- `USERS_TABLE=doh-users`
- `DNS_TABLE=doh-dns`
- `S3_BUCKET=doh-dns-bucket`
- `UPSTREAM_IP=8.8.8.8`
- `UPSTREAM_PORT=53`
- `UPSTREAM_PROTO=udp`
- `DNS_TIMEOUT=3.0`
- `CACHE_TTL_SECONDS=3600`
- `ANALYTICS_FLUSH_SECONDS=300`
- `ANALYTICS_MAX_RECORDS=100000`
- `ANALYTICS_TMP_DIR=/tmp`
- `LOG_LEVEL=DEBUG`
- `DISABLE_ACCESS_LOG=true`

## Apple Mobileconfig

Use `doh.mobileconfig` as a template. Replace `<userid>` with the actual user ID for each device.

## Project Structure

- `app/` — All source code modules
- `requirements.txt` — Python dependencies
- `doh.mobileconfig` — Apple device config template

## Future Cleanup
You may delete all files except the `app/` folder and `requirements.txt` for production deployments.

