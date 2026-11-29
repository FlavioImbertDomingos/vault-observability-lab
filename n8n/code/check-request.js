// Validate the form against the binding registry (read from Vault KV).
// Output: valid true/false. A rejection goes to the requester only if they are a listed
// requester for some binding; otherwise to the platform team, so the form cannot be used
// to send mail to arbitrary addresses.
const crypto = require('crypto');
const PLATFORM = 'platform@vault-lab.local';
const f = $('Request form').first().json;
const reg = $('Read registry').first().json.data.data;
const email = String(f['Your email'] || '').trim().toLowerCase();
const key = String(f['Binding'] || '');
const listed = Object.values(reg).some(b => (b.requester_emails || []).map(e => e.toLowerCase()).includes(email));
const stop = (reason) => [{ json: { valid: false, reason, binding_id: key, notify: listed ? email : PLATFORM } }];

const b = reg[key];
if (!b) return stop(`Unknown binding ${key}`);
if (!b.active) return stop(`Binding ${key} is not active`);
const dns = /^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$/;
for (const k of ['app_id', 'workload_key', 'cluster_id', 'k8s_namespace', 'service_account', 'secret_key']) {
  if (!dns.test(b[k] || '')) return stop(`Registry value ${k} is not a DNS label; fix the registry`);
}
if (!['prod', 'nonprod'].includes(b.environment)) return stop('Registry environment must be prod or nonprod');
if (!(b.requester_emails || []).map(e => e.toLowerCase()).includes(email)) {
  return stop(`${email} is not allowed to request changes to ${key}`);
}
const prod = b.environment === 'prod';
const owner = String(b.owner_email || '').toLowerCase();
const security = String(b.security_email || '').toLowerCase();
if (!owner || (prod && !security)) return stop('The registry must name an owner, and a security reviewer for prod');
const people = prod ? [email, owner, security] : [email, owner];
if (new Set(people).size !== people.length) return stop(`Requester, owner and security reviewer must be different people (${people.join(', ')})`);

const justification = String(f['Justification'] || '').trim();
if (justification.length < 20) return stop('The justification is too short: say why the access is needed and who rotates the credential');
if (/(api[_-]?key|secret|password|token)\s*[:=]\s*\S{6,}|[A-Za-z0-9+\/_-]{32,}|-----BEGIN/i.test(justification)) {
  return stop('The justification looks like it contains a credential. Remove it, then rotate that credential.');
}
const box = f['Credential owner'];
if (!Array.isArray(box) || box.length === 0) return stop('Confirm the credential owner checkbox');
const requestType = String(f['Request type'] || '').toLowerCase();
if (!['onboard', 'offboard'].includes(requestType)) return stop('Request type must be Onboard or Offboard');

return [{ json: {
  valid: true, requester: email, binding_id: key, request_type: requestType, b, prod, justification,
  registry_sha256: crypto.createHash('sha256').update(JSON.stringify(b)).digest('hex'),
} }];
