---
name: setup-aws-cloudwatch
version: 1.0.1
description: >-
  End-to-end setup of a CloudWatch Logs log group import into Fluency / Ingext in real time:
  subscription filter -> Amazon Data Firehose -> S3 bucket -> S3 "new object" notification -> SQS ->
  connector. Runbook: (1) the customer runs FluencyCloudWatchFirehose once per account (shared bucket
  + two service roles); (2) FluencyCloudWatchSubscriptionFilter once per log group (Firehose stream +
  subscription filter, objects under cloudwatch/NAME/); (3) get_account_podrole, then IngextSaasPodRole
  and IngextS3SqsNotification on that prefix (queue, notification, read policy); (4) add_assumed_role
  and test_assumed_role; (5) create_connector with Region, SQS URL and AWS Role, choosing the
  source-specific connector (EKS control plane, AWS WAF) or the generic CloudWatch LogGroup one.
  Triggers: "import a CloudWatch log group", "send CloudWatch Logs to Ingext", "set up CloudWatch
  Firehose to Fluency", "subscription filter to Ingext". For EKS control-plane logs use
  setup-aws-eks-log, which builds on this skill.
---

# Set up a CloudWatch Logs import (log group -> Firehose -> S3 -> SQS -> Ingext)

CloudWatch Logs cannot be read by Ingext directly in real time. The supported path is the
**Firehose method** from the Ingext manual (Integrations -> AWS -> Amazon CloudWatch):

```
log group --subscription filter--> Firehose stream --> S3 bucket (cloudwatch/<Name>/...)
                                                         |  "new object" notification
                                                         v
                                   SQS queue <-- Ingext connector (assumes a role, reads queue + objects)
```

Every log event of the group, from every log stream in it, goes through the filter (a subscription
filter cannot select streams; a non-empty `FilterPattern` can narrow by content). The Firehose writes
gzip objects (concatenated CloudWatch Logs payloads, a few minutes each); the connector's receiver
splits each payload into one record per log event, then the connector's parser handles the message.

> **You (Claude) cannot run the AWS steps.** Steps 1, 2 and 3b run in the customer's AWS account
> (CloudFormation Console or `aws cloudformation`) with their credentials. Your part: collect the
> inputs, fetch the tenant pod role ARN, hand over the exact templates and parameters, then — once
> the customer reports the stack outputs — drive the Fluency tools (`add_assumed_role`,
> `test_assumed_role`, `create_connector`) and verify.

## What this produces

| Item | Where | Created by | How many |
|---|---|---|---|
| S3 bucket `<company>-fluency-cloudwatch-firehose` | Customer AWS | Step 1 | one per account |
| Role `fluencyFireHoseToS3` (Firehose -> bucket) | Customer AWS | Step 1 | one per account |
| Role `fluencyCloudwatchToFireHose` (CloudWatch Logs -> Firehose streams named `fluency-cloudwatch-*`) | Customer AWS | Step 1 | one per account |
| Firehose stream `fluency-cloudwatch-<Name>` writing `cloudwatch/<Name>/` | Customer AWS | Step 2 | one per log group |
| Subscription filter `passthrough` on the log group | Customer AWS | Step 2 | one per log group |
| Trust-only role `ingextAssumeRole` (trusts the tenant pod role) | Customer AWS | Step 3b | one per account, shared with other AWS integrations |
| SQS queue + S3 notification on `cloudwatch/<Name>/` + read policy on `ingextAssumeRole` | Customer AWS | Step 3b | one per log group |
| Registered **AWS Role** | Fluency | Step 4 | one per account |
| Installed connector | Fluency | Step 5 | one per log group |

## Tools you will use (Fluency side)

| Tool | Purpose |
|------|---------|
| `get_account_podrole` | The tenant pod role ARN — the principal `ingextAssumeRole` must trust |
| `list_assumed_role` / `add_assumed_role` | Reuse or register the customer role; the `displayName` becomes the connector's **AWS Role** |
| `test_assumed_role` | Prove Fluency can assume the role before installing |
| `list_connector_templates` / `list_connectors` / `create_connector` | Pick and install the connector |
| `lake_search_list_index`, `lake_search` | Verify events arrive in the connector's index |

Templates are bundled in `assets/` and hosted publicly:

| Template | Step | Public URL |
|---|---|---|
| `FluencyCloudWatchFirehose.yaml` | 1 | https://fluency-cloudformation.s3.us-east-2.amazonaws.com/FluencyCloudWatchFirehose.yaml |
| `FluencyCloudWatchSubscriptionFilter.yaml` | 2 | https://fluency-cloudformation.s3.us-east-2.amazonaws.com/FluencyCloudWatchSubscriptionFilter.yaml |
| `IngextSaasPodRole.yaml` | 3b | https://fluency-cloudformation.s3.us-east-2.amazonaws.com/IngextSaasPodRole.yaml |
| `IngextS3SqsNotification.yaml` | 3b | https://fluency-cloudformation.s3.us-east-2.amazonaws.com/IngextS3SqsNotification.yaml |

---

## Before you start — collect these inputs

- **Log group name** — e.g. `/aws/eks/prod/cluster`, `aws-waf-logs-shop`, `/aws/lambda/orders`. **Required.**
- **Region of the log group.** **Required.** The Firehose stream and the subscription filter must be in
  the log group's region (a subscription filter cannot target another region).
- **Short name** for this source (`Name`), lowercase letters, digits and dashes, e.g. `prod-eks`. It
  names the Firehose stream (`fluency-cloudwatch-<Name>`) and the S3 prefix (`cloudwatch/<Name>/`).
- **What the log group holds**, to pick the connector in step 5 (EKS control plane, AWS WAF, other).
- **Bucket name** if step 1 has not been run in this account yet (globally unique, e.g.
  `acme-fluency-cloudwatch-firehose`). If the account already has the bucket and the two
  `fluency*` roles from an earlier log group, skip step 1 and reuse them.
- **External ID** (optional, for the assume-role). If used, identical in steps 3b and 4.

Ask the customer whether a `fluency-cloudwatch-firehose` bucket and the roles `fluencyFireHoseToS3`
/ `fluencyCloudwatchToFireHose` already exist (`aws iam get-role --role-name fluencyFireHoseToS3`).
Re-running step 1 when they exist fails with "already exists".

---

## Step 1 — Shared bucket and service roles (customer, once per account)

Deploy `FluencyCloudWatchFirehose.yaml`:

| Parameter | Value |
|---|---|
| `S3Bucket` | the bucket name (globally unique) |
| `CloudWatchRole` | `fluencyCloudwatchToFireHose` (default) |
| `FirehoseRole` | `fluencyFireHoseToS3` (default) |

```bash
aws cloudformation deploy --region <region> \
  --template-file FluencyCloudWatchFirehose.yaml \
  --stack-name fluency-cloudwatch-firehose \
  --capabilities CAPABILITY_NAMED_IAM \
  --parameter-overrides S3Bucket=<bucket>
```

The bucket lives in the region where this stack runs. Keep it in the main region: the SQS queue of
step 3b must be in the **bucket's** region (S3 notifications only reach queues in the same region),
and the connector's **Region** is that region. Firehose streams in other regions can still write to it.

Recommended (not in the template): expire the delivered objects after the platform has read them, for
example 14 days on `cloudwatch/`. `put-bucket-lifecycle-configuration` **replaces** the whole
lifecycle configuration — check `get-bucket-lifecycle-configuration` first and merge.

---

## Step 2 — Firehose stream and subscription filter (customer, once per log group)

Deploy `FluencyCloudWatchSubscriptionFilter.yaml` **in the log group's region**:

| Parameter | Value |
|---|---|
| `Name` | the short name, e.g. `prod-eks` -> stream `fluency-cloudwatch-prod-eks`, prefix `cloudwatch/prod-eks/` |
| `LogGroup` | the exact log group name |
| `S3Bucket` | the bucket from step 1 |
| `FilterPattern` | `""` (everything), or a CloudWatch filter pattern to narrow it |
| `FilterName` | `passthrough` (default) |
| `CloudWatchRole` / `FirehoseRole` | defaults (the step 1 roles) |

```bash
aws cloudformation deploy --region <log group region> \
  --template-file FluencyCloudWatchSubscriptionFilter.yaml \
  --stack-name fluency-cloudwatch-<Name> \
  --parameter-overrides Name=<Name> LogGroup=<log group> S3Bucket=<bucket>
```

Keep the stream name starting `fluency-cloudwatch-`: the step 1 CloudWatch role may only write to
streams with that prefix. A log group allows two subscription filters; if it already has two, one must
go first (`aws logs describe-subscription-filters --log-group-name <group>`).

Firehose buffers 5 MB or 5 minutes, so the first object appears under `cloudwatch/<Name>/YYYY/MM/DD/HH/`
about 5 minutes after the stack completes (`aws s3 ls s3://<bucket>/cloudwatch/<Name>/ --recursive`).
The very first payload is a CloudWatch "CONTROL_MESSAGE" health check; the receiver skips it.

**Cost to mention:** Firehose bills per GB ingested and CloudWatch Logs already bills the group's
ingestion. Every stream of the group is forwarded. Estimate from the group's `storedBytes` /
retention, or `IncomingBytes` in CloudWatch metrics.

---

## Step 3 — Cross-account read access (pod role, assume-role, queue)

### 3a — Get the tenant pod role ARN (you)

Call `get_account_podrole`; its `arn` is the `PodRoleARN` the customer role must trust.

### 3b — Assume-role, SQS queue and S3 notification (customer)

If the account has no `ingextAssumeRole` yet, deploy `IngextSaasPodRole.yaml` (`IAMRole=ingextAssumeRole`,
`PodRoleARN=<arn from 3a>`, optional `ExternalID`). Output `RoleARN`.

Then deploy `IngextS3SqsNotification.yaml` in the **bucket's region**, scoped to this source's prefix:

| Parameter | Value |
|---|---|
| `S3Bucket` | the bucket from step 1 |
| `S3BucketPrefix` | `cloudwatch/<Name>/` (exactly the step 2 prefix) |
| `SQSQueueName` | a distinct name per source, e.g. `ingext-cloudwatch-<Name>` |
| `PodRoleARN` | **empty** (attach the read policy to the existing `ingextAssumeRole`) |
| `IAMRole` | `ingextAssumeRole` |
| `ExternalID` | same as `IngextSaasPodRole`, or empty |

```bash
aws cloudformation deploy --region <bucket region> \
  --template-file IngextS3SqsNotification.yaml \
  --stack-name ingext-s3sqs-cloudwatch-<Name> \
  --capabilities CAPABILITY_NAMED_IAM \
  --parameter-overrides S3Bucket=<bucket> S3BucketPrefix=cloudwatch/<Name>/ \
    SQSQueueName=ingext-cloudwatch-<Name> PodRoleARN= IAMRole=ingextAssumeRole
```

Outputs: `QueueURL` (the connector's **SQS URL**), `QueueARN`, `RoleARN`. The template's notification
Lambda adds its own entry and keeps the bucket's other notifications, so a second log group (another
prefix, another queue) can share the bucket. Use a separate queue per source: one queue feeds one
connector.

---

## Step 4 — Register and test the role (you)

1. `list_assumed_role` — reuse an existing entry for this `ingextAssumeRole` ARN if there is one.
2. Otherwise `add_assumed_role` with `displayName` (e.g. `aws-<account alias>`), `roleARN` (the
   `RoleARN` output) and `externalID` only if one was used. The **displayName** is the connector's
   AWS Role value.
3. `test_assumed_role` with `names: ["<displayName>"]` — expect `status: true`. Retry once after a
   minute if IAM has not propagated.

---

## Step 5 — Install the connector (you)

Pick the connector by what the log group holds. Use `list_connector_templates` for the live `name`
and parameter names, and `list_connectors` to avoid a duplicate.

| Log group holds | Connector (displayName / name) | Why |
|---|---|---|
| EKS control plane (`/aws/eks/<cluster>/cluster`) | "Amazon EKS control plane (CloudWatch Logs)" / `AWSEKSCloudWatch` | parses audit + authenticator logs, feeds the EKS detection rules. Use **setup-aws-eks-log**. |
| AWS WAF logs (`aws-waf-logs-*`) | "AWS WAF (CloudWatch Logs)" / `AWSWAFCloudWatch` | parses WAF records, feeds the WAF rules. See **setup-aws-waf** (it also covers WAF straight to S3, without CloudWatch). |
| anything else | "CloudWatch LogGroup" / `AWSCloudWatchLogGroupS3` | stores the log events (`@message`, `@logGroup`, `@logStream`) for search and KQL; no detection rules read it |

Call `create_connector` with every parameter the template defines (see **add-connector** for the
instance id / display name conventions):

| Parameter | Value |
|---|---|
| `Region` | the **bucket / queue** region |
| `SQS_URL` | the `QueueURL` output of step 3b |
| `AWS_Role` | the registered **displayName** (not the id, not the ARN) |
| `AWS_User`, `IAM_AccessKey`, `IAM_AccessSecret` | empty (role auth) |
| `datalake` | `managed` |
| `index` | the template default for EKS (`AWSEKS`) and WAF (`AWSWAF`). For the generic connector, **change it from `default`** to a name for the source (e.g. `CloudWatchOrders`). **Two connectors must not share an index** — the second install fails. Index names: letters and digits only. |

---

## Verification

1. **Objects:** `aws s3 ls s3://<bucket>/cloudwatch/<Name>/ --recursive | tail` shows new `.json.gz`
   objects every few minutes.
2. **Queue drains:** the queue's `NumberOfMessagesReceived` / `NumberOfMessagesDeleted` metrics rise;
   `ApproximateNumberOfMessagesVisible` stays near 0. Messages piling up means the connector cannot
   read the queue (role, region or URL).
3. **Events:** `lake_search` on the connector's index over the last 30 minutes returns records. The
   first object usually lands 5–10 minutes after step 2.

## Failure modes

| Situation | Response |
|---|---|
| No objects under the prefix | No subscription filter on the group (`describe-subscription-filters`), the group gets no new events, or the Firehose stream is not ACTIVE. Firehose `DeliveryToS3.Success` / `IncomingRecords` metrics show which side is empty. |
| Firehose errors "not authorized to perform firehose:PutRecord" on the subscription | Stream name does not start with `fluency-cloudwatch-` (step 1 role is scoped to that prefix). |
| Objects arrive, queue stays empty | `S3BucketPrefix` does not match `cloudwatch/<Name>/`, or the queue is in another region than the bucket. |
| Queue fills up, nothing ingested | Connector `Region` / `SQS_URL` wrong, or `test_assumed_role` fails (trust or external id). |
| Queue drains, index stays empty | `s3:GetObject` denied (prefix in the read policy), or the connector does not match the content (e.g. generic connector on EKS logs is fine, but the EKS connector on non-EKS log groups drops everything). |
| Step 1: "already exists" | The bucket or roles exist from an earlier log group: skip step 1. |
| Install fails on the index | Another connector already writes that index; pick another index name. |

## Removing a source

Delete the step 2 stack first (stops the subscription and the Firehose stream), then the step 3b stack
(queue, notification entry, read policy), then the connector (`delete_connector`). Keep the step 1 stack
while other log groups use the bucket.

## Layout

```
setup-aws-cloudwatch/
├── SKILL.md
├── assets/
│   ├── FluencyCloudWatchFirehose.yaml           ← bucket + 2 service roles (step 1, once per account)
│   ├── FluencyCloudWatchSubscriptionFilter.yaml ← Firehose stream + subscription filter (step 2, per log group)
│   ├── IngextSaasPodRole.yaml                   ← trust-only assume-role (step 3b, once per account)
│   └── IngextS3SqsNotification.yaml             ← SQS + S3 notification + read policy (step 3b, per log group)
└── evals/
    └── evals.json
```
