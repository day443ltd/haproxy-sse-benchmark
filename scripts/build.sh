#!/usr/bin/env bash
# Build historical releases in a disposable, unprivileged Linux lab.
set -euo pipefail
cd "$(dirname "$0")/.."
repo=$PWD
[[ $(uname -s) == Linux ]] || { echo "Use a Linux environment with glibc." >&2; exit 1; }
for tool in gcc make tar curl sha256sum python3; do
    command -v "$tool" > /dev/null || { echo "Install $tool first" >&2; exit 1; }
done
jobs=${JOBS:-4}
[[ $jobs =~ ^[1-9][0-9]*$ ]] || { echo 'Use a positive integer for JOBS' >&2; exit 1; }
mkdir -p .build
cd .build
while read -r checksum archive; do
    v=${archive#haproxy-}
    v=${v%.tar.gz}
    [[ "$v" =~ ^3\.[45]\.[0-9]+$ && "$archive" == "haproxy-$v.tar.gz" ]] || exit 1
    if [[ ! -f $archive ]]; then
        curl --proto '=https' --proto-redir '=https' --fail --show-error --silent --location \
             --retry 3 --max-time 240 -o "$archive.part" \
             "https://www.haproxy.org/download/${v%.*}/src/$archive"
        mv "$archive.part" "$archive"
    fi
    printf '%s  %s\n' "$checksum" "$archive" | sha256sum -c -
    dir="haproxy-$v"
    if [[ ! -f $dir/.extracted ]]; then
        tar xzf "$archive"
        touch "$dir/.extracted"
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
