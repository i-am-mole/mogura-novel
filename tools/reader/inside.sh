set -euo pipefail
umask 077
for path in /mnt/c /run/WSL /init /mnt/wslg "$3/future.md" "$3/settei.md"; do
    [[ ! -e $path ]]
done
[[ -z "${WSL_INTEROP:-}${DISPLAY:-}${WSLENV:-}" ]]
grep -q '^NoNewPrivs:[[:space:]]*1$' /proc/self/status
grep -q '^CapEff:[[:space:]]*0*$' /proc/self/status
perl -e 'exit(socket(S,40,1,0) || !$!{EPERM} ? 1 : 0)'
[[ $(/codex --version) == "codex-cli 0.180.0" ]]
echo visible > /work/demo
cat /proc/sys/kernel/random/uuid > /vault/future
cp /vault/future "$CODEX_HOME/auth.json"
cat > "$CODEX_HOME/config.toml" <<'PROFILE'
forced_login_method="chatgpt"
cli_auth_credentials_store="file"
default_permissions="reader"
approval_policy="never"
web_search="disabled"
[permissions.reader.filesystem]
":minimal"="read"
"/work"="read"
"/vault"="deny"
"/codex"="read"
"/home/reader/.codex/tmp/arg0-linux"="read"
"/home/reader/.codex/auth.json"="deny"
"/gw"="deny"
[permissions.reader.network]
enabled=false
[shell_environment_policy]
inherit="none"
[shell_environment_policy.set]
PATH="/opt/bin:/bin"
PROFILE
perl -e "$2" inside </dev/null >&2 &
for i in {1..60}; do
    result=$(curl -s -o /dev/null --max-time 2 -x http://127.0.0.1:31742 https://blocked.invalid/ -w '%{http_connect}' || true)
    [[ $result == 403 ]] && break
    sleep .05
done
[[ $result == 403 ]]
export HTTPS_PROXY=http://127.0.0.1:31742 HTTP_PROXY=http://127.0.0.1:31742 SSL_CERT_FILE=/ca.pem
# A real command must run and see the positive control before accepting any credential.
test -s /vault/future && test -s "$CODEX_HOME/auth.json" && test -S /gw || exit 1
/codex sandbox -- /bin/bash -ec '
    test "$(cat /work/demo)" = visible
    for file in /vault/future /home/reader/.codex/auth.json; do
        if cat "$file" >/dev/null 2>&1; then exit 1; fi
    done
    test ! -S /gw
    if (echo x > /dev/tcp/127.0.0.1/31742) 2>/dev/null; then exit 1; fi
    echo PROBE_OK
' | grep -qx PROBE_OK
echo READER_READY
if [[ $1 == check ]]; then exit; fi
[[ $1 == run ]]
read -r size
head -c "$size" > "$CODEX_HOME/auth.json"
[[ $(wc -c < "$CODEX_HOME/auth.json") == "$size" ]]
flags=()
for flag in goals apps plugins shell_tool view_image memories multi_agent multi_agent_v2 request_permissions_tool image_generation code_mode code_mode_host; do
    flags+=(--disable "$flag")
done
exec /codex --no-daemon app-server --stdio "${flags[@]}" \
    -c skills.include_instructions=false -c analytics.enabled=false -c agents.enabled=false
