---
name: setup-aws-eks-log
version: 1.0.0
description: >-
  Set up Amazon EKS control-plane log import (Kubernetes API audit log and aws-iam-authenticator log)
  into Fluency / Ingext and turn on the EKS detection rules. Runbook: (1) check and enable the audit
  and authenticator log types on the cluster (aws eks update-cluster-config); (2) run the
  setup-aws-cloudwatch runbook on the log group /aws/eks/CLUSTER/cluster (Firehose, S3, SQS,
  ingextAssumeRole); (3) install the "Amazon EKS control plane (CloudWatch Logs)" connector
  (AWSEKSCloudWatch) with Region, SQS URL, AWS Role and an index per cluster; (4) verify EKSAudit and
  EKSAuthenticator records with lake_search, the EKS rules with eventwatch_rule_list, and hits with
  behavior_event_search. Also covers what the rules detect, which need the CloudTrail connector
  instead, volume and cost, and failure modes. Triggers: "import EKS audit logs", "monitor our EKS
  cluster", "send Kubernetes audit logs to Ingext", "EKS control plane logging to Fluency", "enable
  the EKS rules".
---

# Set up EKS control-plane log import

EKS writes the Kubernetes control-plane logs of a cluster to the CloudWatch Logs group
`/aws/eks/<cluster>/cluster`, one log stream per log type and API server instance:

| Log type | Streams | Imported |
|---|---|---|
| `audit` | `kube-apiserver-audit-*` | **yes** — every API request: who, what object, verb, response, source IP, request body for writes |
| `authenticator` | `authenticator-*` | **yes** — IAM principal to Kubernetes user mapping, granted / denied |
| `api`, `controllerManager`, `scheduler` | `kube-apiserver-*`, `kube-controller-manager-*`, `kube-scheduler-*` | no — dropped by the parser (diagnostic only) |

This skill is the EKS layer on top of **setup-aws-cloudwatch** (install that skill too). It adds the
cluster-side logging switch, the EKS connector, and the EKS-specific checks.

> **You (Claude) cannot run the AWS steps.** Steps 1 and 2 run in the customer's AWS account. You
> collect the inputs, hand over exact commands and template parameters, then drive the Fluency tools
> (`get_account_podrole`, `add_assumed_role`, `test_assumed_role`, `create_connector`, `lake_search`,
> `eventwatch_rule_list`, `behavior_event_search`) and verify.

---

## Before you start — collect these inputs

- **Cluster name** and **region**. **Required.**
- **AWS account id** of the cluster (for the IAM role and to explain the CloudTrail side).
- **Short name** for the Firehose stream and S3 prefix: `<cluster>-eks` is a good default
  (`fluency-cloudwatch-<cluster>-eks`, `cloudwatch/<cluster>-eks/`).
- Whether the account already ran step 1 of **setup-aws-cloudwatch** (bucket + `fluency*` roles) and
  has `ingextAssumeRole` registered with this tenant (`list_assumed_role`).
- Whether the tenant already imports **CloudTrail** for this account (`list_connectors`): several EKS
  detections are CloudTrail rules (see "What gets detected").

---

## Step 1 — Enable the audit and authenticator log types (customer)

Check the current setting:

```bash
aws eks describe-cluster --name <cluster> --region <region> --query 'cluster.logging.clusterLogging'
```

Enable the two types Ingext uses (other types stay as they are):

```bash
aws eks update-cluster-config --name <cluster> --region <region> \
  --logging '{"clusterLogging":[{"types":["audit","authenticator"],"enabled":true}]}'
```

The update takes a few minutes (`aws eks describe-update --name <cluster> --update-id <id>`). EKS
creates the log group on first write. Notes for the customer:
- CloudWatch Logs bills ingestion of these logs (EKS vended-logs pricing) and storage. Once Ingext holds
  them, a short retention on the group is enough:
  `aws logs put-retention-policy --log-group-name /aws/eks/<cluster>/cluster --retention-in-days 7`.
- The audit log is the large one: a busy cluster writes several GB a day. The connector keeps only a
  small fraction (see "Volume").
- Turning logging **off** later raises the CloudTrail detection "EKS control-plane logging disabled".

## Step 2 — Firehose, bucket, queue and role (setup-aws-cloudwatch)

Run **setup-aws-cloudwatch** steps 1–4 with:

| Input | Value |
|---|---|
| Log group | `/aws/eks/<cluster>/cluster` |
| Region | the cluster's region (Firehose + subscription filter must be there) |
| `Name` | `<cluster>-eks` |
| `FilterPattern` | `""` — the parser selects the streams; a pattern cannot filter by stream |
| `S3BucketPrefix` / `SQSQueueName` | `cloudwatch/<cluster>-eks/` / `ingext-cloudwatch-<cluster>-eks` |

At the end you have the **QueueURL**, the bucket region and a tested **AWS Role** display name.

## Step 3 — Install the EKS connector (you)

1. `list_connector_templates` — find displayName **"Amazon EKS control plane (CloudWatch Logs)"**
   (name `AWSEKSCloudWatch`). Use the live parameter names.
2. `list_connectors` — check whether this cluster already has an instance.
3. `create_connector` (instance id e.g. `awseks-<cluster>`, following **add-connector** conventions):

| Parameter | Value |
|---|---|
| `Region` | the bucket / queue region |
| `SQS_URL` | the QueueURL |
| `AWS_Role` | the registered displayName |
| `AWS_User`, `IAM_AccessKey`, `IAM_AccessSecret` | empty |
| `datalake` | `managed` |
| `index` | `AWSEKS` for the first cluster. **Each cluster's connector needs its own index** (two installs cannot share one): e.g. `AWSEKSprod`, `AWSEKSstaging` (letters and digits only). The rules work on every index. |

The connector creates the index with schema `AWSEKS` (KQL tables `EKSAudit` and `EKSAuthenticator`).

---

## Verification (you)

Wait 10–15 minutes after step 3 (Firehose flushes every 5 minutes), then:

1. **Records arrive:** `lake_search` on the index, last 30 minutes, `facets: ["@eventType", "@cluster",
   "@logStream"]`. Expect `EKSAudit` and `EKSAuthenticator`, `@cluster` = the cluster name, streams
   `kube-apiserver-audit-*` and `authenticator-*` only.
2. **Fields are parsed:** a document has `@eksAudit._k8s` with `user`, `userType`, `verb`, `resource`,
   `namespace`, `code`, `sourceIP`, `sourcePrivate`; authenticator records have `@eksAuth.msg`, `arn`,
   `username`.
3. **Rules are present:** `eventwatch_rule_list` with `nameContains: "AWS_EKS"` lists the EKS rules
   (they sync to every tenant; no install step). Check none are disabled.
4. **Detections:** `behavior_event_search` with `searchStr: "behaviorRule:AWS_EKS_*"`. A new cluster
   normally shows none. First-seen rules (nodes/proxy, privileged workloads, cluster-wide secret list,
   secret access denied) learn for 7 days after the rule was deployed and stay quiet meanwhile.

Useful KQL once data is in (table `EKSAudit`):
- who calls the API, by identity type: `EKSAudit | summarize n=count() by tostring(_k8s.userType), tostring(_k8s.user) | top 20 by n`
- writes by IAM identities (people and automation roles): `EKSAudit | where tostring(_k8s.userType) == "user" and _k8s.read == false | summarize count() by tostring(_k8s.user), tostring(_k8s.verb), tostring(_k8s.resource)`

---

## What gets detected

**From this feed (EKS audit log):**

| Rule | Fires on | Score |
|---|---|---|
| `AWS_EKS_Anonymous_Request_Allowed` | an unauthenticated request allowed (health and version probes excluded) | high, high confidence |
| `AWS_EKS_AwsAuth_ConfigMap_Changed` | the aws-auth ConfigMap changed (shows whether system:masters was added) | high |
| `AWS_EKS_Cluster_Admin_Binding_Created` | a (Cluster)RoleBinding to cluster-admin or admin | high |
| `AWS_EKS_Binding_To_Anonymous` | a binding to system:anonymous / system:unauthenticated | high, high confidence |
| `AWS_EKS_Node_Proxy_New_User` | first use of nodes/proxy (kubelet API) by an identity, metrics scrapes excluded | high, first-seen |
| `AWS_EKS_Impersonation` | a request with --as / --as-group (EKS's own impersonation excluded) | high |
| `AWS_EKS_Service_Account_Token_Outside_Cluster` | a service-account token used from a public IP | high, high confidence |
| `AWS_EKS_Privileged_Workload_New` | a new privileged / host-namespace / sensitive-hostPath workload, created by a user or app (not the cluster's controllers) | high, first-seen |
| `AWS_EKS_Exec_Into_System_Namespace` | kubectl exec/attach into kube-system, kube-public, kube-node-lease | high |
| `AWS_EKS_Secrets_Listed_Cluster_Wide_New_User` | first cluster-wide list of secrets by an identity | high, first-seen |
| `AWS_EKS_Secret_Access_Denied` | secret access refused (403), first time per identity or a burst | high / high confidence |
| `AWS_EKS_CSR_From_Non_Node` | a certificate signing request by something other than a node | high |
| `AWS_EKS_Webhook_External_URL` | an admission webhook calling a URL outside the cluster | high |

**From CloudTrail (needs the AWS CloudTrail connector for the account — setup-aws-cloudtrail-connector):**
cluster-admin access entries, external OIDC identity provider, Pod Identity association changes, IRSA
roles with wildcard trust, API endpoint opened to the internet, control-plane logging disabled, EKS
recon by a new principal, IRSA tokens and Pod Identity credentials used outside AWS or from a new
address. These work without this feed.

---

## Volume

The parser drops what has no detection value: duplicate request stages, the control plane's own
routine traffic from inside the VPC (controllers, nodes, scheduler, leader-election leases, kubelet
token requests, "not found" polls and update conflicts), anonymous health probes and metrics scrapes
through the kubelet proxy. It always keeps people's and applications' calls, denied requests, changes
to RBAC / webhooks / CSRs / secrets / service accounts / aws-auth, and anything from a public IP.
Expect roughly 5–10% of the raw audit bytes, e.g. about 0.5 GB a day for a busy multi-tenant cluster
writing ~11 GB of raw audit log.

## Failure modes

| Situation | Response |
|---|---|
| No `/aws/eks/<cluster>/cluster` log group | Logging not enabled, or the update is still in progress (step 1). |
| Only `EKSAuthenticator` records, no `EKSAudit` | The `audit` type is not enabled. |
| No records at all | Work through **setup-aws-cloudwatch** verification: objects in S3? queue draining? role test? |
| Records but `@cluster` empty | The connector reads a log group that is not `/aws/eks/<cluster>/cluster` (wrong source). |
| Install fails on the index | Another cluster's connector uses that index; choose `AWSEKS<cluster>`. |
| A rule fires on a known tool (GitOps, backup, security scanner) | Tune with a behavior filter or exclusion; keep the rule enabled. |

## Layout

```
setup-aws-eks-log/
├── SKILL.md
└── evals/
    └── evals.json
```
(CloudFormation templates are in **setup-aws-cloudwatch**.)
