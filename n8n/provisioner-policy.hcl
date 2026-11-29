# Policy for the n8n onboarding workflow (AppRole n8n-onboarding).
# It can create objects named app-* and nothing else. Two limits Vault cannot enforce:
#   - the CONTENT of an app-* policy (it could write path "*" into one)
#   - which group an alias points at (canonical_id is in the request body)
# so whoever controls this workflow controls those. See docs/n8n-onboarding.md.

# binding registry, loaded from n8n/bindings.json by ./lab.sh n8n up (read only here)
path "kv/data/platform/onboarding-bindings" { capabilities = ["read"] }

path "sys/policies/acl/app-*"   { capabilities = ["create", "read", "update", "delete"] }
path "identity/group/name/app-*" { capabilities = ["create", "read", "update", "delete"] }
path "identity/group-alias"      { capabilities = ["create", "update"] }
path "identity/group-alias/id/*" { capabilities = ["read"] }
path "sys/auth"                  { capabilities = ["read"] }      # find the OIDC mount accessor
path "auth/k8s-lab-01/role/app-*" { capabilities = ["create", "read", "update", "delete"] }
