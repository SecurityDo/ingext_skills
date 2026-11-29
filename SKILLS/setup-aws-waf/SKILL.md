---
name: setup-aws-waf
version: 1.0.0
description: >-
  Set up AWS WAF (WAFv2) web ACL traffic log import into Fluency / Ingext in real time. Two paths:
  (A) WAF logs straight to S3: one IngextAWSWAFS3Logging stack creates the aws-waf-logs-* bucket,
  turns on logging with the Authorization and Cookie headers redacted, adds the SQS queue and S3
  notification, and grants read access through a role or an access key, then the "AWS WAF (S3
  notification)" connector (AWSWAFS3); (B) the web ACL already logs to a CloudWatch Logs group: run
  the setup-aws-cloudwatch runbook on that group and install "AWS WAF (CloudWatch Logs)"
  (AWSWAFCloudWatch). Covers choosing the path (a web ACL has one log destination), CloudFront in
  us-east-1, get_account_podrole, add_assumed_role, test_assumed_role, create_connector, importing
  past logs with the "AWS WAF" bucket-listing connector, lake_search on AWSWAF,
  and failure modes. Triggers: "import AWS WAF logs", "send WAF logs to Ingext", "monitor our web
  ACL", "WAF logging to Fluency", "our WAF logs to CloudWatch, can Ingext read them".
---

# Set up AWS WAF log import

AWS WAF writes one JSON record per inspected request: time, web ACL, action (ALLOW / BLOCK / COUNT /
CAPTCHA / CHALLENGE), the terminating and matched rules, client IP and country, URI, query string,
method, headers and labels. Ingext parses the records with `AWSWAF_Adjustments` into the `AWSWAF`
index (schema `AWSWAF`, root `@awswaf`).

The Ingext manual (Integrations → AWS) has no WAF page; this skill is the runbook.

> **You (Claude) cannot run the AWS steps.** The stacks run in the customer's AWS account
> (CloudFormation console or `aws cloudformation`) with their credentials. Your part: collect the
> inputs, fetch the tenant pod role ARN, hand over the exact template and parameters, then — once the
> customer reports the stack outputs — drive the Fluency tools (`add_assumed_role`,
> `test_assumed_role`, `create_connector`, `lake_search`) and verify.

## Choose the path first

A web ACL has **exactly one** logging destination: an S3 bucket, a CloudWatch Logs group, or a
Firehose stream. Ask where it logs today (WAF console → web ACL → *Logging and metrics*, or
`aws wafv2 get-logging-configuration --resource-arn <arn> --region <region>`).

| Today | Use | Why |
|---|---|---|
| Logging off | **A** | Simplest and cheapest: WAF writes gzip JSON lines to S3 every ~5 minutes, no Firehose |
| Logs to an S3 bucket already | **A, manual variant** (queue + read access on the existing bucket) | keep their bucket |
| Logs to a CloudWatch Logs group, and they want to keep it (dashboards, Logs Insights, alarms) | **B** | the CloudWatch group stays the destination; a subscription filter copies to S3 |
| Logs to a CloudWatch Logs group, nobody uses it | **A** | Switching is allowed. Say plainly that the group then **stops receiving** logs |
| Logs to a Firehose stream they own | point us at the stream's bucket (manual variant of A, prefix = the stream's prefix) | |

Turning on path A on a web ACL that logs elsewhere **replaces** that destination. Never set
`WebACLArn` in the stack without the customer confirming this.

## Tools you will use (Fluency side)

| Tool | Purpose |
|---|---|
| `get_account_podrole` | Tenant pod role ARN — the principal the customer role trusts |
| `list_assumed_role` / `add_assumed_role` | Reuse or register the role; the `displayName` is the connector's **AWS Role** |
| `test_assumed_role` | Prove Fluency can assume the role before installing |
| `list_connector_templates` / `list_connectors` / `create_connector` | Pick and install the connector |
| `lake_search_list_index`, `lake_search` | Verify records arrive in `AWSWAF` |

| Template | Path | Public URL |
|---|---|---|
| `IngextAWSWAFS3Logging.yaml` (bundled in `assets/`) | A | https://fluency-cloudformation.s3.us-east-2.amazonaws.com/IngextAWSWAFS3Logging.yaml |
| CloudWatch templates (in **setup-aws-cloudwatch**) | B | see that skill |

---

## Before you start — collect these inputs

- **Web ACL ARN**: `arn:aws:wafv2:<region>:<account>:regional/webacl/<name>/<id>`, or
  `arn:aws:wafv2:us-east-1:<account>:global/webacl/...` for CloudFront. List them with
  `aws wafv2 list-web-acls --scope REGIONAL --region <region>` (or `--scope CLOUDFRONT --region us-east-1`).
- **Region**: the web ACL's region. **A CloudFront web ACL is always us-east-1**, so the stack, bucket
  and queue go in us-east-1 too.
- **Current logging destination** (see the table above).
- **Bucket suffix** (path A): the bucket is `aws-waf-logs-<suffix>` (WAF requires that prefix), globally
  unique, lowercase, e.g. `acme-prod-af-south-1`.
- **Access mode**: role (recommended) or access key. For role mode, whether the account already has an
  Ingext role registered with this tenant (`list_assumed_role`, often `ingextAssumeRole` from
  CloudTrail or CloudWatch); then the stack can extend it instead of creating another.
- **External ID** (optional, role mode). Identical in the stack and in `add_assumed_role`.
- **Several web ACLs?** One stack per web ACL with its own bucket and queue and one connector each, but
  every connector writes `AWSWAF` by default and **two connectors cannot share an index** — give the
  second one its own (e.g. `AWSWAFapi`). Alternatively point several web ACLs at the one bucket
  (manual logging config with the same bucket ARN); one queue and one connector then cover them all.

---

## Path A — WAF logs straight to S3

### A1 — Pod role ARN (you)

Call `get_account_podrole`; its `arn` is `PodRoleARN` (role mode, new role).

### A2 — Deploy the stack (customer)

Deploy `IngextAWSWAFS3Logging.yaml` **in the web ACL's region** (us-east-1 for CloudFront):

| Parameter | Value |
|---|---|
| `WebACLArn` | the web ACL ARN, or **empty** to create bucket + queue only and turn logging on by hand |
| `BucketSuffix` | the suffix → bucket `aws-waf-logs-<suffix>` |
| `RetentionDays` | `30` (default); Fluency keeps its own copy |
| `RedactAuthHeaders` | `true` (default): `authorization` and `cookie` are written as `REDACTED`, so no session tokens land in the bucket. Leave on unless they need those values |
| `SQSQueueName` | `ingext-waf-logs` (default); distinct per web ACL if several |
| `AccessMode` | `role` (recommended) or `accesskey` |
| `PodRoleARN` | role mode, **new role**: the ARN from A1. **Empty** = attach the read policy to the existing role named in `IAMRole` |
| `IAMRole` | new role: `ingextWAFLogsRole` (default). Existing role: its name, e.g. `ingextAssumeRole` |
| `ExternalID` | optional; only applied when a new role is created |
| `IAMUser` | access-key mode: user name, default `ingext-waf-logs` |

```bash
aws cloudformation deploy --region <web ACL region> \
  --template-file IngextAWSWAFS3Logging.yaml \
  --stack-name ingext-waf-logging \
  --capabilities CAPABILITY_NAMED_IAM \
  --parameter-overrides WebACLArn=<arn> BucketSuffix=<suffix> \
    AccessMode=role PodRoleARN=<pod role arn> ExternalID=<optional>
```

(Console: *Create stack* → *Amazon S3 URL* → the public URL above, and tick the IAM acknowledgement.)

What it creates: SQS queue (14-day retention, SSE) with a policy allowing only this bucket; the bucket
(owner-enforced, public access blocked, SSE-S3, lifecycle, notification on `AWSLogs/` to the queue);
the bucket policy for `delivery.logs.amazonaws.com`; the WAF logging configuration; a managed read
policy (`sqs:ReceiveMessage/DeleteMessage/GetQueueUrl/GetQueueAttributes`, `s3:ListBucket`,
`s3:GetObject` on `AWSLogs/*`); and the role or the user + key.

Outputs: `BucketName`, `QueueURL`, `Region`, and `RoleARN` (role mode) or `AccessKey` / `SecretKey`
(access-key mode — shown once; it goes into the connector and nowhere else).

### A3 — Register and test the role (you, role mode)

1. `list_assumed_role` — if the `RoleARN` is already registered (existing role extended), reuse its
   `displayName`.
2. Otherwise `add_assumed_role` with `displayName` (e.g. `aws-<account alias>-waf`), `roleARN`, and
   `externalID` only if one was set.
3. `test_assumed_role` with `names: ["<displayName>"]` — expect `status: true`. Retry once after a
   minute if IAM has not propagated.

### A4 — Install the connector (you)

Check `list_connector_templates` for the live name and parameters and `list_connectors` for an existing
WAF install. Install **"AWS WAF (S3 notification)"** (`AWSWAFS3`) with `create_connector` (see
**add-connector** for instance id / display name conventions):

| Parameter | Value |
|---|---|
| `Region` | the `Region` output (queue and bucket region) |
| `SQS_URL` | the `QueueURL` output — the `https://sqs.…` URL, not the ARN |
| `AWS_Role` | role mode: the registered **displayName** (not the ARN) |
| `AWS_User` | empty |
| `IAM_AccessKey`, `IAM_AccessSecret` | access-key mode only: the `AccessKey` / `SecretKey` outputs |
| `datalake` | `managed` |
| `index` | `AWSWAF` (default); a different name only for a second install |

**Do not** install the plain "AWS WAF" connector (`AWSWAF`) for live data: it lists a bucket and is for
history (see *Past logs*). The generic "CloudWatch LogGroup" connector is also wrong for WAF: its
parser is for VPC flow logs and drops WAF records.

### Manual variant (existing bucket, or no CloudFormation)

- Bucket named `aws-waf-logs-*` in the web ACL's region, SSE-S3 (**not SSE-KMS**, or grant
  `kms:Decrypt` to the role), public access blocked. Enabling logging in the console adds the
  log-delivery bucket policy.
- SQS queue whose policy lets `s3.amazonaws.com` `sqs:SendMessage`, conditioned on the bucket ARN and
  account; bucket event notification *All object create events*, prefix `AWSLogs/`, to the queue.
  `put-bucket-notification-configuration` **replaces** all notifications — read the current one first
  and merge.
- Read policy as above on a role (`IngextSaasPodRole` from setup-aws-cloudtrail-connector creates the
  trust-only role) or a user. Then A3 and A4.

---

## Path B — the web ACL already logs to CloudWatch Logs

Run **setup-aws-cloudwatch** (install that skill too) on the WAF log group — its name starts with
`aws-waf-logs-` and it lives in the web ACL's region. Suggested `Name`: `waf-<acl>` → Firehose stream
`fluency-cloudwatch-waf-<acl>`, prefix `cloudwatch/waf-<acl>/`, queue `ingext-cloudwatch-waf-<acl>`.

In its step 5 install **"AWS WAF (CloudWatch Logs)"** (`AWSWAFCloudWatch`) with the same parameters as
A4 (bucket/queue region, `SQS_URL`, `AWS_Role`, index `AWSWAF`). Records from this path also carry the
log group and stream under `@awswaf._cw`.

Notes for path B:
- Only new log events are copied; anything already in the group is history (see below).
- Cost: Firehose per GB on top of the CloudWatch Logs ingestion already paid. A busy web ACL logs a lot;
  if they don't use the group, path A is cheaper.
- `FluencyCloudWatchLambdaS3.yaml` (Lambda instead of Firehose, prefix `logGroups/`) works too, but it
  writes one object per batch; for a busy web ACL that is many small objects and the connector can fall
  behind. Prefer Firehose.

---

## Past logs

Path A and B import from the moment they are set up. Earlier requests exist only where they were logged:

- **CloudWatch Logs group**: the customer runs *Export data to Amazon S3* on the group for the date range
  (into a bucket in the same region, e.g. prefix `waf-export/`). Exported objects are not announced on a
  queue: install the **"AWS WAF"** connector (`AWSWAF`, bucket listing) with `bucket`, `prefix`, and
  optional `begin` / `end` object keys, plus `AWS_Role` with `s3:ListBucket` / `s3:GetObject` on it. Use
  a **separate index** if the live connector already writes `AWSWAF` (two connectors cannot share one),
  or install it before the live one. Remove it once the range is loaded.
- **An existing S3 bucket / Firehose bucket**: the same "AWS WAF" connector with that bucket and prefix
  (`AWSLogs/<account>/WAFLogs/` for native delivery).
- Logging was off: there is nothing to import.

## Verification

1. **Objects**: path A `aws s3 ls s3://aws-waf-logs-<suffix>/AWSLogs/<account>/WAFLogs/ --recursive | tail`
   (keys `…/<region>/<webacl>/YYYY/MM/DD/HH/mm/*.log.gz`, about every 5 minutes); path B under
   `cloudwatch/<Name>/`. WAF writes **only when the web ACL gets traffic** — ask them to request the
   protected site once.
2. **Queue drains**: `ApproximateNumberOfMessagesVisible` stays near 0. The first messages are an
   `s3:TestEvent` and an empty `AWSLogs/<account>/` marker object from WAF; they carry no records.
3. **Records**: `lake_search` on index `AWSWAF` over the last hour. Expect `@awswaf.action`,
   `@awswaf.httpRequest.clientIp`, `@awswaf.terminatingRuleId`, the web ACL name, and the lower-cased path in `@awswaf._http.path`.
   With redaction on, the `authorization` / `cookie` header values read `REDACTED`.

## Failure modes

| Symptom | Cause and fix |
|---|---|
| Stack fails on `WAFLogging` | Stack not in the web ACL's region (CloudFront → us-east-1), wrong ARN, or WAF not yet ready on a brand-new ACL/association. Re-run, or deploy with `WebACLArn` empty and enable logging in the console |
| Stack fails on `LogBucket` "already exists" | Name taken; choose another `BucketSuffix` |
| No objects | Logging not enabled on the ACL, or no traffic |
| Objects, queue empty | Notification missing / other prefix, or another consumer deletes the messages (one consumer per queue) |
| Queue fills up | Connector `Region` / `SQS_URL` wrong, role not registered or `test_assumed_role` fails, access key inactive |
| AccessDenied on objects | Bucket uses SSE-KMS, or the read policy does not cover `AWSLogs/` (path A) / `cloudwatch/<Name>/` (path B) |
| Queue drains, `AWSWAF` empty | Wrong connector: plain "AWS WAF" on a queue, or the generic CloudWatch LogGroup connector on a WAF group |
| Install fails on the index | Another connector already writes that index; pick another name |
| Their CloudWatch WAF group went quiet | Expected after switching to path A: one destination per ACL |

## Detections

The `AWSWAF` index feeds WAF detection rules (Strapi admin takeover chain, active content served from
upload folders, and similar) as they are released. Check what is live with
`eventwatch_rule_list` (`nameContains: "AWSWAF"`) before promising detections to the customer; if none
are listed, the data is searchable and reportable but not yet alerting.

## Removing

Path A: `delete_connector`, then delete the stack. The bucket must be **emptied first** or the delete
fails on it; the WAF logging configuration is removed with the stack. Path B: as in setup-aws-cloudwatch.

## Layout

```
setup-aws-waf/
├── SKILL.md
├── assets/
│   └── IngextAWSWAFS3Logging.yaml   ← path A: bucket, WAF logging, SQS + notification, role/user
└── evals/
    └── evals.json
```
