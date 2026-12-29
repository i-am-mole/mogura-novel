# Called by review_reader.py with bash -c. Never source the user's shell profile.
set -euo pipefail
umask 077
[[ $(uname -m) == x86_64 && $EUID != 0 && $(uname -r) == *WSL2* ]]
cache="$HOME/.cache/mogura-reader/0.180.0-jammy-3"
check() {
    (
        cd "$1"
        sha256sum --check --status <<'HASH'
bf6cf3d4456665f5d80c14eb79a76e0ce87b39a0883e614a161658b4ec33492c  bwrap
046cfe6da4cb02263537141873d63f8a7b457062aabc4a47d99a08c37ccec51b  codex
HASH
    )
}
if [[ $1 == install ]]; then
    if [[ ! -d $cache ]]; then
        mkdir -p "$(dirname "$cache")"
        cd "$(dirname "$cache")"
        stage=$(mktemp -d ./setup.XXXXXXXX)
        trap 'rm -rf -- "$stage"' EXIT
        (
            cd "$stage"
            curl --proto '=https' --proto-redir '=https' -fsSL --retry 2 --max-time 240 \
                https://security.ubuntu.com/ubuntu/pool/main/b/bubblewrap/bubblewrap_0.6.1-1ubuntu0.3_amd64.deb -o b.deb
            curl --proto '=https' --proto-redir '=https' -fsSL --retry 2 --max-time 240 \
                https://github.com/openai/codex/releases/download/rust-v0.180.0/codex-x86_64-unknown-linux-musl.tar.gz -o cli.tgz
            sha256sum --check --status <<'HASH'
5e71d014a798f154f0bf569f7b3b580b6506ddc3981fadbe8c7947c9bb8ea008  cli.tgz
706763714e5d19fc7ab2572a6418506e3a4a5d5960e99309707b58117e6b40cb  b.deb
HASH
            dpkg-deb -x b.deb .
            tar -xzf cli.tgz codex-x86_64-unknown-linux-musl
            install -m 700 -D usr/bin/bwrap bin/bwrap
            install -m 700 codex-x86_64-unknown-linux-musl bin/codex
            check bin
            mv -T bin "$cache"
        )
    fi
    check "$cache"
    echo "reader binaries verified"
    exit
fi

check "$cache"
dir=$(mktemp -d /tmp/mogura-reader.XXXXXXXX)
cd "$dir"
cleanup() {
    if [[ -n $pid ]]; then kill "$pid" 2>/dev/null || true; fi
    cd /tmp
    rm -rf -- "$dir"
}
pid=
trap cleanup EXIT
# Outside the namespace only these test files and the fixed-destination relay exist here.
cat /proc/sys/kernel/random/uuid > future.md
cat /proc/sys/kernel/random/uuid > settei.md
test -s "$dir/future.md" && test -s "$dir/settei.md" || exit 1
/usr/bin/perl -e "$3" outside </dev/null >&2 &
pid=$!
for i in {1..100}; do [[ -S gateway.sock ]] && break; sleep .03; done
[[ -S gateway.sock ]]
exec 3< <(printf %s "$2" | base64 -d)
"$cache/bwrap" --unshare-all --die-with-parent --new-session --cap-drop ALL \
    --ro-bind /usr/bin /usr/bin --ro-bind /usr/lib /usr/lib --ro-bind /usr/share/perl /usr/share/perl \
    --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib/x86_64-linux-gnu /lib64 \
    --ro-bind /etc/ssl/certs/ca-certificates.crt /ca.pem \
    --ro-bind "$cache/bwrap" /opt/bin/bwrap --ro-bind "$cache/codex" /codex \
    --ro-bind "$dir/gateway.sock" /gw --proc /proc --dev /dev --tmpfs /tmp \
    --dir /work --dir /vault --dir /home/reader/.codex --chdir /work --clearenv \
    --setenv PATH /opt/bin:/bin --setenv HOME /home/reader --setenv CODEX_HOME /home/reader/.codex \
    --seccomp 3 /bin/bash -c "$4" reader "$1" "$3" "$dir"
