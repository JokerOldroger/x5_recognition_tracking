#!/usr/bin/env bash
set -eu
umask 077
dir="$HOME/.config/dingdong"
mkdir -p "$dir"
read -r -s -p '北京百炼 API Key: ' key
printf '\n'
[[ -n "$key" ]] || exit 1
tmp=$(mktemp "$dir/.qwen.XXXXXX")
trap 'rm -f "$tmp"' EXIT
printf '%s\n' "$key" > "$tmp"
mv -f "$tmp" "$dir/qwen.key"
