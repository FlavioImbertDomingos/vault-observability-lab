# Vault observability lab

A 3-node HashiCorp Vault cluster with metrics, dashboards and a SIEM, started on a laptop with one command. Prometheus and Grafana watch the cluster, Wazuh reads the audit and server logs, a load generator keeps the graphs moving, and an incident script gives the SIEM something to find.

Built for practicing the monitoring, HA and audit topics of the Vault Operations Advanced exam, and for showing how Vault is watched in production.

![3D architecture](docs/img/architecture-3d.png)

Interactive 3D view: [`docs/index.html`](docs/index.html) (rotate, zoom, click a component, simulate a failover or an incident). Publish it with GitHub Pages from the `docs/` folder, or run `cd docs && python3 -m http.server` and open http://localhost:8000.

## What you get

| | |
|---|---|
| Vault | 3 Raft nodes on 1.19.5, initialized, unsealed and seeded automatically; audit device and JSON server logs |
| Metrics | Prometheus scraping every node, 11 alert rules, a Grafana dashboard with 42 panels |
| SIEM | Wazuh manager, indexer and dashboard; 20 custom rules for Vault audit and server logs; a "Vault SIEM" dashboard |
| Traffic | Load generator (logins, KV, transit, tokens, quota bursts) and `./lab.sh incident` |
| Upgrades | `./lab.sh upgrade <version>`: rolling upgrade, standbys first, active node last, snapshot and health gates; an Ansible playbook for real servers |
| Multi-cloud | `./lab.sh multicloud up` adds a second independent cluster; Terraform applies one baseline to both and detects drift; Grafana and Wazuh show both |
| IaC pipeline | Vault configuration changes only through pull requests: GitHub Actions plans on a self-hosted runner in the lab, a reviewer approves, the pipeline applies; jobs log in to Vault with GitHub OIDC tokens; nightly drift check |
| OIDC | `./lab.sh oidc up` adds Keycloak; people log in with `vault login -method=oidc` or the UI, and their Keycloak group decides their Vault policies |
| Terraform | Runs with its own least-privilege policy and a 30-minute token, never root; a demo of secrets in state next to ephemeral resources and write-only arguments; a staged exercise that imports hand-made config |
| Docs | [Containers](docs/containers.md), [Onboarding flow](docs/onboarding-flow.md), [Accessing Vault](docs/access.md), [Multi-cloud](docs/multicloud.md), [Terraform](docs/terraform.md), [IaC pipeline](docs/iac.md), [OIDC](docs/oidc.md), [Architecture](docs/architecture.md), [Metrics](docs/metrics.md), [SIEM](docs/siem.md), [Upgrades](docs/upgrades.md), [Exercises](docs/exercises.md), [Troubleshooting](docs/troubleshooting.md) |

## Screenshots

All taken from a running lab.

| Grafana: Vault overview | Wazuh: Vault SIEM |
|---|---|
| ![Grafana](docs/img/grafana-vault-overview.png) | ![Wazuh](docs/img/wazuh-vault-siem.png) |
| Grafana: Raft storage and runtime | Wazuh: level 9+ findings after `./lab.sh incident` |
| ![Grafana Raft](docs/img/grafana-raft-runtime.png) | ![Wazuh findings](docs/img/wazuh-high-severity.png) |
| Prometheus: every node scraped, standbys included | Prometheus: alert rules |
| ![Targets](docs/img/prometheus-targets.png) | ![Alerts](docs/img/prometheus-alerts.png) |
| Vault UI: Raft peers | The helper script |
| ![Raft](docs/img/vault-raft-storage.png) | ![Terminal](docs/img/terminal-lab-status.png) |

## Quick start

Requirements: Docker Desktop (Mac, Windows) or Docker Engine with Compose (Linux), at least 6 GB of memory for Docker, about 6 GB of disk. Intel and Apple Silicon both work. On Linux also run `sudo sysctl -w vm.max_map_count=262144`.

```bash
git clone https://github.com/flavioimbertdomingos/vault-observability-lab.git
cd vault-observability-lab
./lab.sh up          # first run: 3 to 6 minutes
./lab.sh status
./lab.sh incident    # then open Wazuh > Dashboards > Vault SIEM
```

| Service | URL | Login |
|---|---|---|
| Vault | http://localhost:8200 | `./lab.sh token` |
| Prometheus | http://localhost:9090 | none |
| Grafana | http://localhost:3000 | admin / vaultlab |
| Wazuh | https://localhost:8443 | admin / SecretPassword |

Ports are checked before starting. To move one, `cp .env.example .env` and edit it.

Less memory? `./lab.sh core` runs Vault, Prometheus and Grafana only (about 1 GB).

| Command | Does |
|---|---|
| `./lab.sh up` | Start everything; unseals Vault on later runs |
| `./lab.sh core` | Start without Wazuh |
| `./lab.sh status` | Containers, Raft peers, URLs |
| `./lab.sh incident` | Simulated attack for the SIEM |
| `./lab.sh unseal` | Unseal after Docker restarts |
| `./lab.sh dashboards` | Re-import the Wazuh dashboard |
| `./lab.sh token` | Print the root token |
| `./lab.sh versions` | Version and role of each node |
| `./lab.sh snapshot` | Raft snapshot to `backups/` |
| `./lab.sh upgrade 1.20.4` | Rolling upgrade, no downtime for clients behind a health-checked load balancer |
| `./lab.sh multicloud up` | Start cloud-b, a second independent cluster on 8300-8320 |
| `./lab.sh tf plan` / `apply` | Terraform baseline on both clusters, drift detection |
| `./lab.sh tf state-secrets apply` | Demo: which Terraform patterns leave secrets in the state file |
| `./lab.sh secrets-check` | Show which resources hold the demo password in state |
| `./lab.sh tf adopt plan` | Exercise: import hand-made config into Terraform in stages |
| `./lab.sh oidc up` | Start Keycloak and configure OIDC logins in Vault |
| `./lab.sh iac up` | State database, Vault bootstrap and runner for the pull-request pipeline |
| `./lab.sh iac runner <token>` | Register the self-hosted GitHub Actions runner |
| `./lab.sh tf lab plan` | Plan the pipeline-owned configuration locally (read only; apply is refused) |
| `./lab.sh n8n up` | Onboarding form with email approvals (n8n + Mailpit) that provisions Vault |
| `./lab.sh k8s up` / `demo` | kind Kubernetes cluster wired to Vault, Agent Injector, demo app |
| `./lab.sh token b` | Root token of cloud-b |
| `./lab.sh down` | Stop, keep data |
| `./lab.sh reset` | Delete all data, secrets and certificates |

## Accessing Vault

Every node has its own port: vault-1 on 8200, vault-2 on 8210, vault-3 on 8220.

```bash
# CLI on your machine (macOS: brew tap hashicorp/tap && brew install hashicorp/tap/vault)
export VAULT_ADDR=http://localhost:8200
export VAULT_TOKEN=$(./lab.sh token)
vault status
vault operator raft list-peers

# or a user instead of root
unset VAULT_TOKEN
vault login -method=userpass username=alice password=alice-pass

# or the CLI inside a container
docker compose exec -e VAULT_TOKEN=$(./lab.sh token) vault-2 vault status
```

The web UI is at http://localhost:8200 (token from `./lab.sh token`, or alice / alice-pass, or OIDC after `./lab.sh oidc up`). All options, credentials and first commands: [docs/access.md](docs/access.md).

## How it works

```mermaid
flowchart LR
  LG[loadgen] --> V1
  IN[incident.sh] --> V3
  subgraph Vault cluster
    V1[vault-1] === V2[vault-2] === V3[vault-3]
  end
  V1 & V2 & V3 -- metrics --> P[Prometheus] --> G[Grafana]
  V1 & V2 & V3 -- audit + server logs --> W[Wazuh manager] --> I[(indexer)] --> D[Wazuh dashboard]
```

- Prometheus pulls `/v1/sys/metrics?format=prometheus` from each node directly, so standbys are visible.
- Each Vault node writes its audit log and JSON server log to its own volume, and a Wazuh agent per node ships them to the manager over 1514/tcp, as agents on separate Vault hosts would.
- Normal traffic is decoded at level 0 and never indexed; only findings become alerts.

Details in [docs/architecture.md](docs/architecture.md).

## Findings worth knowing

Testing the rules against real Vault 1.19 logs turned up a few things the docs do not spell out:

- Rekey requests never reach the audit log because the endpoints are unauthenticated. The server log records them.
- `sys/step-down` writes a request line but no response line.
- Requests rejected by a rate limit quota (429) are audited only with `enable_rate_limit_audit_logging=true`.
- Userpass lockout (5 failures in 15 minutes by default) shows up only in the server log and in `vault_core_locked_users`.
- Usage gauges such as `vault_token_count` come from the active node only, once per `usage_gauge_period`.

More in [docs/siem.md](docs/siem.md) and [docs/metrics.md](docs/metrics.md).

## Rolling upgrades without Enterprise

```bash
./lab.sh versions
./lab.sh upgrade 1.20.4
```

Community Edition has no automated upgrades and no replication, but a 3-node Raft cluster can still be upgraded one node at a time without losing data. `./lab.sh upgrade` does it with a snapshot first and autopilot health checks between nodes. In the lab, 1.20.4 to 1.21.4 took 66 seconds; a probe reading from every node saw failures only on the node being restarted and none during the leader change. [`ansible/vault-rolling-upgrade`](ansible/vault-rolling-upgrade/README.md) runs the same procedure on real servers and can be practised against the lab. Procedure, measured results, rollback, the Ansible playbook and the Community vs. Enterprise comparison: [docs/upgrades.md](docs/upgrades.md).

## Multi-cloud

One Raft cluster belongs in one region of one cloud; stretching a quorum across clouds is the pattern to avoid. Without Enterprise replication, the practical multi-cloud design is an independent cluster per cloud, configured identically from code. The lab shows it:

```bash
./lab.sh multicloud up      # cloud-b: vaultb-1..3 on ports 8300, 8310, 8320
./lab.sh tf apply           # same mounts, policies, AppRole and quota on both clusters
./lab.sh tf plan            # a manual change on either cluster shows up as drift
```

| Grafana: both clusters side by side | Terraform finds a hand-edited policy on cloud-b |
|---|---|
| ![Multi-cloud](docs/img/grafana-multicloud.png) | ![Drift](docs/img/terraform-drift.png) |

Patterns compared (central cluster, independent clusters, stretched Raft, Enterprise replication), the Terraform layout, monitoring several clusters and where this design stops: [docs/multicloud.md](docs/multicloud.md).

## Terraform without secrets in state

Terraform never gets the root token: each `./lab.sh tf` run hands it a 30-minute token with a policy that can manage configuration but cannot read application secrets, unmount `secret/` or touch audit devices. Two more pieces cover common mistakes:

```bash
./lab.sh tf state-secrets apply   # the same secrets written and read the classic way and the ephemeral way
./lab.sh secrets-check            # IN STATE for the classic resources, clean for the rest
```

`sensitive = true` only hides a value on screen. Ephemeral resources (Terraform 1.10) and write-only arguments (1.11) keep it out of `terraform.tfstate`; the demo shows both, including an AppRole SecretID that never reaches state. `terraform/adopt/` brings config that was created by hand under Terraform in five stages with `import` blocks and `-generate-config-out`, lowest risk first. Results, what broke along the way and the rules we kept: [docs/terraform.md](docs/terraform.md).

## Configuration as code with approval

Nobody changes `terraform/lab` in Vault by hand. A change is a pull request: GitHub checks it, a job on a runner inside the lab posts the Terraform plan on the pull request, and after the merge the apply waits until a reviewer approves the `lab` environment.

![Pipeline](docs/img/iac-arch.png)

- Jobs log in to Vault with the GitHub OIDC token of the job. No Vault credential is stored in GitHub.
- A plan gets a read-only policy. Only a job on `main` in the approved `lab` environment can get the write policy; a pull request or another branch is refused by Vault itself.
- The apply job applies the saved plan the reviewer read; if anything changed in between, Terraform refuses it.
- Terraform state lives in a Postgres container with locking. On your laptop, `./lab.sh tf lab plan` works and `apply` gets 403.
- A nightly job plans against Vault and opens a `drift` issue when someone changed it by hand. The Vault audit log shows the GitHub user, commit and run id behind every pipeline change.

Setup in 8 steps (GitHub environment, runner registration, branch ruleset), the exercises and the enterprise mapping: [docs/iac.md](docs/iac.md).

## OIDC logins with Keycloak

```bash
echo '127.0.0.1 keycloak' | sudo tee -a /etc/hosts   # once
./lab.sh oidc up
vault login -method=oidc     # olivia / olivia-pass in the browser
```

Keycloak runs as one more container with a realm imported from `oidc/realm-lab.json`: a `vault` client, groups `vault-admins` and `vault-readers`, and three users. Vault's role grants only `default`; the rest comes from external groups mapped to the Keycloak groups, so moving a user between groups in Keycloak changes their Vault access at the next login.

| Keycloak sign-in, opened from the Vault UI | Signed in as olivia |
|---|---|
| ![Keycloak](docs/img/oidc-keycloak-login.png) | ![Vault UI](docs/img/oidc-vault-ui.png) |

Testing it turned up two things: a user in no group cannot log in at all (Keycloak omits the claim, Vault refuses), and failed OIDC logins were invisible to the existing failed-login rule, so Wazuh has two new rules for them. Details, the hosts entry explained and settings for Entra ID, Okta and Google: [docs/oidc.md](docs/oidc.md).

## Onboarding flow: form, approvals, Kubernetes

`./lab.sh n8n up` adds an application onboarding flow you can run end to end: a request form in n8n, checks against a binding registry kept in Vault and against Keycloak groups, email approvals by the requester, the app owner and security (caught by Mailpit), then Vault provisioning through an AppRole that may only create objects named `app-*`. `./lab.sh k8s up` starts a kind cluster with the Vault Agent Injector, so a Pod with the approved ServiceAccount reads the secret and the same Pod in another namespace is refused.

| Request form | Owner approval in Mailpit |
|---|---|
| ![Form](docs/img/n8n-form.png) | ![Approval](docs/img/mailpit-owner-approval.png) |

Testing it showed that n8n approval links ignore bots (a mail scanner cannot approve), that `binding` is a blocked word in n8n expressions, and that a Vault policy can limit which names an automation creates but not what it writes inside a policy. Walkthrough, test results and the Kubernetes details: [docs/onboarding-flow.md](docs/onboarding-flow.md).

## Exercises

Failover, incident response, rate limits, lease growth, Raft quorum, audit HMAC search, planned leader change, rolling upgrade, multi-cloud drift, secrets in Terraform state, adopting hand-made config, the approval pipeline, OIDC logins, writing your own detection. See [docs/exercises.md](docs/exercises.md).

## Lab only

This is a learning environment. Do not copy these settings to production:

- Vault TLS is off and metrics are unauthenticated.
- One unseal key, threshold 1, root token stored in `secrets/init.json` (git-ignored).
- Wazuh uses its stock demo passwords and a self-signed CA generated by `wazuh/gen-certs.sh`.
- Wazuh vulnerability detection is off (its feed is about 8 GB).
- The pipeline's state database uses a fixed password and listens on 127.0.0.1 only.
- Keycloak runs in development mode over HTTP with an admin / admin login and a fixed client secret.

## Versions

Vault 1.19.5, Prometheus 3.16.0, Grafana 13.2.6, Wazuh 4.14.10, Keycloak 26.4. Override with `VAULT_VERSION`, `PROMETHEUS_VERSION`, `GRAFANA_VERSION`, `WAZUH_VERSION`, `KEYCLOAK_VERSION` in `.env`.

## License

Lab code and documentation: MIT, see [LICENSE](LICENSE). The Wazuh configuration files under `wazuh/config/` are adapted from [wazuh/wazuh-docker](https://github.com/wazuh/wazuh-docker) and stay under GPLv2. three.js in `docs/vendor/` is MIT. See [NOTICE](NOTICE).
