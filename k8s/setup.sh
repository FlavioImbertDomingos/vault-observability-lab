#!/usr/bin/env bash
# ./lab.sh k8s up: a kind cluster wired to the lab's Vault.
#   1. kind cluster vault-lab-01 (Kubernetes in Docker containers)
#   2. the Vault containers join kind's Docker network
#   3. a reviewer ServiceAccount; Vault's auth/k8s-lab-01 calls TokenReview with its token
#   4. the Vault Agent Injector (Helm), pointed at Vault outside the cluster
# Safe to run again, and needed again if the Vault containers were recreated (new IP).
set -euo pipefail
CLUSTER=${KIND_CLUSTER:-vault-lab-01}
CTX="kind-$CLUSTER"
K="kubectl --context $CTX"
for t in kind kubectl helm; do
  command -v "$t" >/dev/null || { echo "$t is not installed. On macOS: brew install kind kubectl helm"; exit 1; }
done

if ! kind get clusters 2>/dev/null | grep -qx "$CLUSTER"; then
  kind create cluster --name "$CLUSTER" --wait 120s
fi

echo "Joining the Vault containers to the kind network:"
for s in vault-1 vault-2 vault-3; do
  c=$(docker compose ps -q "$s")
  [ -n "$c" ] || { echo "  $s is not running. Start the lab first: ./lab.sh core"; exit 1; }
  docker network connect kind "$c" 2>/dev/null && echo "  $s connected" || echo "  $s already connected"
done
VAULT_IP=$(docker inspect -f '{{with index .NetworkSettings.Networks "kind"}}{{.IPAddress}}{{end}}' "$(docker compose ps -q vault-1)")
echo "  vault-1 on the kind network: $VAULT_IP"

echo "Reviewer identity (vault/vault-auth, ClusterRole system:auth-delegator):"
$K create namespace vault --dry-run=client -o yaml | $K apply -f - >/dev/null
$K -n vault create serviceaccount vault-auth --dry-run=client -o yaml | $K apply -f - >/dev/null
$K create clusterrolebinding vault-auth-delegator --clusterrole=system:auth-delegator \
  --serviceaccount=vault:vault-auth --dry-run=client -o yaml | $K apply -f - >/dev/null
$K apply -f - >/dev/null <<YAML
apiVersion: v1
kind: Secret
metadata:
  name: vault-auth-token
  namespace: vault
  annotations: { kubernetes.io/service-account.name: vault-auth }
type: kubernetes.io/service-account-token
YAML
for i in $(seq 1 30); do
  REVIEWER=$($K -n vault get secret vault-auth-token -o jsonpath='{.data.token}' 2>/dev/null | base64 -d)
  [ -n "$REVIEWER" ] && break; sleep 1
done
CA=$($K config view --raw --minify -o jsonpath='{.clusters[0].cluster.certificate-authority-data}' | base64 -d)

echo "Vault auth/k8s-lab-01:"
ROOT=$(./lab.sh token)
docker compose exec -T -e VAULT_TOKEN="$ROOT" vault-1 sh -c \
  'vault auth list -format=json | grep -q "\"k8s-lab-01/\"" || vault auth enable -path=k8s-lab-01 kubernetes' >/dev/null
docker compose exec -T -e VAULT_TOKEN="$ROOT" -e CA="$CA" -e REVIEWER="$REVIEWER" vault-1 sh -c \
  "vault write auth/k8s-lab-01/config kubernetes_host=https://$CLUSTER-control-plane:6443 \
     kubernetes_ca_cert=\"\$CA\" token_reviewer_jwt=\"\$REVIEWER\" disable_local_ca_jwt=true" >/dev/null
echo "  kubernetes_host=https://$CLUSTER-control-plane:6443 (Vault reaches it by container name)"

echo "Vault Agent Injector:"
helm repo add hashicorp https://helm.releases.hashicorp.com >/dev/null 2>&1 || true
helm repo update hashicorp >/dev/null
helm upgrade --install vault hashicorp/vault --kube-context "$CTX" -n vault \
  --set server.enabled=false --set injector.enabled=true \
  --set global.externalVaultAddr="http://$VAULT_IP:8200" --wait >/dev/null
echo "  injector running, Agents talk to http://$VAULT_IP:8200"
$K -n vault get pods
echo
echo "Next: request access with the n8n form (./lab.sh n8n up), have an editor write api_key,"
echo "then: ./lab.sh k8s demo"
