// After the approvals: the registry entry must be the one that was approved. Then work out
// every name, policy and request body the provisioning steps send to Vault.
const crypto = require('crypto');
const c = $('Check request').first().json;
const g = $('Check group and snapshot').first().json;
const reg = $input.first().json.data.data;
const b = reg[c.binding_id];
const now = b ? crypto.createHash('sha256').update(JSON.stringify(b)).digest('hex') : '';
if (now !== c.registry_sha256) {
  return [{ json: { ok: false, binding_id: c.binding_id, notify: c.requester,
    reason: 'The registry entry for this binding changed while the request was waiting for approval. Submit it again.' } }];
}
const s = g.snapshot;
const name = `${s.app_id}-${s.workload_key}-${s.environment}`;         // app-10427-settlement-prod
const secret = `apps/${s.app_id}/${s.workload_key}/${s.secret_key}`;
const approvedBy = { owner: s.owner_approver, security: s.security_reviewer || 'not required (nonprod)' };

const editors_hcl = [
  `# ${c.binding_id}, request ${s.request_id}, approved by ${approvedBy.owner}${s.security_reviewer ? ' and ' + s.security_reviewer : ''}`,
  `path "kv/data/${secret}"     { capabilities = ["create", "read", "update"] }`,
  `path "kv/metadata/${secret}" { capabilities = ["read"] }`, ''].join('\n');
const runtime_hcl = [
  `# ${c.binding_id}, request ${s.request_id}`,
  `path "kv/data/${secret}" { capabilities = ["read"] }`, ''].join('\n');

const done_text = [
  `Approved and applied in Vault.`, ``, g.summary, ``,
  `Created:`,
  `  policies ${name}-editors and ${name}-runtime`,
  `  external group ${s.keycloak_group.name}, alias on auth/oidc`,
  `  Kubernetes role auth/k8s-${s.cluster_id}/role/${name}`, ``,
  `Next:`,
  `  1. A member of ${s.keycloak_group.path} logs in with OIDC and writes api_key to kv/${secret}.`,
  `  2. The app's Pod uses ServiceAccount ${s.service_account} in namespace ${s.k8s_namespace} with`,
  `     annotations vault.hashicorp.com/role: ${name} and auth-path auth/k8s-${s.cluster_id}.`,
].join('\n');
const offboard_text = [
  `Offboarding applied in Vault.`, ``, g.summary, ``,
  `Removed: Kubernetes role ${name}, group ${s.keycloak_group.name} and its alias, policies ${name}-editors and ${name}-runtime.`,
  `Not removed: the secret data at kv/${secret}, and tokens already issued.`,
  `Revoke existing tokens of former members (vault token revoke -accessor, or disable the entity), and rotate the credential at the vendor.`,
].join('\n');

return [{ json: {
  ok: true, request_type: s.request_type, binding_id: c.binding_id, requester: c.requester, owner: s.owner_approver,
  cluster_id: s.cluster_id, group: s.keycloak_group.name,
  editors_policy: `${name}-editors`, runtime_policy: `${name}-runtime`, editors_hcl, runtime_hcl,
  k8s_role: name,
  k8s_role_body: {
    bound_service_account_names: [s.service_account],
    bound_service_account_namespaces: [s.k8s_namespace],
    audience: 'vault', alias_name_source: 'serviceaccount_name',
    token_policies: [`${name}-runtime`], token_ttl: 900, token_max_ttl: 3600,
  },
  metadata: {
    binding_id: c.binding_id, request_id: String(s.request_id), requester: s.requester,
    approved_owner: approvedBy.owner, approved_security: approvedBy.security,
    snapshot_sha256: g.sha256, keycloak_group_id: s.keycloak_group.id, managed_by: 'n8n vault-onboarding',
  },
  done_text, offboard_text,
} }];
