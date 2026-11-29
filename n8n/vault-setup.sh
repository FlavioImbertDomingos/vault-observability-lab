#!/bin/sh
# Vault side of ./lab.sh n8n up. Runs inside vault-1 with a root token (VAULT_TOKEN);
# lab.sh copies provisioner-policy.hcl to /tmp first.
# Safe to run again.
set -eu
if vault secrets list -format=json | grep -q '"kv/"'; then
  # an older exercise may have left kv/ as KV version 1; the workflow and policies use kv/data/...
  if ! vault read -format=json sys/mounts/kv | grep -q '"version": *"2"'; then
    echo "ERROR: kv/ exists but is KV version 1. Upgrade it: vault kv enable-versioning kv/ (keeps the data)" >&2
    exit 1
  fi
else
  vault secrets enable -path=kv -version=2 -description="Application secrets" kv
fi
vault auth list -format=json | grep -q '"k8s-lab-01/"' || vault auth enable -path=k8s-lab-01 -description="kind cluster vault-lab-01" kubernetes
vault policy write onboarding-provisioner /tmp/provisioner-policy.hcl >/dev/null
vault auth list -format=json | grep -q '"approle/"' || vault auth enable approle
vault write auth/approle/role/n8n-onboarding \
  token_policies=onboarding-provisioner token_ttl=10m token_max_ttl=15m \
  secret_id_ttl=0 secret_id_num_uses=0 >/dev/null
# one SecretID at a time: destroy the old ones before issuing a new one
for a in $(vault list -format=json auth/approle/role/n8n-onboarding/secret-id 2>/dev/null | grep -oE '[0-9a-f-]{36}'); do
  vault write auth/approle/role/n8n-onboarding/secret-id-accessor/destroy secret_id_accessor="$a" >/dev/null
done
echo "role_id=$(vault read -field=role_id auth/approle/role/n8n-onboarding/role-id)"
echo "secret_id=$(vault write -f -field=secret_id auth/approle/role/n8n-onboarding/secret-id)"
