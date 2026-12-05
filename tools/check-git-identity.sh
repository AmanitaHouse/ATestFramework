#!/usr/bin/env bash
# Fail closed unless Git author/committer/tagger matches the authorised identity.
# Prefer Git's own resolved identities (`git var`) over ad-hoc config reads.
set -euo pipefail

CANON_NAME="AmanitaHouse"
CANON_EMAIL="226066545+AmanitaHouse@users.noreply.github.com"
# GitHub web-flow / squash-merge metadata (not a local identity defect).
WEB_NAME="GitHub"
WEB_EMAIL="noreply@github.com"

mode="${1:-commit}"

canon_ok() {
  local name="$1" email="$2"
  [[ "$name" == "$CANON_NAME" && "$email" == "$CANON_EMAIL" ]]
}

web_ok() {
  local name="$1" email="$2"
  [[ "$name" == "$WEB_NAME" && "$email" == "$WEB_EMAIL" ]]
}

# Parse `Name <email> ...` from `git var GIT_*_IDENT`.
parse_ident() {
  local ident="$1"
  local name email
  name="$(sed -n 's/^\(.*\) <[^>]*>.*/\1/p' <<<"$ident")"
  email="$(sed -n 's/^.* <\([^>]*\)>.*/\1/p' <<<"$ident")"
  printf '%s\n%s\n' "$name" "$email"
}

resolved_author() {
  local ident name email
  ident="$(git var GIT_AUTHOR_IDENT)"
  { read -r name; read -r email; } < <(parse_ident "$ident")
  printf '%s\n%s\n' "$name" "$email"
}

resolved_committer() {
  local ident name email
  ident="$(git var GIT_COMMITTER_IDENT)"
  { read -r name; read -r email; } < <(parse_ident "$ident")
  printf '%s\n%s\n' "$name" "$email"
}

check_commit_object() {
  local sha="$1"
  local an ae cn ce
  an="$(git log -1 --format=%an "$sha")"
  ae="$(git log -1 --format=%ae "$sha")"
  cn="$(git log -1 --format=%cn "$sha")"
  ce="$(git log -1 --format=%ce "$sha")"
  if ! canon_ok "$an" "$ae"; then
    echo "git-identity: commit $sha author not canonical: $an <$ae>" >&2
    return 1
  fi
  if ! canon_ok "$cn" "$ce" && ! web_ok "$cn" "$ce"; then
    echo "git-identity: commit $sha committer neither canonical nor GitHub web-flow: $cn <$ce>" >&2
    return 1
  fi
}

check_tag_object() {
  local tagref="$1"
  local obj type tagger_line tn te
  obj="$(git rev-parse "$tagref")"
  type="$(git cat-file -t "$obj")"
  if [[ "$type" != "tag" ]]; then
    echo "git-identity: $tagref is not an annotated tag (type=$type)" >&2
    return 1
  fi
  tagger_line="$(git cat-file tag "$obj" | sed -n 's/^tagger //p' | head -n1)"
  tn="$(sed -n 's/^\(.*\) <[^>]*>.*/\1/p' <<<"$tagger_line")"
  te="$(sed -n 's/^.* <\([^>]*\)>.*/\1/p' <<<"$tagger_line")"
  if ! canon_ok "$tn" "$te"; then
    echo "git-identity: tag $tagref tagger not canonical: $tn <$te>" >&2
    return 1
  fi
}

case "$mode" in
  commit)
    {
      read -r an
      read -r ae
    } < <(resolved_author)
    {
      read -r cn
      read -r ce
    } < <(resolved_committer)

    if ! canon_ok "$an" "$ae"; then
      echo "git-identity: refused resolved author '$an <$ae>'" >&2
      echo "git-identity: required '$CANON_NAME <$CANON_EMAIL>'" >&2
      exit 1
    fi
    if ! canon_ok "$cn" "$ce"; then
      echo "git-identity: refused resolved committer '$cn <$ce>' for local commit" >&2
      echo "git-identity: required '$CANON_NAME <$CANON_EMAIL>'" >&2
      echo "git-identity: note: GitHub <$WEB_EMAIL> is valid only on GitHub web-flow merges" >&2
      exit 1
    fi
    ;;
  tag)
    {
      read -r tn
      read -r te
    } < <(resolved_committer)
    if ! canon_ok "$tn" "$te"; then
      echo "git-identity: refused resolved tagger '$tn <$te>'" >&2
      echo "git-identity: required '$CANON_NAME <$CANON_EMAIL>'" >&2
      exit 1
    fi
    ;;
  verify-tip)
    check_commit_object HEAD
    ;;
  verify-range)
    # Usage: verify-range <old> <new>  — verify commits reachable from new not old.
    # Empty old (all zeros / missing) verifies the full ancestry of new.
    old="${2:-}"
    new="${3:-}"
    if [[ -z "$new" ]]; then
      echo "usage: $0 verify-range <oldsha|000..0> <newsha>" >&2
      exit 2
    fi
    if [[ -z "$old" || "$old" =~ ^0+$ ]]; then
      range="$new"
    else
      range="${old}..${new}"
    fi
    while read -r sha; do
      [[ -z "$sha" ]] && continue
      check_commit_object "$sha"
    done < <(git rev-list "$range")
    ;;
  pre-push)
    # Called from .githooks/pre-push; reads stdin ref update lines.
    zero="$(git hash-object --stdin </dev/null | tr '0-9a-f' '0')"
    # Fallback if hash-object quirks: 40 zeros
    [[ ${#zero} -eq 40 ]] || zero="0000000000000000000000000000000000000000"
    while read -r local_ref local_sha remote_ref remote_sha; do
      [[ -z "${local_ref:-}" ]] && continue
      if [[ "$local_sha" == "$zero" ]]; then
        continue # delete
      fi
      if [[ "$local_ref" == refs/tags/* ]]; then
        type="$(git cat-file -t "$local_sha" 2>/dev/null || true)"
        if [[ "$type" == "tag" ]]; then
          check_tag_object "$local_ref" || check_tag_object "$local_sha"
          # Also verify pointed commit.
          check_commit_object "${local_sha}^{commit}"
        else
          check_commit_object "$local_sha"
        fi
        continue
      fi
      if [[ "$remote_sha" == "$zero" || -z "$remote_sha" ]]; then
        "$0" verify-range "$zero" "$local_sha"
      else
        "$0" verify-range "$remote_sha" "$local_sha"
      fi
    done
    ;;
  *)
    echo "usage: $0 commit|tag|verify-tip|verify-range|pre-push" >&2
    exit 2
    ;;
esac
