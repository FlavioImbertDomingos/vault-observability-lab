// The Keycloak group must exist at the registered path. Then build the snapshot that the
// approvers see, and its SHA-256.
const crypto = require('crypto');
const c = $('Check request').first().json;
const r = $input.first().json;              // full response: statusCode, body
const stop = (reason) => [{ json: { valid: false, reason, binding_id: c.binding_id, notify: c.requester } }];
if (r.statusCode !== 200) return stop(`Keycloak group ${c.b.keycloak_group_path} was not found (HTTP ${r.statusCode})`);
if (r.body.path !== c.b.keycloak_group_path) return stop(`Keycloak returned ${r.body.path}, the registry expects ${c.b.keycloak_group_path}`);

const b = c.b;
const snapshot = {
  schema_version: 2,
  request_id: $execution.id,
  request_type: c.request_type,
  requester: c.requester,
  binding_id: c.binding_id,
  app_id: b.app_id, workload_key: b.workload_key, environment: b.environment,
  cluster_id: b.cluster_id, k8s_namespace: b.k8s_namespace,
  service_account: b.service_account, secret_key: b.secret_key,
  keycloak_group: { id: r.body.id, path: r.body.path, name: r.body.name },
  owner_approver: b.owner_email,
  security_reviewer: c.prod ? b.security_email : '',
  justification: c.justification,
};
const canonical = (v) => Array.isArray(v) ? '[' + v.map(canonical).join(',') + ']'
  : (v && typeof v === 'object') ? '{' + Object.keys(v).sort().map(k => JSON.stringify(k) + ':' + canonical(v[k])).join(',') + '}'
  : JSON.stringify(v);
const sha256 = crypto.createHash('sha256').update(canonical(snapshot)).digest('hex');

const summary = [
  `Request:      ${c.request_type} ${c.binding_id} (request id ${$execution.id})`,
  `Requester:    ${c.requester}`,
  `Environment:  ${b.environment}`,
  `Secret:       kv/apps/${b.app_id}/${b.workload_key}/${b.secret_key}`,
  `People:       members of Keycloak group ${r.body.path} may create, read and update it`,
  `Workload:     ServiceAccount ${b.k8s_namespace}/${b.service_account} on cluster ${b.cluster_id} may read it`,
  `Approvers:    owner ${b.owner_email}` + (c.prod ? `, security ${b.security_email}` : ' (nonprod: no security review)'),
  `Justification: ${c.justification}`,
  ``,
  `Snapshot SHA-256: ${sha256}`,
].join('\n');
return [{ json: { valid: true, snapshot, sha256, summary } }];
