#!/bin/bash
# Create the Vault onboarding groups, test users and the onboarding service account
# in the lab realm. Runs inside the Keycloak container:
#   docker compose exec -T keycloak bash -s < n8n/keycloak-groups.sh   (./lab.sh n8n up does this)
# Safe to run again: each step checks first. Keycloak keeps its data inside the
# container, so run it again after ./lab.sh oidc down / up.
set -euo pipefail
KC=/opt/keycloak/bin/kcadm.sh
PORT=${KEYCLOAK_PORT:-8180}
REALM=lab
ONBOARDING_SECRET=${ONBOARDING_CLIENT_SECRET:-onboarding-lab-secret}

$KC config credentials --server "http://localhost:$PORT" --realm master \
  --user admin --password "${KC_BOOTSTRAP_ADMIN_PASSWORD:-admin}" >/dev/null 2>&1

pick() {   # pick <name>: reads "id,name" lines and prints the id whose name matches exactly
  local id name
  while IFS=, read -r id name; do [ "$name" = "$1" ] && { echo "$id"; return; }; done
  return 0
}

group_id() {   # group_id <name> [parent id]: prints the id of a top-level group or a child group
  if [ -z "${2:-}" ]; then
    $KC get groups -r $REALM -q "search=$1" -q exact=true --fields id,name --format csv --noquotes | pick "$1"
  else
    $KC get "groups/$2/children" -r $REALM --fields id,name --format csv --noquotes | pick "$1"
  fi
}

ensure_group() {   # ensure_group <name> [parent id] [description]
  local id; id=$(group_id "$1" "${2:-}")
  if [ -z "$id" ]; then
    if [ -z "${2:-}" ]; then
      $KC create groups -r $REALM -s name="$1" -s "attributes.description=[\"${3:-}\"]" >/dev/null 2>&1
    else
      $KC create "groups/$2/children" -r $REALM -s name="$1" -s "attributes.description=[\"${3:-}\"]" >/dev/null 2>&1
    fi
    id=$(group_id "$1" "${2:-}")
    echo "  created group ${1}" >&2
  fi
  echo "$id"
}

ensure_user() {   # ensure_user <username> <password> <first> <last>; always (re)sets the lab password
  if [ -z "$($KC get users -r $REALM -q "username=$1" -q exact=true --fields id --format csv --noquotes)" ]; then
    $KC create users -r $REALM -s username="$1" -s enabled=true -s emailVerified=true \
      -s email="$1@vault-lab.local" -s firstName="$3" -s lastName="$4" >/dev/null 2>&1
    echo "  created user $1"
  fi
  $KC set-password -r $REALM --username "$1" --new-password "$2"
}

join() {   # join <username> <group id>
  local uid; uid=$($KC get users -r $REALM -q "username=$1" -q exact=true --fields id --format csv --noquotes)
  $KC update "users/$uid/groups/$2" -r $REALM -s realm=$REALM -s userId="$uid" -s groupId="$2" -n
}

echo "Groups"
# A parent group keeps the onboarding groups together in the admin console. The token
# mapper in this lab has "full group path" off, so the claim carries only the child
# name: each child name must be unique across the realm.
PARENT=$(ensure_group vault-apps "" "Groups that grant access to application secrets in Vault")
EDITORS=$(ensure_group app-10427-settlement-prod-editors "$PARENT" \
  "APP-10427 settlement prod: may edit kv/apps/app-10427/settlement/vendor-api")
ORDERS=$(ensure_group app-20001-orders-nonprod-editors "$PARENT" \
  "APP-20001 orders nonprod: may edit kv/apps/app-20001/orders/vendor-api")

echo "Users"
ensure_user alice alice-pass Alice Editor     # settlement editor
ensure_user bob   bob-pass   Bob   Orders     # editor of another app
join alice "$EDITORS"
join bob   "$ORDERS"
echo "  alice -> app-10427-settlement-prod-editors, bob -> app-20001-orders-nonprod-editors"

echo "Onboarding service account"
# The n8n workflow (the role Microsoft Graph plays in the ServiceNow design) looks
# up groups with a client-credentials token. The client gets two read-only roles from
# realm-management: query-groups and view-users. It cannot change anything.
if [ -z "$($KC get clients -r $REALM -q clientId=vault-onboarding --fields id --format csv --noquotes)" ]; then
  $KC create clients -r $REALM -s clientId=vault-onboarding -s name="Vault onboarding intake" \
    -s publicClient=false -s serviceAccountsEnabled=true -s standardFlowEnabled=false \
    -s directAccessGrantsEnabled=false -s clientAuthenticatorType=client-secret \
    -s secret="$ONBOARDING_SECRET" >/dev/null 2>&1
  $KC add-roles -r $REALM --uusername service-account-vault-onboarding \
    --cclientid realm-management --rolename query-groups --rolename view-users
  echo "  created client vault-onboarding (roles: query-groups, view-users)"
fi
echo "Done."
