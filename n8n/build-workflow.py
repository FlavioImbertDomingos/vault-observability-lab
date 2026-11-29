#!/usr/bin/env python3
"""Generates n8n/vault-onboarding.workflow.json (the file ./lab.sh n8n up imports).
Edit this script, not the JSON, then run: python3 n8n/build-workflow.py
The Code nodes' JavaScript lives in n8n/code/*.js."""
import json
import os
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
VAULT = "http://vault-1:8200/v1"
KC = "http://keycloak:8180"
FROM = "onboarding@vault-lab.local"
PLATFORM = "platform@vault-lab.local"

CRED = {
    "approle": {"httpCustomAuth": {"id": "labvaultapprole1", "name": "Vault AppRole n8n-onboarding"}},
    "keycloak": {"httpBasicAuth": {"id": "labkeycloakcli01", "name": "Keycloak vault-onboarding client"}},
    "smtp": {"smtp": {"id": "labmailpitsmtp01", "name": "Mailpit SMTP"}},
}

nodes, connections = [], {}


def code(name):
    with open(os.path.join(HERE, "code", name)) as f:
        return f.read()


def add(name, type_, version, params, pos, creds=None, **extra):
    n = {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "vault-lab-n8n-" + name)), "name": name,
         "type": type_, "typeVersion": version, "position": pos, "parameters": params}
    if creds:
        n["credentials"] = CRED[creds]
    n.update(extra)
    nodes.append(n)
    return name


def link(src, dst, out=0):
    c = connections.setdefault(src, {"main": []})["main"]
    while len(c) <= out:
        c.append([])
    c[out].append({"node": dst, "type": "main", "index": 0})


def token(node):
    return {"name": "X-Vault-Token", "value": "={{ $('%s').first().json.auth.client_token }}" % node}


def http(name, pos, method, url, creds=None, headers=None, body=None, form=None, full=False):
    p = {"method": method, "url": url, "options": {}}
    if creds:
        p["authentication"] = "genericCredentialType"
        p["genericAuthType"] = list(CRED[creds])[0]
    if headers:
        p["sendHeaders"] = True
        p["headerParameters"] = {"parameters": headers}
    if body is not None:
        p["sendBody"] = True
        p["specifyBody"] = "json"
        p["jsonBody"] = body
    if form:
        p["sendBody"] = True
        p["contentType"] = "form-urlencoded"
        p["bodyParameters"] = {"parameters": [{"name": k, "value": v} for k, v in form.items()]}
    if full:
        p["options"] = {"response": {"response": {"fullResponse": True, "neverError": True}}}
    return add(name, "n8n-nodes-base.httpRequest", 4.2, p, pos, creds)


def if_true(name, pos, expr):
    return add(name, "n8n-nodes-base.if", 2.2, {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
            "conditions": [{"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, name)), "leftValue": expr,
                            "rightValue": "", "operator": {"type": "boolean", "operation": "true",
                                                           "singleValue": True}}],
            "combinator": "and"},
        "options": {}}, pos)


def js(name, pos, file):
    return add(name, "n8n-nodes-base.code", 2, {"jsCode": code(file)}, pos)


def mail(name, pos, to, subject, text):
    return add(name, "n8n-nodes-base.emailSend", 2.1, {
        "fromEmail": FROM, "toEmail": to, "subject": subject, "emailFormat": "text", "text": text,
        "options": {"appendAttribution": False}}, pos, "smtp", webhookId=str(uuid.uuid5(uuid.NAMESPACE_DNS, name)))


def approval(name, pos, to, subject, message, approve, decline, hours=24):
    return add(name, "n8n-nodes-base.emailSend", 2.1, {
        "operation": "sendAndWait", "fromEmail": FROM, "toEmail": to, "subject": subject,
        "message": message, "responseType": "approval",
        "approvalOptions": {"values": {"approvalType": "double", "approveLabel": approve,
                                       "disapproveLabel": decline}},
        "options": {"appendAttribution": False,
                    "limitWaitTime": {"values": {"limitType": "afterTimeInterval",
                                                 "resumeAmount": hours, "resumeUnit": "hours"}}}},
        pos, "smtp", webhookId=str(uuid.uuid5(uuid.NAMESPACE_DNS, name)))


X = lambda i: 240 * i  # noqa: E731

# ------------------------------------------------------------------ intake and validation
form = add("Request form", "n8n-nodes-base.formTrigger", 2.2, {
    "formTitle": "Onboard an application to Vault",
    "formDescription": "Pick a registered binding. Never paste a credential into this form.",
    "formFields": {"values": [
        {"fieldLabel": "Your email", "fieldType": "email", "requiredField": True},
        {"fieldLabel": "Binding", "fieldType": "dropdown", "requiredField": True,
         "fieldOptions": {"values": [{"option": "app-10427-settlement-prod-vendor-api"},
                                     {"option": "app-20001-orders-nonprod-vendor-api"}]}},
        {"fieldLabel": "Request type", "fieldType": "dropdown", "requiredField": True,
         "fieldOptions": {"values": [{"option": "Onboard"}, {"option": "Offboard"}]}},
        {"fieldLabel": "Justification", "fieldType": "textarea", "requiredField": True,
         "placeholder": "Why the access is needed and who rotates the credential"},
        {"fieldLabel": "Credential owner", "fieldType": "checkbox", "requiredField": True,
         "fieldOptions": {"values": [{"option": "I confirm the credential owner in the registry rotates this credential at the vendor"}]}},
    ]},
    "responseMode": "onReceived",
    "options": {"path": "vault-onboarding", "appendAttribution": False, "buttonLabel": "Submit request",
                "respondWithOptions": {"values": {"respondWith": "text", "formSubmittedText":
                    "Request received. If it passes validation you will get an email asking you to confirm it."}}},
}, [0, 300], webhookId="vault-onboarding-form")

login1 = http("Vault login (validate)", [X(1), 300], "POST", VAULT + "/auth/approle/login", creds="approle")
reg1 = http("Read registry", [X(2), 300], "GET", VAULT + "/kv/data/platform/onboarding-bindings",
            headers=[token(login1)])
chk = js("Check request", [X(3), 300], "check-request.js")
ok1 = if_true("Request valid?", [X(4), 300], "={{ $json.valid }}")
kct = http("Keycloak token", [X(5), 200], "POST", KC + "/realms/lab/protocol/openid-connect/token",
           creds="keycloak", form={"grant_type": "client_credentials"})
kcg = http("Keycloak group", [X(6), 200], "GET",
           "=" + KC + "/admin/realms/lab/group-by-path{{ $('Check request').first().json.b.keycloak_group_path }}",
           headers=[{"name": "Authorization", "value": "=Bearer {{ $json.access_token }}"}], full=True)
grp = js("Check group and snapshot", [X(7), 200], "check-group.js")
ok2 = if_true("Group valid?", [X(8), 200], "={{ $json.valid }}")

for a, b in [(form, login1), (login1, reg1), (reg1, chk), (chk, ok1), (kct, kcg), (kcg, grp), (grp, ok2)]:
    link(a, b)
link(ok1, kct, 0)

# ------------------------------------------------------------------ approvals
SNAP = "={{ $('Check group and snapshot').first().json.summary }}"
conf = approval("Requester confirms", [X(9), 100], "={{ $('Check request').first().json.requester }}",
                "=Confirm your Vault request: {{ $('Check request').first().json.binding_id }}",
                "=You (or someone using your address) asked for this. Confirm it was you.\n\n" + SNAP[1:],
                "Yes, I sent this", "No, this was not me")
ok3 = if_true("Confirmed?", [X(10), 100], "={{ $json.data.approved }}")
own = approval("Owner approval", [X(11), 0], "={{ $('Check request').first().json.b.owner_email }}",
               "=Approve Vault access: {{ $('Check request').first().json.binding_id }}",
               "=You are the application owner. Approve only if this access is needed.\n\n" + SNAP[1:],
               "Approve", "Decline")
ok4 = if_true("Owner approved?", [X(12), 0], "={{ $json.data.approved }}")
isprod = if_true("Production?", [X(13), -100], "={{ $('Check request').first().json.prod }}")
sec = approval("Security approval", [X(14), -200], "={{ $('Check request').first().json.b.security_email }}",
               "=Security review, production Vault access: {{ $('Check request').first().json.binding_id }}",
               "=The owner approved. Production needs a second, independent approval.\n\n" + SNAP[1:],
               "Approve", "Decline")
ok5 = if_true("Security approved?", [X(15), -200], "={{ $json.data.approved }}")

link(ok2, conf, 0)
link(conf, ok3)
link(ok3, own, 0)
link(own, ok4)
link(ok4, isprod, 0)
link(isprod, sec, 0)
link(sec, ok5)

# ------------------------------------------------------------------ provisioning
login2 = http("Vault login (provision)", [X(16), -100], "POST", VAULT + "/auth/approle/login", creds="approle")
reg2 = http("Re-read registry", [X(17), -100], "GET", VAULT + "/kv/data/platform/onboarding-bindings",
            headers=[token(login2)])
ren = js("Recheck and render", [X(18), -100], "render.js")
ok6 = if_true("Still valid?", [X(19), -100], "={{ $json.ok }}")
onb = if_true("Onboard?", [X(20), -200], "={{ $json.request_type === 'onboard' }}")
link(ok5, login2, 0)
link(isprod, login2, 1)          # nonprod: no security approval
link(login2, reg2)
link(reg2, ren)
link(ren, ok6)
link(ok6, onb, 0)

R = "$('Recheck and render').first().json"
T = [token(login2)]
p1 = http("Write editors policy", [X(21), -300], "PUT", "=" + VAULT + "/sys/policies/acl/{{ %s.editors_policy }}" % R,
          headers=T, body="={{ JSON.stringify({ policy: %s.editors_hcl }) }}" % R)
p2 = http("Write runtime policy", [X(22), -300], "PUT", "=" + VAULT + "/sys/policies/acl/{{ %s.runtime_policy }}" % R,
          headers=T, body="={{ JSON.stringify({ policy: %s.runtime_hcl }) }}" % R)
p3 = http("Find OIDC mount", [X(23), -300], "GET", VAULT + "/sys/auth", headers=T)
p4 = http("Create or update group", [X(24), -300], "POST", "=" + VAULT + "/identity/group/name/{{ %s.group }}" % R,
          headers=T, body="={{ JSON.stringify({ type: 'external', policies: [%s.editors_policy], metadata: %s.metadata }) }}" % (R, R))
p5 = http("Read group", [X(25), -300], "GET", "=" + VAULT + "/identity/group/name/{{ %s.group }}" % R, headers=T)
p6 = if_true("Alias missing?", [X(26), -300], "={{ !$json.data.alias || $json.data.alias.name !== %s.group }}" % R)
p7 = http("Create group alias", [X(27), -400], "POST", VAULT + "/identity/group-alias", headers=T,
          body="={{ JSON.stringify({ name: %s.group, canonical_id: $('Read group').first().json.data.id, "
               "mount_accessor: $('Find OIDC mount').first().json.data['oidc/'].accessor }) }}" % R)
p8 = http("Write Kubernetes role", [X(28), -300], "POST", "=" + VAULT + "/auth/k8s-{{ %s.cluster_id }}/role/{{ %s.k8s_role }}" % (R, R),
          headers=T, body="={{ JSON.stringify(%s.k8s_role_body) }}" % R)
done = mail("Email: access ready", [X(29), -300],
            "={{ %s.requester }}, {{ %s.owner }}" % (R, R),
            "=Vault access ready: {{ %s.binding_id }}" % R, "={{ %s.done_text }}" % R)
for a, b in [(p1, p2), (p2, p3), (p3, p4), (p4, p5), (p5, p6), (p7, p8), (p8, done)]:
    link(a, b)
link(onb, p1, 0)
link(p6, p7, 0)
link(p6, p8, 1)

o1 = http("Delete Kubernetes role", [X(21), -100], "DELETE", "=" + VAULT + "/auth/k8s-{{ %s.cluster_id }}/role/{{ %s.k8s_role }}" % (R, R), headers=T)
o2 = http("Delete group", [X(22), -100], "DELETE", "=" + VAULT + "/identity/group/name/{{ %s.group }}" % R, headers=T)
o3 = http("Delete editors policy", [X(23), -100], "DELETE", "=" + VAULT + "/sys/policies/acl/{{ %s.editors_policy }}" % R, headers=T)
o4 = http("Delete runtime policy", [X(24), -100], "DELETE", "=" + VAULT + "/sys/policies/acl/{{ %s.runtime_policy }}" % R, headers=T)
gone = mail("Email: access removed", [X(25), -100], "={{ %s.requester }}, {{ %s.owner }}" % (R, R),
            "=Vault access removed: {{ %s.binding_id }}" % R, "={{ %s.offboard_text }}" % R)
link(onb, o1, 1)
for a, b in [(o1, o2), (o2, o3), (o3, o4), (o4, gone)]:
    link(a, b)

# ------------------------------------------------------------------ stop paths
stop = mail("Email: request stopped", [X(12), 500], "={{ $json.notify }}",
            "=Vault request stopped: {{ $json.binding_id || 'unknown binding' }}",
            "=The request was stopped.\n\nReason: {{ $json.reason }}\n\nRequest id: {{ $execution.id }}")
reasons = [
    (ok1, "Reason: invalid", [X(5), 450], None, None),
    (ok2, "Reason: group check", [X(9), 350], None, None),
    (ok3, "Reason: requester denied", [X(11), 250], "'%s'" % PLATFORM,
     "The requester said they did not send this request, or did not confirm it in time."),
    (ok4, "Reason: owner declined", [X(13), 150], "c.requester", "The application owner declined, or did not answer in time."),
    (ok5, "Reason: security declined", [X(16), 50], "c.requester", "Security declined, or did not answer in time."),
    (ok6, "Reason: changed", [X(20), 50], None, None),
]
for src, name, pos, notify, text in reasons:
    if text is None:   # the Code node before the IF already set notify and reason
        jscode = "return [{ json: { ...$json } }];"
    else:
        jscode = ("const c = $('Check request').first().json;\n"
                  "return [{ json: { notify: %s, binding_id: c.binding_id, reason: %s } }];" % (notify, json.dumps(text)))
    add(name, "n8n-nodes-base.code", 2, {"jsCode": jscode}, pos)
    link(src, name, 1)
    link(name, stop)

# --------------------------------------------------------------- layout: one row per stage
ROWS = [
    ["Request form", "Vault login (validate)", "Read registry", "Check request", "Request valid?",
     "Keycloak token", "Keycloak group", "Check group and snapshot", "Group valid?"],
    ["Requester confirms", "Confirmed?", "Owner approval", "Owner approved?", "Production?",
     "Security approval", "Security approved?"],
    ["Vault login (provision)", "Re-read registry", "Recheck and render", "Still valid?", "Onboard?",
     "Write editors policy", "Write runtime policy", "Find OIDC mount", "Create or update group",
     "Read group", "Alias missing?", "Create group alias", "Write Kubernetes role", "Email: access ready"],
    [None, None, None, None, None, "Delete Kubernetes role", "Delete group", "Delete editors policy",
     "Delete runtime policy", "Email: access removed"],
    ["Reason: invalid", "Reason: group check", "Reason: requester denied", "Reason: owner declined",
     "Reason: security declined", "Reason: changed", "Email: request stopped"],
]
pos = {}
for r, row in enumerate(ROWS):
    for c, name in enumerate(row):
        if name:
            pos[name] = [c * 220, r * 220]
for n in nodes:
    n["position"] = pos[n["name"]]
notes = [("Intake and validation: registry in Vault KV, Keycloak group lookup", 0),
         ("Approvals by email: requester confirms, owner, security (prod only)", 1),
         ("Provisioning with the n8n-onboarding AppRole (names limited to app-*)", 2),
         ("Offboarding", 3), ("Stop paths: one email with the reason", 4)]
for i, (text, r) in enumerate(notes):
    nodes.append({"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "note" + str(i))), "name": "Note %d" % (i + 1),
                  "type": "n8n-nodes-base.stickyNote", "typeVersion": 1,
                  "position": [-60, r * 220 - 70], "parameters": {"content": "## " + text,
                  "height": 200, "width": 220 * (len(ROWS[r]) + 0) + 40, "color": 7}})

wf = {
    "name": "Vault onboarding",
    "nodes": nodes,
    "connections": connections,
    "settings": {"executionOrder": "v1", "saveDataSuccessExecution": "all", "saveDataErrorExecution": "all"},
    "pinData": {},
    "active": False,
    "id": "vaultonboarding1",
    "tags": [],
}
out = os.path.join(HERE, "vault-onboarding.workflow.json")
with open(out, "w") as f:
    json.dump(wf, f, indent=2)
print(f"{out}: {len(nodes)} nodes")
