# CubePath Python SDK

Official Python SDK for the [CubePath Cloud API](https://api.cubepath.com).

## Installation

```bash
pip install cubepath-sdk
```

The package is published on PyPI as `cubepath-sdk` and imported as `cubepath`.

## Quick Start

```python
import cubepath

client = cubepath.CubePathClient(api_token="your-api-token")

# List projects
projects = client.projects.list()
for p in projects:
    print(p.project.name)

# Create a VPS
from cubepath.models import CreateVPSRequest

req = CreateVPSRequest(
    name="my-vps",
    plan_name="gp.nano",
    template_name="debian-12",
    location_name="us-mia-1",
    ssh_key_ids=[12],
)
task = client.vps.create(project_id="proj-123", req=req)
print(f"Task: {task.task_id}")
```

## Services

| Service | Access | Description |
|---------|--------|-------------|
| Projects | `client.projects` | Manage projects |
| SSH Keys | `client.ssh_keys` | Manage SSH keys |
| VPS | `client.vps` | Virtual private servers |
| VPS Backups | `client.vps.backups()` | VPS backup management |
| VPS ISOs | `client.vps.isos()` | ISO mount/unmount |
| Availability Groups | `client.vps.availability_groups()` | Spread groups of VPS |
| Spot | `client.spot`, `client.vps.spot(id)` | Spot instances: interruption notices and history, capacity, webhook rules |
| Baremetal | `client.baremetal` | Bare metal servers |
| Networks | `client.networks` | Private networks, routes, BGP peers |
| Floating IPs | `client.floating_ips` | Floating IP addresses |
| Firewall | `client.firewall` | Firewall groups & rules |
| DNS | `client.dns` | DNS zones & records |
| Load Balancer | `client.load_balancer` | Load balancers, listeners, targets |
| CDN | `client.cdn` | CDN zones, origins, rules, WAF, cache purge, signed URLs, metrics |
| Object Storage | `client.object_storage` | S3 compatible buckets, access keys, replication, usage |
| Kubernetes | `client.kubernetes` | K8s clusters, node pools, addons, metrics |
| Managed Databases | `client.managed_databases` | Managed MySQL, PostgreSQL, Valkey, ClickHouse and Apache Kafka |
| Pricing | `client.pricing` | Pricing information |
| DDoS | `client.ddos` | DDoS attack reports |
| DDoS Mitigation | `client.ddos_mitigation` | Premium protection profiles, filters, firewall rules, traffic capture |
| Cloud Alerts | `client.alerts` | Alerts on a signal of a resource and notification channels |
| Transcoder | `client.transcoder` | Video transcoding jobs |

### Regenerating a kubeconfig

```python
regen = client.kubernetes.regenerate_kubeconfig("cluster-uuid")
cluster = client.kubernetes.wait_kubeconfig_regenerated("cluster-uuid", regen.base_generation)
kubeconfig = client.kubernetes.get_kubeconfig("cluster-uuid")
```

**Warning:** this issues a new client certificate and revokes the previous one within seconds. Every tool
using the old kubeconfig stops working and a security email is sent; download the new file afterwards.

The request is accepted (202) and runs in the background. Poll `client.kubernetes.get(uuid).credential`:
it is done when `regenerating` is false and `generation` is greater than `regen.base_generation`, and it
failed when `regenerating` is false and `generation` equals `regen.base_generation`
(`wait_kubeconfig_regenerated` applies this rule). The call is never retried; a 429 (10-minute cooldown)
raises `APIError` with `retry_after` in seconds.

## Configuration

```python
client = cubepath.CubePathClient(
    api_token="your-api-token",
    base_url="https://api.cubepath.com",   # default
    timeout=30.0,                           # seconds
    max_retries=3,                          # retry on 429/5xx
    retry_wait_min=1.0,                     # min backoff seconds
    retry_wait_max=30.0,                    # max backoff seconds
    rate_limit_interval=0.1,                # 10 req/s
)
```

## Context Manager

```python
with cubepath.CubePathClient(api_token="tok") as client:
    zones = client.dns.list_zones()
```

## Error Handling

```python
from cubepath import APIError, is_not_found

try:
    project = client.projects.get("nonexistent")
except APIError as e:
    if e.is_not_found():
        print("Project not found")
    elif e.is_rate_limited():
        print("Rate limited, try again later")
    else:
        print(f"API error: {e}")
```

### Tokens limited to projects

An API token can be limited to some projects of the organization (a project collaborator's token always is). With such a token:

- `is_not_found` also means "outside the projects of the token": a resource of another project gets the same 404 as one that does not exist. `vps.get` and `projects.get` look the resource up in `GET /projects/` and raise a 404 `APIError` when it is not there.
- A route of the organization (floating IPs, alert channels, creating or deleting projects...) answers 403: use `is_forbidden(err)` or `err.is_forbidden()`.
- A call that creates a resource needs an explicit project id. Without one the API does not pick a "default project": it answers 400 `project.id_required`.
- `client.limited` is True once any answer carried the `X-CubePath-Limited: projects` header (success or error). It stays True for the life of the client, and it is False before the first answer.
- `client.account.me()` (token scope `account:read`) returns `project_access`: `mode` (`all` or `selected`), the `projects` the token reaches (`id`, `name`, `role`) and `token_limited`.

```python
try:
    client.vps.get(vps_id)
except APIError as e:
    if e.is_not_found() and client.limited:
        ...  # not found, or outside the projects of this token: do not treat it as "already deleted"
```

## GraphQL

Reads of statistics are served by `POST /graphql`, with the same HTTP client, API token, rate limit and retries as the
REST calls. Methods, parameters and return values are the ones of the REST routes they replace: the SDK builds the
query, sends it and gives the answer back in the shape REST had (snake_case keys, REST timestamps and units).

Served through GraphQL: `client.cdn` `get_metrics` and every `get_metrics_*`, `security_analytics`, `security_timeline`;
`client.ddos_mitigation` `capture_traffic` and `get_traffic_stats`; `client.object_storage` `get_usage` and
`list_event_deliveries`; `client.kubernetes` `get_metrics` and `get_node_metrics`; `client.managed_databases` `get_metrics`. Anything else (and your own queries)
goes through `client.graphql(query, variables)`.

Every request, REST or GraphQL, carries `X-CubePath-Client: cubepath-python-sdk/<version>` and the SDK user agent.

A GraphQL error is raised as an `APIError` whose status follows `extensions.code`: `UNAUTHENTICATED` 401, `FORBIDDEN`
403, `NOT_FOUND` 404, `BAD_USER_INPUT` and `QUERY_TOO_COMPLEX` 400, `RATE_LIMITED` 429 (`retry_after` in seconds),
`METRICS_UNAVAILABLE` 503, `INTERNAL_ERROR` 500. A `RATE_LIMITED` answer is retried after `retryAfterMs`, like a 429,
up to `max_retries` when the wait is 30 s or less. There is no fallback to the REST route.

What the answers do not have, because GraphQL does not carry it:

- `get_metrics`: no `domain` and no `from`/`to` (the summary keeps them; its `previous` and `delta` are `None`, as REST
  answered without `compare`, which the SDK does not send). `metric_type` is one of summary, requests,
  bandwidth, cache, status-codes, status-series, top-urls, top-countries, top-asn, top-user-agents, top-ja4, top-ips,
  top-referers, top-cached-urls, top-uncached-urls, blocked, latency, latency-timeseries, origin, origin-servers,
  origin-timeseries, pops, file-extensions, waf and waf/events (`min_score` and `limit` filter the events; `client_ip` is
  `None` without `cdn_visitors:view`); another one is a 404 `APIError`.
- `get_metrics("...", "origin-servers")`: `origin_uuid`, `origin_name`, `enabled`, `is_backup`, `priority`, `weight`
  and `health_*` are `None` (REST joined them from the origins of the zone).
- `security_analytics`: `domain` is `""` and `retention_days` is `0` (REST: 30). `visitor_data_visible` is `True` by
  `ip`, `user_agent` and `ja4`, which the server refuses without `cdn_visitors:view` (a 403, as REST did), and `False`
  by the other dimensions whatever the permission. An unknown `rule_uuid` is no longer a 404, it matches nothing. The
  `label` of each row is the REST one, named by the server in the same request (`displayLabel`): by rule the name of
  the rule of the zone or of the platform protection, and the key when the rule has none (a rule deleted since,
  `allow_methods`, `waf`); by reason the readable name of four reasons; the key or the ASN organization otherwise. By
  rule it can be a name written by a member of the organization.
- `capture_traffic`: `limit` above 20000 is refused by the server.
- `list_event_deliveries`: `bucket_name` comes from one more GraphQL read.
- `kubernetes.get_node_metrics`: `cpu_m` is the usage ratio of GraphQL times the allocatable millicores. It reads every
  node of the cluster in one request (the schema has no way to ask for one node): with more than 8 nodes, 3h to 30d is a
  400 `QUERY_TOO_COMPLEX` and 1h still answers; with more than 22 nodes every range is refused. A failed or suspended
  server of another node does not fail it.
- `managed_databases.get_metrics`: `time_range` is one of 1h, 3h, 6h, 12h, 24h, 3d, 7d or 30d (REST took any `<n>h` or
  `<n>d`; another value raises a 400 without a request); an unknown metric name is a 400 from the server; with the metrics
  store down it is a 503 where REST answered empty series; the result has `step`.
- Same values, another form: `get_metrics` requests, bandwidth and status-series carry `period_minutes`, which the REST
  answer no longer has; a whole number can be an `int` where REST gave a `float` (`0` for `0.0`); an unknown event
  destination of `list_event_deliveries` is a 404 `Resource not found.` (REST: `Event destination not found`).

## Requirements

- Python >= 3.10
- httpx >= 0.27

## Examples

### Deploy a Baremetal Server

```python
from cubepath.models import CreateBaremetalRequest

req = CreateBaremetalRequest(
    model_name="c1.metal.plus",
    location_name="us-mia-1",
    hostname="db-server",
    password="SecurePass123!",
    os_name="debian-12",
    ssh_key_ids=[12],
)
task = client.baremetal.deploy(project_id="proj-123", req=req)
```

Each model of `client.baremetal.list_models()` (and `client.pricing`) carries `prices`, a list of `BaremetalPeriodPrice`
(`period`, `months`, `price` for the whole period, `setup_fee`, `monthly_equivalent`, `discount_percent`); a period is sold
only if it is listed. `discount_value` and `discount_type` are deprecated (always `0.0` / `"fixed"`).

Pay several months up front with `billing_period` (`monthly` default, `quarterly`, `semiannually`, `yearly`), and pay by
bank transfer with `payment_method="bank_transfer"` (default `card`). A bank transfer charges nothing: the answer has
`status == "awaiting_payment"`, the unpaid invoice (`invoice_number`, `due_date`, `total`, `currency`), `bank_info` and the
price breakdown (`period_price`, `setup_fee`, `monthly_price`, ...). The call sends an `Idempotency-Key` header, the one you
pass as `idempotency_key` or a random UUID; retrying with the same key returns the same order.

```python
req = CreateBaremetalRequest(
    model_name="c1.metal.plus",
    location_name="us-mia-1",
    hostname="db-server",
    password="SecurePass123!",
    os_name="debian-12",
    billing_period="quarterly",
    payment_method="bank_transfer",
)
order = client.baremetal.deploy("proj-123", req, idempotency_key="order-2026-12-14-a")
print(order.status, order.invoice_number, order.due_date, order.total, order.bank_info)
```

A server is named by its uuid: `Baremetal.id` is the uuid and `Baremetal.uuid` carries the same value. Every
`client.baremetal` method that takes `baremetal_id`, `client.floating_ips.assign("baremetal", ...)` and the
fields that point at a server inside other objects (route next hop, BGP peer target, load balancer target, alert
`target_id`, when their type is `baremetal`) take the uuid. Anything else, a server number included, raises
`ValueError("baremetal reference must be a uuid ...")` before a request is sent.

**Breaking change (unreleased):** the API no longer knows server numbers. Code that passed a number, or that read
`bm.id` as a number, has to use the uuid (shown in the dashboard and returned in `bm.id`).

```python
bm = client.baremetal.get("3f2a8c10-1b2c-4d3e-8f90-a1b2c3d4e5f6")
client.baremetal.power(bm.id, "restart")
```

### Create a Load Balancer

```python
from cubepath.models import CreateLoadBalancerRequest, CreateListenerRequest

lb = client.load_balancer.create(CreateLoadBalancerRequest(
    name="web-lb",
    plan_name="lb.small",
    location_name="us-mia-1",
))

client.load_balancer.create_listener(lb.uuid, CreateListenerRequest(
    name="http",
    protocol="http",
    source_port=80,
    target_port=8080,
    algorithm="round_robin",
))
```

### Create a CDN Zone

```python
from cubepath.models import CreateCDNZoneRequest, CreateCDNOriginRequest

zone = client.cdn.create_zone(CreateCDNZoneRequest(
    name="my-site",
    plan_name="cdn.starter",
    custom_domain="cdn.example.com",
))

client.cdn.create_origin(zone.uuid, CreateCDNOriginRequest(
    name="primary-origin",
    address="origin.example.com",
    port=443,
    protocol="https",
    weight=100,
    priority=1,
    health_check_path="/health",
))

# HTTP health check: GET /healthz every 15 s, down after 2 failures unless it answers 200 or 204.
# Omitted fields keep the API defaults (tcp, GET, "2xx 3xx", 10 s, 3). health_status "unknown"
# means no data yet, or "not checked" when no origin of the zone has its check on; origin.health_detail and origin.health_changed_at say why and since when.
client.cdn.create_origin(zone.uuid, CreateCDNOriginRequest(
    name="api",
    address="api.example.com",
    weight=100,
    priority=1,
    health_check_enabled=True,
    health_check_type="http",
    health_check_path="/healthz",
    health_check_expected_status="200 204",
    health_check_interval=15,
    health_check_threshold=2,
))
```

### CDN cache limits, bot protection and security

```python
from cubepath.models import (
    CDNBotProtectionUpdate,
    CDNMetricsParams,
    CDNSecurityAnalyticsParams,
    CDNSecurityUpdate,
    CreateCDNRuleRequest,
    UpdateCDNZoneRequest,
)

# Cache limits are set by the CubePath team and are read only for you (None means no limit).
# The zone detail carries them in zone.cache_limits; get_cache_limits adds how much you use.
limits = client.cdn.get_cache_limits(zone.uuid)
print(limits.max_object_bytes, limits.cache_rules.used, limits.cache_rules.max, limits.purge.used_last_hour)

# Bot protection (off, log, challenge, block) and security level (off, low, medium, high).
# zone.bot_protection.available and zone.security.available say whether the platform lets you use them.
zone = client.cdn.update_zone(zone.uuid, UpdateCDNZoneRequest(
    bot_protection=CDNBotProtectionUpdate(mode="challenge", ai_crawlers="block"),
    security=CDNSecurityUpdate(level="medium"),
))

# Firewall rules take an action: block (default), challenge or allow (not for firewall_ua).
# A bypass rule can skip "bot_protection" and "reputation". Rate limits count "by" ip, ip_path, net, asn,
# country, ja4, header, cookie or query, and match_conditions accept {"ja4": ["t13d1516h2_8daaf6152771_02713d6af862"]}.
client.cdn.create_waf_rule(zone.uuid, CreateCDNRuleRequest(
    name="challenge-hosting",
    rule_type="firewall_asn",
    priority=10,
    action_config={"action": "challenge", "block_asns": [14061]},
))

# Security events ranked by reason, rule, ip, asn, country, path, user_agent, pop or ja4
top = client.cdn.security_analytics(zone.uuid, "reason", CDNSecurityAnalyticsParams(minutes=1440, action="monitored"))
timeline = client.cdn.security_timeline(zone.uuid)
ja4 = client.cdn.get_metrics_top_ja4(zone.uuid, CDNMetricsParams(minutes=60, limit=10))
```

### Object Storage

Buckets and keys are created asynchronously: poll until `status` is `active`. Use any S3
client (boto3, rclone, aws cli) with the key against the tier `endpoint`.

```python
from cubepath.models import (
    CreateCDNOriginRequest,
    CreateObjectStorageAccessKeyRequest,
    CreateObjectStorageBucketRequest,
    UpdateObjectStorageAccessKeyRequest,
    UpdateObjectStorageBucketRequest,
)

tiers = client.object_storage.list_tiers()

bucket = client.object_storage.create_bucket(CreateObjectStorageBucketRequest(
    name="my-backups",
    tier="infrequent_access",
    project_id=12,
))
detail = client.object_storage.get_bucket(bucket.uuid)  # connection info, month usage, CDN origin
client.object_storage.update_bucket(bucket.uuid, UpdateObjectStorageBucketRequest(versioning="enabled"))

# The secret is only returned here
key = client.object_storage.create_key(CreateObjectStorageAccessKeyRequest(
    name="backups",
    tier="infrequent_access",
    permission="read_write",
    bucket_uuids=[bucket.uuid],  # omit for every bucket of the project
))
print(key.access_key_id, key.secret_access_key, key.endpoint, key.region)

# Edit it later: the access key id and the secret stay, only the fields you set change
client.object_storage.update_key(key.uuid, UpdateObjectStorageAccessKeyRequest(
    permission="read_only",
    bypass_governance=False,  # needed when a bypass key becomes read_only
    all_buckets=True,  # or bucket_uuids=[...]; omit both to keep the buckets
))

usage = client.object_storage.get_usage(period="2026-09")

# Charts of one bucket (GraphQL): stored size and objects, traffic and responses per step
# over H1, H3, H6, H12, H24 (default), D3, D7 or D30
metrics = client.object_storage.get_bucket_metrics(bucket.uuid, "D7")

# Buckets are private: serve one publicly through a CDN zone
client.cdn.create_origin(zone.uuid, CreateCDNOriginRequest(
    name="my-bucket", weight=100, priority=1, object_storage_bucket_uuid=bucket.uuid,
))

client.object_storage.delete_key(key.uuid)
client.object_storage.delete_bucket(bucket.uuid, force=True)  # force purges the content first
```

#### Object Lock

Object Lock (WORM) keeps object versions from being deleted or overwritten until their
retention date. It can only be enabled when the bucket is created, never later; the bucket
always keeps versioning enabled and is created with deletion protection on.

- `governance`: keys created with `bypass_governance` can still delete a version early (sending
  `x-amz-bypass-governance-retention: true`).
- `compliance`: nobody can delete a version or shorten its retention before the date, CubePath
  included. Only organizations that support enabled for it can use it.

```python
from cubepath.models import ObjectStorageLockRetention, SetObjectStorageObjectLockRequest

vault = client.object_storage.create_bucket(CreateObjectStorageBucketRequest(
    name="veeam-repo",
    tier="infrequent_access",
    object_lock=True,  # implies versioning
    object_lock_default=ObjectStorageLockRetention(mode="governance", days=30),  # or years=
    accept_object_lock_terms=True,
))
print(vault.object_lock.enabled)

# Change the default retention (a compliance rule can only be kept or lengthened).
# accept_object_lock_terms is needed when the rule turns compliance on or gets longer.
client.object_storage.set_bucket_object_lock(vault.uuid, SetObjectStorageObjectLockRequest(
    default_retention=ObjectStorageLockRetention(mode="governance", years=1),
    accept_object_lock_terms=True,
))
client.object_storage.set_bucket_object_lock(vault.uuid, SetObjectStorageObjectLockRequest())  # remove it

# A key that may delete governance versions early (read_write only)
client.object_storage.create_key(CreateObjectStorageAccessKeyRequest(
    name="veeam", tier="infrequent_access", permission="read_write", bypass_governance=True,
))

# Delete: disable protection first. bypass_governance (with force) also purges governance
# versions. Versions under compliance or a legal hold are kept: the bucket stays with
# locked_content_kept set and keeps being billed until their retention ends.
client.object_storage.delete_bucket(vault.uuid, force=True, bypass_governance=True)
```

#### Replication

Replication copies every new object version of a source bucket to one destination, object by
object and asynchronously: another CubePath bucket of the same tier, or an external S3 compatible
bucket (AWS S3, Wasabi or another provider with versioning) over HTTPS on port 443 only.

- Versioning must be enabled on the source (and on a CubePath destination) and cannot be suspended
  while the bucket replicates. Buckets with Object Lock cannot be sources; a destination with
  Object Lock is fine.
- A CubePath destination lives on the same storage cluster as the source: it protects against
  mistakes, not against the loss of the site, so it is not disaster recovery. For an off site copy
  use an external destination.
- Replication to an external destination is billed as egress of the source bucket (the initial copy
  of existing objects included) and shares the organization's free egress. A CubePath destination
  has no egress cost; the replicas are billed as storage of the destination bucket.
- One destination per source bucket. A bucket cannot be a source and a destination at once.
- To replicate into a bucket of another organization, its owner creates a one use grant and hands
  you the token.

```python
from cubepath.models import (
    CreateObjectStorageReplicationGrantRequest,
    CreateObjectStorageReplicationRequest,
    ObjectStorageReplicationDestinationRequest,
    UpdateObjectStorageReplicationRequest,
)

# To a CubePath bucket (grant_token only for a bucket of another organization)
repl = client.object_storage.create_replication(CreateObjectStorageReplicationRequest(
    source_bucket_uuid=bucket.uuid,
    destination=ObjectStorageReplicationDestinationRequest.cubepath(dest_bucket_uuid),
    prefix="img/",           # or tags=[ObjectStorageReplicationTag(key="backup", value="yes")]
    existing_objects=True,   # also copy what the bucket already holds
))

# To an external provider: the secret is never returned
client.object_storage.create_replication(CreateObjectStorageReplicationRequest(
    source_bucket_uuid=other_bucket.uuid,
    destination=ObjectStorageReplicationDestinationRequest.external(
        provider="aws", endpoint="s3.eu-west-1.amazonaws.com", region="eu-west-1",
        bucket="acme-backup", access_key_id=os.environ["AWS_KEY"], secret_access_key=os.environ["AWS_SECRET"],
    ),
))

detail = client.object_storage.get_replication(repl.uuid)  # status, health, backfill, metrics
client.object_storage.list_replications(direction="outgoing")  # or "incoming", "all"
client.object_storage.update_replication(repl.uuid, UpdateObjectStorageReplicationRequest(enabled=False))  # pause
client.object_storage.update_replication(repl.uuid, UpdateObjectStorageReplicationRequest(clear_prefix=True))
client.object_storage.resync_replication(repl.uuid, older_than_days=7)  # send existing objects again
client.object_storage.delete_replication(repl.uuid)  # replicated data stays in the destination

# Owner of the destination bucket, in the other organization
grant = client.object_storage.create_replication_grant(
    dest_bucket_uuid, CreateObjectStorageReplicationGrantRequest(note="for Acme", expires_in_days=7)
)
print(grant.token)  # shown only once
client.object_storage.list_replication_grants(dest_bucket_uuid)
client.object_storage.delete_replication_grant(grant.uuid)  # revoke while unused
client.object_storage.revoke_replication(incoming_replication_uuid)  # stop an incoming replication
```

#### Encryption at rest

Every bucket stores its objects encrypted with AES-256 (SSE-S3), at no charge; there is nothing
to configure and it cannot be turned off. `encryption` on a bucket is `None` until the bucket
default is applied, then `algorithm` is `AES256` and `scope` is `all_objects`, or `new_objects`
while objects uploaded before the default may still be stored unencrypted (they are re-encrypted
in the background). SSE-KMS is not available; SSE-C (your own key in each request) works through
any S3 client.

```python
for b in client.object_storage.list_buckets():
    print(b.name, b.encryption.scope if b.encryption else "not applied yet")
```

#### Event Notifications

Send bucket events (`object.created`, `object.removed`, `object.tagging`) to a signed webhook
or to a Cloud Alerts channel. A destination belongs to the organization; a rule on a bucket picks
the events, an optional key prefix and suffix, and the destination. The signing secret is only
returned by `create_event_destination` and `rotate_event_destination_secret`: store it then.
After a rotation the previous secret keeps signing for 24 hours.

```python
from cubepath.models import CreateObjectStorageEventDestinationRequest, CreateObjectStorageEventRuleRequest

created = client.object_storage.create_event_destination(
    CreateObjectStorageEventDestinationRequest(
        name="uploads-hook", type="webhook", url="https://example.com/hooks/storage"
    )  # or type="notificator", notificator_id=channel_id
)
secret = created.signing_secret  # whsec_..., shown only now

rule = client.object_storage.create_event_rule(
    bucket.uuid,
    CreateObjectStorageEventRuleRequest(
        name="new-uploads", destination_uuid=created.destination.uuid, events=["object.created"], prefix="incoming/"
    ),
)  # rule.status is "pending" until applied, then "active"

client.object_storage.test_event_destination(created.destination.uuid)  # sends a cubepath.ping
page = client.object_storage.list_event_deliveries(created.destination.uuid, status="failed", limit=20)
# Older page: before=page.next_before (unix milliseconds) while it is not None.

# Manage them: pause a rule, rotate the secret, delete (a destination only once it has no rules)
from cubepath.models import UpdateObjectStorageEventRuleRequest

rules = client.object_storage.list_event_rules(bucket.uuid)
client.object_storage.update_event_rule(bucket.uuid, rule.uuid, UpdateObjectStorageEventRuleRequest(enabled=False))
new_secret = client.object_storage.rotate_event_destination_secret(created.destination.uuid).signing_secret
client.object_storage.delete_event_rule(bucket.uuid, rule.uuid)
destinations = client.object_storage.list_event_destinations()
client.object_storage.delete_event_destination(created.destination.uuid)
```

Verify every webhook delivery before trusting it, against the raw body. `CubePath-Signature`
holds one or more `v1=<hex>` values (`v1=<new>, v1=<previous>` for 24 hours after a rotation), each the HMAC-SHA256 of `CubePath-Timestamp + "." + body`;
`verify_storage_event_signature` compares them in constant time and rejects timestamps more than
5 minutes away:

```python
from cubepath import StorageEventSignatureError, verify_storage_event_signature

@app.post("/hooks/storage")
def storage_hook():
    try:
        verify_storage_event_signature(
            secret,
            request.headers.get("CubePath-Timestamp", ""),
            request.get_data(),
            request.headers.get("CubePath-Signature", ""),
        )
    except StorageEventSignatureError:
        return "", 401
    # Deliveries are at least once: deduplicate by the CubePath-Event-Id header.
    return "", 204
```

#### Presigned URLs

This SDK talks to the CubePath API, not to S3. To share one object for a while, sign a
presigned GET URL with the official S3 SDK and one of your access keys: endpoint
`https://eu.cubestorage.io`, region `eu`, path style, SigV4. A URL lasts at most 24 hours
(86400 seconds), the file is always downloaded as an attachment (do not set
`ResponseContentDisposition` or any other `response-*` override: they are refused) and every
download counts as egress of the bucket. Deleting the access key that signed a URL cuts it
before it expires. From a terminal, `cubecli s3 presign <bucket>/<key> --expires 6h` does the
same.

```python
import boto3
from botocore.config import Config

s3 = boto3.client(
    "s3",
    endpoint_url="https://eu.cubestorage.io",
    region_name="eu",
    aws_access_key_id=key.access_key_id,
    aws_secret_access_key=key.secret_access_key,
    config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
)
url = s3.generate_presigned_url(
    "get_object", Params={"Bucket": "my-backups", "Key": "reports/2026-09.pdf"}, ExpiresIn=86400
)
```

Lifecycle rules delete objects in the background, permanently. `put_bucket_lifecycle` replaces every
rule and is applied asynchronously (seconds, up to about 12 minutes after a previous change of the same
bucket); objects go within 48 hours of their due date. In a versioned bucket an expiration only adds
a delete marker: add a `noncurrent_version_expiration` rule to free space.

```python
change = client.object_storage.put_bucket_lifecycle(bucket.uuid, [
    {"id": "logs-30d", "enabled": True, "filter": {"prefix": "logs/"}, "expiration": {"days": 30}},
    {"id": "old-versions", "enabled": True, "noncurrent_version_expiration": {"noncurrent_days": 30}},
])
lifecycle = client.object_storage.get_bucket_lifecycle(bucket.uuid)  # lifecycle.applied once done
client.object_storage.delete_bucket_lifecycle(bucket.uuid)
```

### Spot instances

A server on a `gp.*.spot` plan (`plan.spot` is true) costs less and can be deleted with notice when the
host needs its memory back. `vps.spot` is `None` for any other server; on a spot one it holds the open
notice, if any, and `interruption_risk` (`normal` or `elevated`). During a notice the server cannot be
resized, reinstalled, backed up or snapshotted (HTTP 409); it is deleted at `action_at`.

```python
spot = client.vps.spot(vps_id)
if spot.interruption:
    print("deleted at", spot.interruption.action_at)  # ISO 8601 UTC; powered off at hard_stop_at at the latest

page = client.spot.list_interruptions(state="completed", limit=20)  # older: before=page.next_before
cap = client.spot.capacity(location="us-mia-1")  # availability and 30-day interruption band per plan
```

Get the notice pushed to a webhook: reuse a destination of `client.object_storage`
(`create_event_destination`) and subscribe it with a rule. The events are `vps.spot.interruption_notice`,
`vps.spot.interrupted`, `vps.spot.interruption_risk` and `vps.spot.interruption_cancelled`. The
signature is the same as for Object Storage events.

```python
from cubepath import StorageEventSignatureError, verify_storage_event_signature
from cubepath.models import SPOT_EVENT_INTERRUPTION_NOTICE, CreateSpotEventRuleRequest, SpotEvent, UpdateSpotEventRuleRequest

rule = client.spot.create_event_rule(
    CreateSpotEventRuleRequest(name="failover", destination_uuid=destination_uuid, events=[SPOT_EVENT_INTERRUPTION_NOTICE])
)
rules = client.spot.list_event_rules()
client.spot.update_event_rule(rule.uuid, UpdateSpotEventRuleRequest(enabled=False))
client.spot.delete_event_rule(rule.uuid)

@app.post("/hooks/spot")
def spot_hook():
    try:
        verify_storage_event_signature(
            secret,
            request.headers.get("CubePath-Timestamp", ""),
            request.get_data(),
            request.headers.get("CubePath-Signature", ""),
        )
    except StorageEventSignatureError:
        return "", 401
    event = SpotEvent.from_dict(request.get_json())
    if event.type == SPOT_EVENT_INTERRUPTION_NOTICE:
        drain(event.vps_id, deadline=event.interruption.action_at)  # your code
    return "", 204  # deliveries are at least once: deduplicate by event.id
```

### Managed Databases

Databases are created asynchronously: poll `get()` until `status` is `active`. The plan
decides the location and the per-node size; the price is per node.

```python
import time

from cubepath.models import CreateManagedDatabaseRequest, CreateManagedDatabaseUserRequest

locations = client.managed_databases.list_plans(engine="postgresql")
plan = locations[0].plans[0]

db = client.managed_databases.create(CreateManagedDatabaseRequest(
    project_id=12,
    name="app-db",
    engine="postgresql",
    version="17.5.0",
    plan_uuid=plan.uuid,
    replicas=2,
))
while client.managed_databases.get(db.uuid).status != "active":
    time.sleep(30)

creds = client.managed_databases.get_credentials(db.uuid)
print(creds.uri)

client.managed_databases.create_database(db.uuid, "app")
user = client.managed_databases.create_user(db.uuid, CreateManagedDatabaseUserRequest(username="app"))
print(user.password)  # only returned here

client.managed_databases.scale(db.uuid, replicas=3)

# Who can connect: typed networks and/or your own Managed Lists of kind ip (at most 10); the firewall applies the union
client.managed_databases.update(db.uuid, UpdateManagedDatabaseRequest(
    allowed_cidrs=["203.0.113.0/24"],
    allowed_cidr_lists=["<list uuid>"],
))
fw = client.managed_databases.get(db.uuid)
print(fw.allowed_cidrs, fw.allowed_cidr_lists, fw.allowed_cidrs_effective)  # typed, list uuids, what is applied
client.managed_databases.update_config(db.uuid, {"max_connections": 200})
client.managed_databases.delete(db.uuid)
```

`list_engines()` tells what each engine offers (versions, node counts, endpoints, features). ClickHouse users
take an `access_level` and a `database_scope` (the other engines refuse `database_scope`), and `get_credentials()` returns every `endpoints` entry and the
`connection_options` of the client. Apache Kafka credentials also give `schema_registry_url`, the https address of its Schema Registry (same user and password, HTTP Basic). Apache Kafka has topics and ACL rules; a new user has access to nothing
until it gets a rule:

```python
from cubepath.models import (
    CreateManagedDatabaseACLRequest,
    CreateManagedDatabaseTopicRequest,
    RestoreManagedDatabaseRequest,
)

md = client.managed_databases
md.create_topic(kafka.uuid, CreateManagedDatabaseTopicRequest(name="orders", partitions=3))
md.create_acl(kafka.uuid, CreateManagedDatabaseACLRequest(
    user_uuid=user.uuid, role="producer_consumer", topic_pattern_type="prefixed", topic_pattern="orders",
))
md.scale(kafka.uuid, replicas=1, confirm_data_redundancy_loss=True)  # from 3 servers to 1
md.backup(kafka.uuid)
copy = md.restore(kafka.uuid, RestoreManagedDatabaseRequest(name="orders-copy", restore_topics=["orders"]))
# once the restore has finished, the new instance carries the gaps of the backup and the final retention of each topic
report = md.get(copy.uuid).restore_report
if report:
    for topic in report.topics:
        print(topic.name, topic.records, topic.retention_ms_final, topic.gaps)
```

### DDoS Mitigation

Profiles, traffic capture and stats need an IP with Premium protection; firewall rules and
prefix lists work on any IP of the organization.

```python
from cubepath.models import CreateDDoSFirewallRuleRequest

ips = client.ddos_mitigation.list_ips()

profile = client.ddos_mitigation.get_profile("203.0.113.5")
req = profile.to_request()  # an update replaces the whole profile
req.country_mode = 2        # whitelist
client.ddos_mitigation.update_profile("203.0.113.5", req)
client.ddos_mitigation.set_profile_countries("203.0.113.5", ["ES", "FR"])

# Per-source UDP limit. udp_validation_level: 0 off, 1 per-source limit that acts only while the
# IP is under a UDP attack (above udp_threshold_pps), 2 strict (also learns the usual sources and
# drops the first packets of unknown ones under attack; needs Always-On mitigation, see
# profile.udp_validation_level_2_allowed). Both levels need udp_threshold_pps > 0.
req = client.ddos_mitigation.get_profile("203.0.113.5").to_request()
req.udp_validation_level = 1
req.udp_src_pps = 500  # 100..65534, not above udp_threshold_pps; 0 = udp_threshold_pps / 4 (min 100)
client.ddos_mitigation.update_profile("203.0.113.5", req)
# udp_src_pps = None (the default) leaves the stored value unchanged.

client.ddos_mitigation.create_firewall_rule(CreateDDoSFirewallRuleRequest(
    network="203.0.113.5", protocol=17, dst_port=0, action=0,  # drop all UDP
))
rules = client.ddos_mitigation.list_firewall_rules("203.0.113.5")
```

### Cloud Alerts

```python
from cubepath.models import AlertActionRequest, CreateAlertRequest, CreateNotificatorRequest

channel = client.alerts.create_notificator(CreateNotificatorRequest(
    name="ops", type="slack", config={"webhook_url": "https://hooks.slack.com/services/..."},
))
# Other channel types take their settings in `config` (the API stores the secret ones encrypted and
# returns them masked): PagerDuty {"routing_key", "region"}, Squadcast / Teams /
# signed_webhook {"webhook_url"}, Telegram {"bot_token", "chat_id"}.
# client.alerts.list_notificator_types() lists the types and their settings;
# client.alerts.rotate_notificator_secret(id) renews the signing secret of a signed_webhook channel.
alert = client.alerts.create(CreateAlertRequest(
    project_id=12,
    name="High CPU",
    target_type="vps",
    target_id="1234",
    metric_type="cpu",
    operator="gt",
    threshold=90,
    actions=[AlertActionRequest(action_type="notify", notificator_id=channel.id)],
))
history = client.alerts.history(alert.id)

# What can be watched: target types, their signals, units and ranges. A state signal (for
# example node_memory_pressure of a Kubernetes cluster) takes no operator or threshold.
catalog = client.alerts.catalog()
```

### Video Transcoder

Output always goes to your own S3 compatible bucket (for example a CubePath Object Storage
bucket and access key).

```python
from cubepath.models import (
    CreateTranscoderJobRequest,
    TranscoderJobInput,
    TranscoderJobOutput,
    TranscoderOutputSpec,
    TranscoderS3Config,
)

job = client.transcoder.create_job(CreateTranscoderJobRequest(
    input=TranscoderJobInput(source="url", url="https://example.com/video.mp4"),
    output=TranscoderJobOutput(s3=TranscoderS3Config(
        bucket="media", path="videos/out/", endpoint="https://eu.cubestorage.io", region="eu",
        access_key="...", secret_key="...",
    )),
    outputs=[TranscoderOutputSpec(type="file", options={"codec": "h264", "height": 720, "container": "mp4"})],
))
while client.transcoder.get_job(job.uuid).status not in ("completed", "failed", "canceled"):
    time.sleep(10)
print(client.transcoder.get_job_outputs(job.uuid).outputs)
```

### DNS Management

```python
from cubepath.models import CreateDNSZoneRequest, CreateDNSRecordRequest

zone = client.dns.create_zone(CreateDNSZoneRequest(domain="example.com"))

client.dns.create_record(zone.uuid, CreateDNSRecordRequest(
    name="@",
    record_type="A",
    content="203.0.113.10",
    ttl=3600,
))
```
