#!/bin/bash
# Helper to read Plane issues from a configured Plane workspace; read-only except the WRITE ops (close/comment/set-state/set-cycle).
#
# Usage:
#   plane.sh tsv [--refresh-issues|--refresh]       all issues, one TSV line each (screenshot matching)
#   plane.sh mine [--open] [--created-after=ISO] [--created-by-me] [--refresh|--refresh-issues]
#                                                  issues involving me; optional creator/date filters
#   plane.sh pair <email> [--open] [--created-after=ISO] [--refresh|--refresh-issues]
#                                                  issues involving me AND the given member (交集)
#   plane.sh comment <seq> [--retest] [--edit <comment-uuid>] [--file <path>|<text>]  WRITE op: add a comment to an issue (only with explicit user consent)
#   plane.sh close <sequence_id>                   WRITE op: 已解决 -> 已关闭 (only with explicit user consent)
#   plane.sh set-state <sequence_id> <state-name>  WRITE op: set any state by name (only with explicit user consent)
#   plane.sh notify-check <sequence_id>            verify assignee + active-state notification activities (read-only)
#   plane.sh notify-repair <sequence_id> <owner>   WRITE op: replay assignee/state activities; notifies owner (explicit consent required)
#   plane.sh set-cycle <cycle-name-or-id> <seq...> WRITE op: add issues to a cycle (only with explicit user consent)
#   plane.sh link <seq...> [--with-id] [--refresh] Markdown [name](url) per issue (name = issue title, for replies)
#   plane.sh url <sequence_id>                     printable issue URL (short link, no browser needed)
#   plane.sh issues [--refresh]                    full merged issue JSON array
#   plane.sh issue <sequence_id> [--comments]      one issue (detail, optionally with comments)
#   plane.sh comments <sequence_id>                comments of one issue
#   plane.sh latest <sequence_id> [--verify] [--json]
#                                                  latest comment by max(created_at); parses declared
#                                                  remaining total (sum of counts in 剩余问题(...))
#                                                  vs table rows; --verify exits 5 on mismatch
#   plane.sh counts <sequence_id...> [--verify] [--refresh-issues|--refresh]
#                                                  concurrent latest CONCLUSION counts, TSV output
#   plane.sh refs [--refresh]                      states / cycles / labels / members reference TSV
#   plane.sh get <api-path>                        raw GET, e.g. get /workspaces/<workspace>/projects/<id>/issues/
#
# Configuration: environment variables override ${PLANE_CONFIG_FILE:-${CODEX_HOME:-~/.codex}/plane/config.env}.
# Token: PLANE_API_TOKEN env var, else file PLANE_TOKEN_FILE (default ~/.codex/plane/token, chmod 600).
# "Me" identity: PLANE_ME_EMAIL, resolved via workspace members.
# Never print or commit the token. Reads use GET only; writes: close / comment / set-state / set-cycle (explicit user consent required).
# Note: issue<->cycle membership is readable via GET /cycles/<id>/cycle-issues/ (v1); adding issues to a cycle uses the
# internal API POST /api/workspaces/<ws>/projects/<pid>/cycles/<id>/cycle-issues/ with {"issues": [uuid,...]} (wrapped by set-cycle).
set -euo pipefail

CONFIG_FILE="${PLANE_CONFIG_FILE:-${CODEX_HOME:-$HOME/.codex}/plane/config.env}"

load_config_file() {
  local file="$1" line key value
  [[ -f "$file" ]] || return 0
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%$'\r'}"
    [[ "$line" =~ ^[[:space:]]*# ]] && continue
    [[ "$line" =~ ^[[:space:]]*$ ]] && continue
    [[ "$line" == export\ * ]] && line="${line#export }"
    [[ "$line" == *=* ]] || continue
    key="${line%%=*}"
    value="${line#*=}"
    key="${key#"${key%%[![:space:]]*}"}"; key="${key%"${key##*[![:space:]]}"}"
    value="${value#"${value%%[![:space:]]*}"}"; value="${value%"${value##*[![:space:]]}"}"
    [[ "$key" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || continue
    if [[ "$value" == \"*\" && "$value" == *\" ]] || [[ "$value" == \'*\' && "$value" == *\' ]]; then
      value="${value:1:${#value}-2}"
    fi
    if [[ -z "${!key:-}" ]]; then
      printf -v "$key" '%s' "$value"
      export "$key"
    fi
  done < "$file"
}

load_config_file "$CONFIG_FILE"

BASE="${PLANE_BASE:-}"
WS="${PLANE_WORKSPACE:-}"
PID="${PLANE_PROJECT_ID:-}"
PREFIX="${PLANE_ISSUE_PREFIX:-}"
TOKEN_FILE="${PLANE_TOKEN_FILE:-${CODEX_HOME:-$HOME/.codex}/plane/token}"
ME_EMAIL="${PLANE_ME_EMAIL:-}"
WEB_BASE="${PLANE_WEB_BASE:-}"
if [[ -z "$WEB_BASE" && -n "$BASE" ]]; then
  WEB_BASE="${BASE%/api/v1}"; WEB_BASE="${WEB_BASE%/api}"
fi
CACHE="${PLANE_CACHE_FILE:-}"
if [[ -z "$CACHE" && -n "$WS" ]]; then
  CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/plane/${WS}.json"
fi
TTL="${PLANE_CACHE_TTL:-600}"
CLOSE_FROM="${PLANE_CLOSE_FROM:-${PLANE_RESOLVED_STATE:-}}"
CLOSE_TO="${PLANE_CLOSE_TO:-${PLANE_CLOSED_STATE:-}}"
PROPERTY_NAMES="${PLANE_PROPERTY_NAMES:-}"
if [[ -z "$PROPERTY_NAMES" ]]; then
  PROPERTY_NAMES='{}'
fi
WEB_PREFIX=""
if [[ -n "$WEB_BASE" && -n "$WS" && -n "$PREFIX" ]]; then
  WEB_PREFIX="${WEB_BASE%/}/${WS}/browse/${PREFIX}-"
fi
export PLANE_BASE="$BASE" PLANE_WEB_BASE="$WEB_BASE" PLANE_WORKSPACE="$WS" \
  PLANE_PROJECT_ID="$PID" PLANE_ISSUE_PREFIX="$PREFIX" PLANE_ME_EMAIL="$ME_EMAIL" \
  PLANE_TOKEN_FILE="$TOKEN_FILE" PLANE_CACHE_FILE="$CACHE" PLANE_CACHE_TTL="$TTL" \
  PLANE_CLOSE_FROM="$CLOSE_FROM" PLANE_CLOSE_TO="$CLOSE_TO" PLANE_PROPERTY_NAMES="$PROPERTY_NAMES"

is_placeholder() {
  [[ "$1" == "<"*">" ]]
}

require_values() {
  local name value
  for name in "$@"; do
    value="${!name:-}"
    if [[ -z "$value" ]] || is_placeholder "$value"; then
      echo "ERROR: missing Plane config ${name}; set environment variables or ${CONFIG_FILE}" >&2
      exit 2
    fi
  done
}

require_api() {
  require_values PLANE_BASE PLANE_WORKSPACE PLANE_PROJECT_ID PLANE_ISSUE_PREFIX PLANE_WEB_BASE
  if ! printf '%s' "$PROPERTY_NAMES" | jq -e 'type == "object"' >/dev/null 2>&1; then
    echo "ERROR: PLANE_PROPERTY_NAMES must be a JSON object" >&2
    exit 2
  fi
}

require_url() {
  require_values PLANE_WORKSPACE PLANE_ISSUE_PREFIX PLANE_WEB_BASE
}

strip_prefix() {
  local value="$1" marker="${PREFIX}-"
  if [[ -n "$PREFIX" && "$value" == "$PREFIX"-* ]]; then
    printf '%s' "${value#"$marker"}"
  else
    printf '%s' "$value"
  fi
}

token() {
  if [ -n "${PLANE_API_TOKEN:-}" ]; then printf '%s' "$PLANE_API_TOKEN"
  elif [ -f "$TOKEN_FILE" ]; then cat "$TOKEN_FILE"
  else echo "ERROR: no Plane token: set PLANE_API_TOKEN or create $TOKEN_FILE" >&2; exit 1
  fi
}

get() { curl -sS -m 30 -H "X-Api-Key: $(token)" -H 'Accept: application/json' "$BASE$1"; }

fetch_pages() { # fetch_pages <path-with-query> -> merged .results array (handles cursor pagination)
  local baseurl="$1" url="$1" resp cursor sep tmpdir n=0
  tmpdir=$(mktemp -d)
  while :; do
    resp=$(get "$url")
    printf '%s' "$resp" | jq -c 'if type == "array" then . else (.results // []) end' > "$tmpdir/p$n.json"
    [ "$(printf '%s' "$resp" | jq -r 'if type == "array" then false else (.next_page_results // false) end')" = "true" ] || break
    cursor=$(printf '%s' "$resp" | jq -r '.next_cursor // empty')
    [ -n "$cursor" ] || break
    case "$baseurl" in *\?*) sep='&' ;; *) sep='?' ;; esac
    url="${baseurl}${sep}cursor=$cursor"
    n=$((n+1))
  done
  jq -s 'add // []' "$tmpdir"/p*.json
  rm -rf "$tmpdir"
}

refresh_cache() {
  mkdir -p "$(dirname "$CACHE")"
  local tmpdir issue_pid state_pid cycle_pid label_pid member_pid status=0
  tmpdir=$(mktemp -d)
  fetch_pages "/workspaces/$WS/projects/$PID/issues/?per_page=100" > "$tmpdir/issues.json" &
  issue_pid=$!
  fetch_pages "/workspaces/$WS/projects/$PID/states/" > "$tmpdir/states.json" &
  state_pid=$!
  fetch_pages "/workspaces/$WS/projects/$PID/cycles/" > "$tmpdir/cycles.json" &
  cycle_pid=$!
  fetch_pages "/workspaces/$WS/projects/$PID/labels/" > "$tmpdir/labels.json" &
  label_pid=$!
  fetch_pages "/workspaces/$WS/members/" > "$tmpdir/members.json" &
  member_pid=$!
  wait "$issue_pid" || status=1
  wait "$state_pid" || status=1
  wait "$cycle_pid" || status=1
  wait "$label_pid" || status=1
  wait "$member_pid" || status=1
  if [ "$status" != "0" ]; then
    rm -rf "$tmpdir"
    echo "ERROR: failed to refresh Plane cache" >&2
    return 1
  fi
  jq -n --slurpfile i "$tmpdir/issues.json" --slurpfile s "$tmpdir/states.json" \
        --slurpfile c "$tmpdir/cycles.json" --slurpfile l "$tmpdir/labels.json" \
        --slurpfile m "$tmpdir/members.json" \
    '{ts: now, issues_ts: now, issues: $i[0], states: $s[0], cycles: $c[0], labels: $l[0], members: $m[0]}' > "$CACHE.tmp.$$"
  mv "$CACHE.tmp.$$" "$CACHE"
  rm -rf "$tmpdir"
}

refresh_issues_cache() {
  if [ ! -s "$CACHE" ]; then
    refresh_cache
    return
  fi
  local tmpdir
  tmpdir=$(mktemp -d)
  fetch_pages "/workspaces/$WS/projects/$PID/issues/?per_page=100" > "$tmpdir/issues.json"
  jq --slurpfile i "$tmpdir/issues.json" '.issues = $i[0] | .issues_ts = now' "$CACHE" > "$CACHE.tmp.$$"
  mv "$CACHE.tmp.$$" "$CACHE"
  rm -rf "$tmpdir"
}

ensure_cache() {
  local force="${1:-}"
  local cache_ts=0
  if [ -s "$CACHE" ]; then
    cache_ts=$(jq -r '(.ts // 0) | floor' "$CACHE")
  fi
  if [ "$force" = "--refresh-issues" ]; then
    refresh_issues_cache
  elif [ "$force" = "--refresh" ] || [ ! -s "$CACHE" ] \
     || [ $(( $(date +%s) - cache_ts )) -ge "$TTL" ]; then
    refresh_cache
  fi
}

ensure_issues_cache() {
  local force="${1:-}"
  local issues_ts=0
  if [ -s "$CACHE" ]; then
    issues_ts=$(jq -r '(.issues_ts // .ts // 0) | floor' "$CACHE")
  fi
  if [ "$force" = "--refresh" ]; then
    refresh_cache
  elif [ "$force" = "--refresh-issues" ] || [ ! -s "$CACHE" ] \
     || [ $(( $(date +%s) - issues_ts )) -ge "$TTL" ]; then
    refresh_issues_cache
  fi
}

resolve_id() { # resolve_id <sequence_id>
  jq -r --argjson s "$1" '.issues[] | select(.sequence_id == $s) | .id' "$CACHE" | head -1
}

cmd="${1:-}"; shift || true
case "$cmd" in
  url) require_url ;;
  tsv|link|set-state|set-cycle|close|comment|issues|issue|comments|counts|latest|refs|get) require_api ;;
  mine|pair) require_api; require_values PLANE_ME_EMAIL ;;
  notify-check|notify-repair) require_api ;;
esac
if [[ "$cmd" == "close" ]]; then
  require_values PLANE_CLOSE_FROM PLANE_CLOSE_TO
fi
case "$cmd" in
  tsv)
    ensure_cache "${1:-}"
    jq -r --arg web "$WEB_PREFIX" --arg prefix "$PREFIX" '
      (.states | map({key:.id, value:.name}) | from_entries) as $s
      | (.labels | map({key:.id, value:.name}) | from_entries) as $l
      | .issues | sort_by(.sequence_id) | reverse[]
      | [($prefix + "-" + (.sequence_id|tostring)), ($s[(.state // "")] // "-"),
         ([.labels[]? | $l[(. // "")] // "?"] | join("/")), (.priority // "-"),
         ((.updated_at // "")[0:10]), (.name | gsub("\t"; " ")),
         ($web + (.sequence_id|tostring))]
      | @tsv' "$CACHE"
    ;;
  mine)
    force=""; open_flag=0; created_after=""; creator_only=0
    for a in "$@"; do
      case "$a" in
        --refresh) force="--refresh" ;;
        --refresh-issues) force="--refresh-issues" ;;
        --open) open_flag=1 ;;
        --created-after=*) created_after="$(printf '%s' "$a" | cut -d= -f2-)" ;;
        --created-by-me) creator_only=1 ;;
      esac
    done
    ensure_cache "$force"
    me_id=$(jq -r --arg e "$ME_EMAIL" '[.members[] | select(.email == $e)][0].id // empty' "$CACHE")
    [ -n "$me_id" ] || { echo "member not found for email $ME_EMAIL" >&2; exit 4; }
    jq -r --arg me "$me_id" --argjson open "$open_flag" --argjson props "$PROPERTY_NAMES" --arg web "$WEB_PREFIX" \
      --arg prefix "$PREFIX" --arg created_after "$created_after" --argjson creator_only "$creator_only" '
      (.states | map({key:.id, value:.name}) | from_entries) as $s
      | (.states | map({key:.id, value:.group}) | from_entries) as $g
      | (.labels | map({key:.id, value:.name}) | from_entries) as $l
      | .issues
      | map(select((.assignees // [] | index($me)) or (.created_by == $me)
                   or ([.properties // {} | .[]] | index($me))))
      | map(select($created_after == "" or ((.created_at // "") >= $created_after)))
      | map(select($creator_only == 0 or .created_by == $me))
      | map(select($open == 0 or (($g[.state // ""] // "") | (. != "completed" and . != "cancelled"))))
      | sort_by(.sequence_id) | reverse
      | .[]
      | . as $i
      | ([ if (($i.assignees // []) | index($me)) then "负责" else empty end,
           if $i.created_by == $me then "创建" else empty end,
           ($i.properties // {} | to_entries[] | select(.value == $me) | ($props[.key] // .key[0:8])) ]
         | join("+")) as $role
      | [($prefix + "-" + (.sequence_id|tostring)), ($s[(.state // "")] // "-"), $role,
         ([.labels[]? | $l[(. // "")] // "?"] | join("/")), (.priority // "-"),
         ((.updated_at // "")[0:10]), (.name | gsub("\t"; " ")),
         ($web + (.sequence_id|tostring))]
      | @tsv' "$CACHE"
    ;;
  url)
    seq="${1:?usage: plane.sh url <sequence_id>}"
    printf '%s%s\n' "$WEB_PREFIX" "$seq"
    ;;
  link)
    with_id=""; force=""
    for a in "$@"; do
      case "$a" in
        --with-id) with_id=1 ;;
        --refresh) force="--refresh" ;;
      esac
    done
    ensure_cache "$force"
    for seq in "$@"; do
      case "$seq" in --with-id|--refresh) continue ;; esac
      line=$(jq -r --argjson s "$seq" --arg web "$WEB_PREFIX" --arg prefix "$PREFIX" --argjson wid "${with_id:-0}" '
        .issues[] | select(.sequence_id == $s)
        | ("[" + ((.name // "") | gsub("\\|"; "/"))
             + (if $wid == 1 then "｜" + $prefix + "-" + (.sequence_id|tostring) else "" end)
             + "](" + $web + (.sequence_id|tostring) + ")")' "$CACHE" | head -1)
      if [ -n "$line" ]; then printf '%s\n' "$line"; else echo "${PREFIX}-$seq not found" >&2; fi
    done
    ;;
  set-state)
    seq="${1:?usage: plane.sh set-state <sequence_id> <state-name>}"; shift || true
    name="${1:?usage: plane.sh set-state <sequence_id> <state-name>}"; shift || true
    ensure_cache
    id=$(resolve_id "$seq")
    if [ -z "$id" ]; then refresh_cache; id=$(resolve_id "$seq"); fi
    [ -n "$id" ] || { echo "${PREFIX}-${seq} not found in project $PID" >&2; exit 3; }
    cur_state=$(jq -r --argjson s "$seq" '.issues[] | select(.sequence_id == $s) | .state' "$CACHE")
    cur_name=$(jq -r --arg id "$cur_state" '.states[] | select(.id == $id) | .name' "$CACHE" | head -1)
    target_id=$(jq -r --arg n "$name" '.states[] | select(.name == $n) | .id' "$CACHE" | head -1)
    if [ -z "$target_id" ]; then
      echo "state 「${name}」 not found. available: $(jq -r '[.states[].name] | join(" / ")' "$CACHE")" >&2
      exit 5
    fi
    if [ "$cur_state" = "$target_id" ]; then
      echo "${PREFIX}-${seq} already in 「${name}」"
      exit 0
    fi
    resp=$(curl -sS -m 30 -X PATCH -H "X-Api-Key: $(token)" -H 'Content-Type: application/json' \
      -d "$(jq -cn --arg s "$target_id" '{state: $s}')" \
      "$BASE/workspaces/$WS/projects/$PID/issues/$id/")
    new_state=$(printf '%s' "$resp" | jq -r '.state // empty')
    if [ "$new_state" != "$target_id" ]; then
      echo "ERROR: set-state failed: $(printf '%s' "$resp" | head -c 300)" >&2
      exit 6
    fi
    echo "${PREFIX}-${seq}: 「${cur_name}」 -> 「${name}」 ✔"
    refresh_cache
    ;;
  set-cycle)
    cyc="${1:?usage: plane.sh set-cycle <cycle-name-or-id> <sequence_id...>}"; shift || true
    [ $# -ge 1 ] || { echo "usage: plane.sh set-cycle <cycle-name-or-id> <sequence_id...>" >&2; exit 2; }
    ensure_cache
    cid=$(jq -r --arg c "$cyc" '.cycles[] | select((.id == $c) or (.name == $c)) | .id' "$CACHE" | head -1)
    if [ -z "$cid" ]; then refresh_cache; cid=$(jq -r --arg c "$cyc" '.cycles[] | select((.id == $c) or (.name == $c)) | .id' "$CACHE" | head -1); fi
    [ -n "$cid" ] || { echo "cycle not found: $cyc (see: plane.sh refs)" >&2; exit 3; }
    cname=$(jq -r --arg c "$cid" '.cycles[] | select(.id == $c) | .name' "$CACHE")
    in_cycle=$(fetch_pages "/workspaces/$WS/projects/$PID/cycles/$cid/cycle-issues/")
    uuids=""; seqs=""
    for seq in "$@"; do
      seq=$(strip_prefix "$seq")
      id=$(resolve_id "$seq")
      if [ -z "$id" ]; then refresh_cache; id=$(resolve_id "$seq"); fi
      [ -n "$id" ] || { echo "${PREFIX}-$seq not found in project $PID" >&2; exit 3; }
      seqs="$seqs $seq"
      if printf '%s' "$in_cycle" | jq -e --argjson s "$seq" 'any(.sequence_id == $s)' >/dev/null; then
        echo "${PREFIX}-${seq} already in 「${cname}」"
      else
        uuids="$uuids $id"
      fi
    done
    if [ -n "$uuids" ]; then
      payload=$(printf '%s\n' $uuids | jq -R . | jq -cs '{issues: .}')
      resp=$(curl -sS -m 60 -X POST -H "X-Api-Key: $(token)" -H 'Content-Type: application/json' \
        -d "$payload" "${WEB_BASE}/api/workspaces/$WS/projects/$PID/cycles/$cid/cycle-issues/")
      if ! printf '%s' "$resp" | jq -e '.message == "success"' >/dev/null 2>&1; then
        echo "ERROR: set-cycle failed: $(printf '%s' "$resp" | head -c 300)" >&2
        exit 6
      fi
    fi
    after=$(fetch_pages "/workspaces/$WS/projects/$PID/cycles/$cid/cycle-issues/")
    bad=0
    for seq in $seqs; do
      if printf '%s' "$after" | jq -e --argjson s "$seq" 'any(.sequence_id == $s)' >/dev/null; then
        echo "${PREFIX}-${seq} → 「${cname}」 ✔"
      else
        echo "${PREFIX}-${seq} → 「${cname}」 ✘ (未核验到)" >&2; bad=$((bad+1))
      fi
    done
    [ "$bad" -eq 0 ] || exit 6
    ;;
  notify-check)
    seq="${1:?usage: plane.sh notify-check <sequence_id>}"
    exec python3 "$(dirname "$0")/notification_guard.py" check "$(strip_prefix "$seq")"
    ;;
  notify-repair)
    seq="${1:?usage: plane.sh notify-repair <sequence_id> <owner>}"; shift || true
    owner="${1:?usage: plane.sh notify-repair <sequence_id> <owner>}"
    exec python3 "$(dirname "$0")/notification_guard.py" repair "$(strip_prefix "$seq")" --owner "$owner"
    ;;
  close)
    seq="${1:?usage: plane.sh close <sequence_id>}"; shift || true
    ensure_cache
    id=$(resolve_id "$seq")
    if [ -z "$id" ]; then refresh_cache; id=$(resolve_id "$seq"); fi
    [ -n "$id" ] || { echo "${PREFIX}-$seq not found in project $PID" >&2; exit 3; }
    cur_state=$(jq -r --argjson s "$seq" '.issues[] | select(.sequence_id == $s) | .state' "$CACHE")
    cur_name=$(jq -r --arg id "$cur_state" '.states[] | select(.id == $id) | .name' "$CACHE" | head -1)
    if [ "$cur_name" != "$CLOSE_FROM" ]; then
      echo "REFUSE: ${PREFIX}-${seq} 当前状态为「${cur_name}」，仅允许把「${CLOSE_FROM}」改为「${CLOSE_TO}」" >&2
      exit 5
    fi
    target_id=$(jq -r --arg n "$CLOSE_TO" '.states[] | select(.name == $n) | .id' "$CACHE" | head -1)
    [ -n "$target_id" ] || { echo "state 「${CLOSE_TO}」 not found in project states" >&2; exit 5; }
    resp=$(curl -sS -m 30 -X PATCH -H "X-Api-Key: $(token)" -H 'Content-Type: application/json' \
      -d "$(jq -cn --arg s "$target_id" '{state: $s}')" \
      "$BASE/workspaces/$WS/projects/$PID/issues/$id/")
    new_state=$(printf '%s' "$resp" | jq -r '.state // empty')
    if [ "$new_state" != "$target_id" ]; then
      echo "ERROR: close failed: $(printf '%s' "$resp" | head -c 300)" >&2
      exit 6
    fi
    echo "${PREFIX}-${seq}: 「${cur_name}」 -> 「${CLOSE_TO}」 ✔"
    refresh_cache
    ;;
  comment)
    seq="${1:?usage: plane.sh comment <sequence_id> [--file <path> | <html/text>]}"; shift || true
    ensure_cache
    id=$(resolve_id "$seq")
    if [ -z "$id" ]; then refresh_cache; id=$(resolve_id "$seq"); fi
    [ -n "$id" ] || { echo "${PREFIX}-$seq not found in project $PID" >&2; exit 3; }
    method=POST
    path="/workspaces/$WS/projects/$PID/issues/$id/comments/"
    verify_comment=(python3 "$(dirname "$0")/retest_comment.py")
    if [ "${1:-}" = "--retest" ]; then verify_comment+=(--required); shift; fi
    if [ "${1:-}" = "--edit" ]; then
      edit_id="${2:?missing comment UUID}"
      [[ "$edit_id" =~ ^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$ ]] || { echo "invalid comment UUID" >&2; exit 2; }
      method=PATCH
      path="${path}${edit_id}/"
      shift 2
    fi
    if [ "${1:-}" = "--file" ] || [ "${1:-}" = "-f" ]; then
      f="${2:?missing comment file}"
      payload=$(cat "$f")
    else
      payload="$*"
    fi
    [ -n "$payload" ] || { echo "empty comment; pass text or --file <path>" >&2; exit 2; }
    if [[ "$payload" != *'<'* ]]; then
      payload=$(printf '%s' "$payload" | awk 'BEGIN{RS="";ORS=""} {gsub(/\n/,"<br>"); printf "<p>%s</p>", $0}')
    fi
    python3 "$(dirname "$0")/check_product_name.py" --comment-html <<< "$payload"
    expected=$("${verify_comment[@]}" <<< "$payload")
    resp=$(printf '%s' "$payload" | jq -Rs '{comment_html: .}' | curl -fsS -m 30 -X "$method" \
      -H "X-Api-Key: $(token)" -H 'Content-Type: application/json' --data-binary @- "$BASE$path")
    cid=$(jq -er --arg issue "$id" 'select(.issue == $issue) | .id' <<< "$resp")
    if [ "$method" = "PATCH" ] && [ "$cid" != "$edit_id" ]; then
      echo "ERROR: edited comment ID differs from target" >&2; exit 6
    fi
    if [ -n "$expected" ]; then
      echo "${PREFIX}-${seq}: 已写入评论 ${cid}，正在回读" >&2
      stored=$(get "/workspaces/$WS/projects/$PID/issues/$id/comments/$cid/" |
        jq -er --arg cid "$cid" --arg issue "$id" 'select(.id == $cid and .issue == $issue) | .comment_html')
      actual=$("${verify_comment[@]}" <<< "$stored")
      [ "$expected" = "$actual" ] || { echo "ERROR: comment $cid readback differs" >&2; exit 6; }
    fi
    echo "${PREFIX}-${seq}: 评论已写入 ✔ ($cid)"
    ;;

  pair)
    force=""; open_flag=0; created_after=""; emails=()
    for a in "$@"; do
      case "$a" in
        --refresh) force="--refresh" ;;
        --refresh-issues) force="--refresh-issues" ;;
        --open) open_flag=1 ;;
        --created-after=*) created_after="$(printf '%s' "$a" | cut -d= -f2-)" ;;
        *) emails+=("$a") ;;
      esac
    done
    ensure_cache "$force"
    e1="${ME_EMAIL}"; e2="${emails[0]:-}"
    [ -z "$e2" ] && { echo "usage: plane.sh pair <email> [--open] [--created-after=<UTC ISO-8601>] [--refresh-issues|--refresh]" >&2; exit 1; }
    id1=$(jq -r --arg e "$e1" '[.members[] | select(.email == $e)][0].id // empty' "$CACHE")
    id2=$(jq -r --arg e "$e2" '[.members[] | select(.email == $e)][0].id // empty' "$CACHE")
    { [ -n "$id1" ] && [ -n "$id2" ]; } || { echo "member not found: $e1 / $e2" >&2; exit 4; }
    jq -r --arg a "$id1" --arg b "$id2" --argjson open "$open_flag" --argjson props "$PROPERTY_NAMES" --arg web "$WEB_PREFIX" \
      --arg prefix "$PREFIX" --arg created_after "$created_after" '
      def involved($id): ((.assignees // [] | index($id)) or (.created_by == $id) or ([.properties // {} | .[]] | index($id)));
      def roles($id): ([ if ((.assignees // []) | index($id)) then "负责" else empty end,
                        if .created_by == $id then "创建" else empty end,
                        (.properties // {} | to_entries[] | select(.value == $id) | ($props[.key] // .key[0:8])) ] | join("+"));
      (.states | map({key:.id, value:.name}) | from_entries) as $s
      | (.states | map({key:.id, value:.group}) | from_entries) as $g
      | (.labels | map({key:.id, value:.name}) | from_entries) as $l
      | .issues
      | map(select(involved($a) and involved($b)))
      | map(select($created_after == "" or ((.created_at // "") >= $created_after)))
      | map(select($open == 0 or (($g[.state // ""] // "") | (. != "completed" and . != "cancelled"))))
      | sort_by(.sequence_id) | reverse
      | .[]
      | [($prefix + "-" + (.sequence_id|tostring)), ($s[(.state // "")] // "-"),
         ("我:" + roles($a)), ("对方:" + roles($b)),
         ([.labels[]? | $l[(. // "")] // "?"] | join("/")), (.priority // "-"), (.name | gsub("\t"; " ")),
         ($web + (.sequence_id|tostring))]
      | @tsv' "$CACHE"
    ;;
  issues)
    ensure_cache "${1:-}"
    jq -c '.issues' "$CACHE"
    ;;
  issue)
    seq="${1:?usage: plane.sh issue <sequence_id> [--comments]}"; shift || true
    ensure_cache
    id=$(resolve_id "$seq")
    if [ -z "$id" ]; then refresh_cache; id=$(resolve_id "$seq"); fi
    [ -n "$id" ] || { echo "${PREFIX}-$seq not found in project $PID" >&2; exit 3; }
    detail=$(get "/workspaces/$WS/projects/$PID/issues/$id/")
    if [ "${1:-}" = "--comments" ]; then
      comments=$(fetch_pages "/workspaces/$WS/projects/$PID/issues/$id/comments/")
      jq -cn --argjson i "$detail" --argjson c "$comments" '{issue: $i, comments: $c}'
    else
      printf '%s' "$detail"; echo
    fi
    ;;
  comments)
    seq="${1:?usage: plane.sh comments <sequence_id>}"; shift || true
    ensure_cache
    id=$(resolve_id "$seq")
    if [ -z "$id" ]; then refresh_cache; id=$(resolve_id "$seq"); fi
    [ -n "$id" ] || { echo "${PREFIX}-$seq not found in project $PID" >&2; exit 3; }
    fetch_pages "/workspaces/$WS/projects/$PID/issues/$id/comments/"; echo
    ;;
  counts)
    verify=0; force=""; seqs=()
    for a in "$@"; do
      case "$a" in
        --verify) verify=1 ;;
        --refresh) force="--refresh" ;;
        --refresh-issues) force="--refresh-issues" ;;
        *) seqs+=("$a") ;;
      esac
    done
    [ ${#seqs[@]} -gt 0 ] || { echo "usage: plane.sh counts <sequence_id...> [--verify] [--refresh|--refresh-issues]" >&2; exit 2; }
    ensure_issues_cache "$force"
    for seq in "${seqs[@]}"; do
      if [ -z "$(resolve_id "$seq")" ]; then refresh_cache; break; fi
    done
    token >/dev/null
    if [ "$verify" = "1" ]; then
      python3 "$(dirname "$0")/counts.py" --verify "${seqs[@]}"
    else
      python3 "$(dirname "$0")/counts.py" "${seqs[@]}"
    fi
    ;;
  latest)
    seq="${1:?usage: plane.sh latest <sequence_id> [--verify] [--json]}"; shift || true
    verify=0; jsonout=0
    for a in "$@"; do
      case "$a" in
        --verify) verify=1 ;;
        --json) jsonout=1 ;;
        *) echo "unknown arg: $a" >&2; exit 2 ;;
      esac
    done
    ensure_cache
    id=$(resolve_id "$seq")
    if [ -z "$id" ]; then refresh_cache; id=$(resolve_id "$seq"); fi
    [ -n "$id" ] || { echo "${PREFIX}-$seq not found in project $PID" >&2; exit 3; }
    fetch_pages "/workspaces/$WS/projects/$PID/issues/$id/comments/" \
      | SEQ="$seq" PREFIX="$PREFIX" VERIFY="$verify" JSONOUT="$jsonout" python3 -c '
import json, os, re, sys, html
comments = json.load(sys.stdin)
seq = os.environ["SEQ"]
prefix = os.environ["PREFIX"]
if not comments:
    if os.environ.get("JSONOUT") == "1":
        print(json.dumps({"sequence": seq, "id": None, "created_at": None, "created_by": None,
                          "declared": None, "rows": 0, "ok": True, "text": ""}, ensure_ascii=False))
    else:
        print(prefix + "-" + seq + ": no comments")
    sys.exit(0)
latest = max(comments, key=lambda c: c.get("created_at") or "")
h = latest.get("comment_html") or ""
text = re.sub(r"</tr>", "\n", h)
text = re.sub(r"</t[dh]>", " | ", text)
text = re.sub(r"<br\s*/?>", "\n", text)
text = re.sub(r"<[^>]+>", "", text)
body = "\n".join(l.strip() for l in html.unescape(text).split("\n") if l.strip())
rows = 0
for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", h, re.S):
    cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)
    if cells and re.sub(r"<[^>]+>", "", cells[0]).strip().isdigit():
        rows += 1
declared = None
m = re.search(r"最新剩余\s*(\d+)\s*个", body)
if m:
    declared = int(m.group(1))
else:
    m = re.search(r"剩余问题[（(]([^）)\n]+)[）)]", body)
    if m:
        counts = [int(n) for n in re.findall(r"(\d+)\s*项", m.group(1))]
        if counts:
            declared = sum(counts)
    if declared is None:
        m = re.search(r"剩余问题\s*(\d+)\s*项", body)
        if m:
            declared = int(m.group(1))
ok = declared is None or declared == rows
if os.environ.get("JSONOUT") == "1":
    print(json.dumps({"sequence": seq, "id": latest.get("id"), "created_at": latest.get("created_at"),
                      "created_by": latest.get("created_by"), "declared": declared, "rows": rows,
                      "ok": ok, "text": body}, ensure_ascii=False))
else:
    created = latest.get("created_at")
    author = (latest.get("created_by") or "")[:8]
    declared_s = declared if declared is not None else "-"
    status = "OK" if ok else "MISMATCH"
    print(prefix + "-" + seq + " latest comment: " + str(created) + " by " + author)
    print("declared=" + str(declared_s) + " rows=" + str(rows) + " " + status)
    print(body)
if os.environ.get("VERIFY") == "1" and not ok:
    sys.exit(5)
'
    ;;
  refs)
    ensure_cache "${1:-}"
    jq -r '(.states[] | "STATE\t\(.id)\t\(.name)\t\(.group // "-")"), (.cycles[] | "CYCLE\t\(.id)\t\(.name)"), (.labels[] | "LABEL\t\(.id)\t\(.name)"), (.members[] | "MEMBER\t\(.id)\t\(.display_name // .first_name)\t\(.email)")' "$CACHE"
    ;;
  get)
    p="${1:?usage: plane.sh get <api-path>}"; get "$p"; echo
    ;;
  *)
    sed -n '3,16p' "$0"
    exit 1
    ;;
esac
