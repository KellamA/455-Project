#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
validate_credentials() {
    local dir=$1 file address cert_public key_public authorized
    for file in ca.pem web.pem web.key admin admin.pub ssh_host_ed25519_key; do
        [[ -f $dir/$file && -s $dir/$file ]] || { echo "Missing credential: $dir/$file" >&2; return 1; }
    done

    openssl verify -purpose sslserver -verify_hostname web -CAfile "$dir/ca.pem" "$dir/web.pem"
    for address in 10.10.0.30 10.10.20.10; do
        openssl verify -purpose sslserver -verify_ip "$address" -CAfile "$dir/ca.pem" "$dir/web.pem"
    done
    cert_public=$(openssl x509 -in "$dir/web.pem" -pubkey -noout)
    key_public=$(openssl pkey -in "$dir/web.key" -passin pass: -pubout)
    [[ $cert_public == "$key_public" ]] || { echo "Web key does not match certificate" >&2; return 1; }

    # Compare the algorithm and key material independently of SSH key comments.
    key_public=$(ssh-keygen -y -P '' -f "$dir/admin")
    authorized=$(awk '{print $1, $2}' "$dir/admin.pub")
    [[ $(awk '{print $1, $2}' <<< "$key_public") == "$authorized" ]] || {
        echo "Admin key does not match authorized public key" >&2
        return 1
    }
    ssh-keygen -y -P '' -f "$dir/ssh_host_ed25519_key" >/dev/null
}

# Publish the complete set together. Never replace an existing trust root.
if [[ -e secrets ]]; then
    validate_credentials secrets
    exit
fi
stage=$(mktemp -d ./.keys.XXXXXXXX)
trap 'rm -rf "$stage"' EXIT
openssl req -x509 -newkey rsa:3072 -nodes -days 365 -sha256 \
    -subj '/CN=CptS 455 lab CA' -addext 'basicConstraints=critical,CA:TRUE' \
    -addext 'keyUsage=critical,keyCertSign,cRLSign' -keyout "$stage/ca.key" -out "$stage/ca.pem"
openssl req -new -newkey rsa:2048 -nodes -subj '/CN=web' \
    -keyout "$stage/web.key" -out "$stage/web.csr"
openssl x509 -req -in "$stage/web.csr" -CA "$stage/ca.pem" -CAkey "$stage/ca.key" \
    -CAcreateserial -days 180 -sha256 -out "$stage/web.pem" -extfile <(cat <<'EXT'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=DNS:web,IP:10.10.0.30,IP:10.10.20.10
EXT
)
for key in admin ssh_host_ed25519_key; do
    ssh-keygen -q -t ed25519 -N '' -C "$key" -f "$stage/$key"
done
rm "$stage/ca.key" "$stage/web.csr" "$stage/ca.srl"
validate_credentials "$stage"
mv -T "$stage" secrets
