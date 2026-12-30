#!/usr/bin/env bash
# Build historical releases in a disposable, unprivileged Linux lab.
set -euo pipefail
cd "$(dirname "$0")/.."
repo=$PWD
[[ $(uname -s) == Linux ]] || { echo "Use a Linux environment with glibc." >&2; exit 1; }
for tool in gcc make tar gzip curl sha256sum python3 flock; do
    command -v "$tool" >/dev/null || { echo "Install $tool first" >&2; exit 1; }
done
jobs=${JOBS:-4}
[[ $jobs =~ ^[1-9][0-9]*$ ]] || { echo 'Use a positive integer for JOBS' >&2; exit 1; }
mkdir -p .build
cd .build
exec 9>lab.lock
flock -n 9 || { echo 'A build or run is already active in this checkout.' >&2; exit 1; }

# Keep partial downloads and interrupted extractions out of the reusable cache.
stage=$(mktemp -d .stage.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
while read -r checksum archive; do
    v=${archive#haproxy-}
    v=${v%.tar.gz}
    [[ $checksum =~ ^[[:xdigit:]]{64}$ && $v =~ ^3\.[45]\.[0-9]+$ && $archive == "haproxy-$v.tar.gz" ]] || exit 1
    if [[ -f $archive ]]; then
        if ! printf '%s  %s\n' "$checksum" "$archive" | sha256sum -c -; then
            echo "Bad cached archive. Move .build/$archive aside and retry." >&2
            exit 1
        fi
    else
        curl --proto '=https' --proto-redir '=https' --fail --show-error --silent --location \
             --retry 3 --max-time 240 -o "$stage/$archive" \
             "https://www.haproxy.org/download/${v%.*}/src/$archive"
        printf '%s  %s\n' "$checksum" "$stage/$archive" | sha256sum -c -
        mv "$stage/$archive" "$archive"
    fi
    dir="haproxy-$v"
    if [[ ! -d $dir ]]; then
        tar -xzf "$archive" -C "$stage"
        printf '%s\n' "$checksum" >"$stage/$dir/.extracted"
        mv "$stage/$dir" "$dir"
    elif [[ ! -f $dir/.extracted || $(<"$dir/.extracted") != "$checksum" ]]; then
        echo "Outdated build tree. Move .build/$dir aside and retry." >&2
        exit 1
    fi
    if ! make -C "$dir" -j"$jobs" TARGET=linux-glibc >"build-$v.log" 2>&1; then
        tail -40 "build-$v.log" >&2
        exit 1
    fi
    "$dir/haproxy" -vv >"version-$v.txt" 2>&1
    head -1 "version-$v.txt"
done < "$repo/scripts/sources.sha256"
make -C haproxy-3.5.2/dev/sse-latency
sha256sum haproxy-*/haproxy haproxy-3.5.2/dev/sse-latency/sse-latency > local-binaries.sha256
