# Onboarding flow: n8n form, email approvals, Kubernetes

[Back to README](../README.md) · [Containers](containers.md) · [OIDC](oidc.md) · [IaC pipeline](iac.md) · [Troubleshooting](troubleshooting.md)

This is an application onboarding flow you can run end to end on one machine: someone requests access to a secret in a form, the request is checked, approved by email, applied to Vault, and an app running in Kubernetes reads the secret. It is the lab version of an enterprise setup where ServiceNow takes the request, Entra ID holds the groups, and a pipeline changes Vault.

| Enterprise | Lab |
|---|---|
| ServiceNow catalog item and Flow | n8n form and workflow |
| Approval emails and approval tasks | n8n "send and wait" emails, caught by Mailpit |
| Entra ID or AD groups | Keycloak groups |
| Provisioning gateway | The workflow's HTTP steps, with an AppRole limited to `app-*` names |
| Kubernetes cluster with Vault Agent | kind cluster with the Vault Agent Injector |

| The request form | The owner's approval email in Mailpit |
|---|---|
| ![Form](img/n8n-form.png) | ![Approval](img/mailpit-owner-approval.png) |

![Workflow](img/n8n-workflow.png)

## Start it

```bash
./lab.sh core            # or ./lab.sh up
./lab.sh n8n up          # starts Keycloak too if needed, then n8n and Mailpit, and configures everything
brew install kind kubectl helm   # once, for the Kubernetes part
./lab.sh k8s up          # kind cluster wired to Vault, Agent Injector
```

| What | Where |
|---|---|
| Request form | http://localhost:5678/form/vault-onboarding |
| Mail (all messages, approval buttons included) | http://localhost:8025 |
| n8n editor and executions | http://localhost:5678, `admin@vault-lab.local` / `VaultLab-n8n-1` |
| Keycloak admin | http://keycloak:8180, `admin` / `admin` |

`./lab.sh n8n up` does this, and is safe to run again:

1. Keycloak: creates `vault-apps` with the groups `app-10427-settlement-prod-editors` (alice) and `app-20001-orders-nonprod-editors` (bob), and the read-only client `vault-onboarding` ([`n8n/keycloak-groups.sh`](../n8n/keycloak-groups.sh)).
2. Vault: enables `kv/` and `auth/k8s-lab-01`, writes the policy [`onboarding-provisioner`](../n8n/provisioner-policy.hcl) and the AppRole `n8n-onboarding`, and copies the binding registry [`n8n/bindings.json`](../n8n/bindings.json) to `kv/platform/onboarding-bindings`.
3. n8n: creates the owner account, imports three credentials (the AppRole, the Keycloak client, Mailpit SMTP) and the workflow, and publishes it.

## Walk through it

The registry has two bindings. Settlement is production (owner and security approve); orders is non-production (owner only). The people are mailboxes in Mailpit:

| Who | Address |
|---|---|
| Requester | `rita@vault-lab.local` |
| Application owner | `omar@vault-lab.local` |
| Security reviewer | `sara@vault-lab.local` |
| Platform team (gets suspicious requests) | `platform@vault-lab.local` |

1. Open the form. Email `rita@vault-lab.local`, binding `app-10427-settlement-prod-vendor-api`, Onboard, a justification, tick the box, submit.
2. In Mailpit, open "Confirm your Vault request" (to rita) and click **Yes, I sent this**. The form has no login, so this proves the requester owns the address.
3. Open "Approve Vault access" (to omar), check the snapshot, click **Approve**.
4. Open "Security review, production Vault access" (to sara), click **Approve**.
5. "Vault access ready" arrives for rita and omar, listing what was created.
6. Check Vault:
   ```bash
   docker compose exec -e VAULT_TOKEN=$(./lab.sh token) vault-1 sh -c '
     vault read identity/group/name/app-10427-settlement-prod-editors
     vault policy read app-10427-settlement-prod-editors
     vault read auth/k8s-lab-01/role/app-10427-settlement-prod'
   ```
   The group's metadata records the request id, requester, both approvers and the snapshot hash.
7. Log in as alice (Vault UI, method OIDC, alice / alice-pass) and write the secret `kv/apps/app-10427/settlement/vendor-api` with a key `api_key`.
8. Start the app: `./lab.sh k8s demo`. If you started it before the approval, delete the Pod once (`kubectl --context kind-vault-lab-01 -n payments-settlement delete pod -l app=settlement-api`): see "The init container gives up" below. Its log shows the value:
   ```bash
   kubectl --context kind-vault-lab-01 -n payments-settlement logs deploy/settlement-api -c app -f
   ```
   The demo also starts the same Deployment in namespace `intruder`. It stays in `Init`, because the role only accepts ServiceAccount `settlement-api` in `payments-settlement`; its `vault-agent-init` log shows the 403.
9. Rotate: as alice, open the secret and use "Create new" (new version), not "Create secret" again: that form sends check-and-set 0 (create only) and fails with "check-and-set parameter did not match the current version". Write a new `api_key`. Within about 30 seconds the app's log shows the new value (the Agent re-renders static secrets every 30 s in this demo; the default is 5 minutes).
10. Offboard: submit the form again with Offboard and approve. The role, group, alias and both policies are removed; the secret data stays.

## The workflow, step by step

| Stage | Nodes | What happens |
|---|---|---|
| Intake | Request form | Five fields; the browser gets "request received" at once, the rest runs in the background |
| Validation | Vault login, Read registry, Check request | AppRole login (10-minute token), registry from `kv/platform/onboarding-bindings`, then: binding exists and is active, the email is a listed requester, three different people, justification long enough and free of anything that looks like a key, box ticked |
| Directory | Keycloak token, Keycloak group, Check group and snapshot | Client-credentials token, group looked up by its registered path, snapshot built and hashed (SHA-256) |
| Approvals | Requester confirms, Owner approval, Security approval | Emails with Approve and Decline buttons; the execution waits up to 24 hours per step. Security only for prod |
| Re-check | Vault login, Re-read registry, Recheck and render | A new token (the first one has expired by now), and the registry entry must be the one that was approved |
| Provisioning | Write policies, Find OIDC mount, Create or update group, Read group, Create group alias, Write Kubernetes role | Vault API calls. Creating the group by name and adding the alias only when it is missing makes a repeated request harmless |
| Offboarding | Delete role, group, policies | Same approvals, reverse operations |
| Stop paths | Reason nodes, Email: request stopped | One email with the reason. A request from an address that is not a listed requester goes to the platform team, not to that address |

The Code nodes' JavaScript is in [`n8n/code/`](../n8n/code). The workflow file is generated: edit [`n8n/build-workflow.py`](../n8n/build-workflow.py) or the `.js` files, run `python3 n8n/build-workflow.py`, then `./lab.sh n8n up`. Edits made in the n8n editor are lost on the next `up`; export the workflow first if you want to keep them.

## Tested

| Case | Result |
|---|---|
| Nonprod onboard: confirm, owner approves | Policies, group, alias, Kubernetes role created; bob's OIDC token gets `app-20001-orders-nonprod-editors`, he can write the orders secret, settlement returns 403 |
| Prod onboard: confirm, owner, security | Same, with both approvers in the group metadata |
| The same prod request again | Succeeds, no duplicates (group updated by name, alias step skipped) |
| Unlisted requester (`mallory@evil.example`) | Stopped; the email goes to platform@, not to mallory |
| Justification containing `api_key=...` | Stopped before any approval |
| Requester clicks "No, this was not me" | Stopped; platform@ is told |
| Owner declines | Stopped; the requester is told |
| Registry changed while waiting for approval | Stopped at the re-check: "submit it again" |
| Offboard | Role, group, alias and policies removed; data kept |
| Provisioner token writes policy `admin` or role `payments` | 403 |
| Provisioner token writes policy `app-evil` with `path "sys/*"` | Allowed (see below) |
| Provisioner token reads a secret | 403 |
| Vault audit log of the provisioning calls | `display_name: approle`, `role_name: n8n-onboarding`, policy `onboarding-provisioner` |

The Kubernetes part was run on macOS (Docker Desktop, Apple Silicon, Vault 1.20.4, kind cluster `vault-lab-01`):

| Case | Result |
|---|---|
| `./lab.sh k8s up` | Vault containers joined the kind network, `auth/k8s-lab-01` configured, injector running |
| Demo started before the request was approved | Both Pods in `Init`: `invalid role name "app-10427-settlement-prod"` |
| After approval and alice writing `api_key` | The settlement Pod sat in `Init:CrashLoopBackOff` (6 restarts); deleted, the new Pod was `2/2 Running` in 11 seconds |
| App log | `vendor-api=vendor-key-v1` every 15 seconds |
| Intruder Pod (same ServiceAccount name, namespace `intruder`) | `PUT .../v1/auth/k8s-lab-01/login`, `Code: 403`, `namespace not authorized` |
| Rotation: alice saves version 2 at 02:48:27 UTC | The app printed `vendor-api=vendor-key-v2` at 02:48:35, no restart |

## What the lab taught

**Approval links ignore bots.** Clicking an approval link with `curl` or Python returned HTTP 200 and an empty page, and the execution kept waiting. n8n checks the User-Agent and ignores bots and link previewers, so a mail scanner that opens every link cannot approve a request. A browser works.

**`binding` is a reserved word in n8n expressions.** `{{ $json.binding }}` failed with "Cannot access "binding" due to security concerns": n8n blocks property names such as `binding` and `constructor` that could reach Node.js internals. The workflow uses `binding_id`.

**What the provisioner can and cannot be limited to.** The AppRole policy only allows names starting with `app-`: writing a policy called `admin` or a Kubernetes role called `payments` returns 403. Vault cannot limit what goes inside an `app-*` policy (the test wrote `path "sys/*"` into `app-evil`), or which group an alias points to (the group id is in the request body). Whoever controls the workflow controls those. That is why an enterprise puts a Git review in this step (see [iac.md](iac.md)), or uses Sentinel policies in Vault Enterprise.

**Approval is "whoever can read that mailbox".** Anyone with access to omar's mailbox can approve as omar. Real approval tools tie the click to a login; email approval relies on the mail system.

**Execution data holds tokens.** n8n saves every node's output, including the AppRole login response with its token. The tokens live for 10 minutes, and the AppRole can only touch `app-*` objects, but the n8n database is still sensitive. In production, prune execution data and restrict who can open executions.

**The init container gives up.** Started before the role existed, the settlement Pod did not recover by itself after the approval: `vault-agent-init` exits when it cannot log in, and Kubernetes restarts it with a delay that doubles up to 5 minutes (`Init:CrashLoopBackOff`). Deleting the Pod gave a fresh one that ran in 11 seconds. Onboard first, then deploy, or restart the Pod after the approval.

**Removing access does not end existing sessions.** Same as in Vault generally: after offboarding, tokens already issued keep working until they expire. A Pod keeps its rendered file; its Agent fails to log in again once its token (15 minutes) ends.

## Kubernetes details

`./lab.sh k8s up` ([`k8s/setup.sh`](../k8s/setup.sh)):

1. `kind create cluster --name vault-lab-01`: one node, running as a Docker container.
2. Connects vault-1, vault-2 and vault-3 to kind's Docker network. Vault reaches the API server as `https://vault-lab-01-control-plane:6443`, and Pods reach Vault at vault-1's address on that network.
3. Creates the reviewer ServiceAccount `vault/vault-auth` bound to `system:auth-delegator`, and writes `auth/k8s-lab-01/config` with the cluster CA and the reviewer's token. When an app logs in, Vault sends the app's token to the TokenReview API, which says which ServiceAccount and namespace it belongs to.
4. Installs only the Agent Injector from the HashiCorp Helm chart (`server.enabled=false`, `global.externalVaultAddr=http://<vault-1 IP>:8200`).

The demo Pod uses a projected ServiceAccount token with audience `vault` (the role requires it) and `automountServiceAccountToken: false`, so the default token with API access is not mounted.

If the Vault containers are recreated, vault-1 gets a new address: run `./lab.sh k8s up` again, then `kubectl rollout restart` the demo. `./lab.sh k8s down` deletes the cluster.

## Troubleshooting

| Symptom | Fix |
|---|---|
| The form URL returns 404 | The workflow is not published yet; wait a few seconds after `./lab.sh n8n up`, or open the workflow in n8n and check it shows "Published" |
| No email arrives | n8n, Executions: open the latest run and look for the red node. An error before any email means validation or a Vault/Keycloak call failed |
| Form says "submitted" but no email, execution failed at "Vault login" with `ECONNREFUSED` | Another container answers to the name `vault-1`. Check from n8n: `docker compose exec n8n node -e 'require("dns").lookup("vault-1",{all:true},(e,a)=>console.log(e||a))'`. Two addresses means a duplicate hostname (seen on macOS with the Wazuh agents; see [containers.md](containers.md#example-a-name-that-points-at-two-containers)) |
| Execution failed at "Read registry" with 404 | `kv/` is KV version 1 (Options column `map[]` in `vault secrets list -detailed`). Upgrade it in place: `vault kv enable-versioning kv/`. `./lab.sh n8n up` now stops with this message |
| A Vault call fails with 403 | The provisioner policy only allows `app-*` names; check `n8n/provisioner-policy.hcl` |
| `kind`, `kubectl` or `helm` not found | `brew install kind kubectl helm` |
| Demo Pod stuck in `Init:0/1` | `kubectl --context kind-vault-lab-01 -n payments-settlement logs deploy/settlement-api -c vault-agent-init`. `invalid role name "app-10427-settlement-prod"`: the request has not been approved yet. Approve it, then delete the Pod so a fresh one starts (the init container backs off up to 5 minutes and may not recover by itself). A 403 means the namespace or ServiceAccount does not match the role. Connection refused: run `./lab.sh k8s up` again |
| App prints an empty value | Nobody has written `api_key` to the secret yet |
