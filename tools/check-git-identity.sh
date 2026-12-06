#!/usr/bin/env bash
# Fail closed unless Git author/committer/tagger matches the authorised identity.
# Prefer Git's own resolved identities (`git var`) over ad-hoc config reads.
set -euo pipefail

CANON_NAME="AmanitaHouse"
CANON_EMAIL="226066545+AmanitaHouse@users.noreply.github.com"
# GitHub web-flow / squash-merge metadata (not a local identity defect).
WEB_NAME="GitHub"
WEB_EMAIL="noreply@github.com"
ZERO_SHA="0000000000000000000000000000000000000000"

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
  an="$(git log -1 --format=%an "$sha")" || {
    echo "git-identity: failed to read author for $sha" >&2
    return 1
  }
  ae="$(git log -1 --format=%ae "$sha")" || {
    echo "git-identity: failed to read author email for $sha" >&2
    return 1
  }
  cn="$(git log -1 --format=%cn "$sha")" || {
    echo "git-identity: failed to read committer for $sha" >&2
    return 1
  }
  ce="$(git log -1 --format=%ce "$sha")" || {
    echo "git-identity: failed to read committer email for $sha" >&2
    return 1
  }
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
  obj="$(git rev-parse "$tagref")" || {
    echo "git-identity: cannot resolve tag object $tagref" >&2
    return 1
  }
  type="$(git cat-file -t "$obj")" || {
    echo "git-identity: cannot determine type of $tagref" >&2
    return 1
  }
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

# Enumerate commits for a rev-list argument list; fail closed on Git errors.
# Prints one SHA per line on stdout.
list_commits() {
  local err out rc
  err="$(mktemp)"
  set +e
  out="$(git rev-list "$@" 2>"$err")"
  rc=$?
  set -e
  if [[ "$rc" -ne 0 ]]; then
    echo "git-identity: failed to enumerate ancestry (git rev-list exit $rc; args: $*)" >&2
    if [[ -s "$err" ]]; then
      cat "$err" >&2
    fi
    rm -f "$err"
    return 1
  fi
  rm -f "$err"
  if [[ -n "$out" ]]; then
    printf '%s\n' "$out"
  fi
}

verify_commit_list() {
  local sha
  while read -r sha; do
    [[ -z "$sha" ]] && continue
    check_commit_object "$sha"
  done
}

verify_range() {
  # Usage: verify_range <old> <new>
  local old="$1"
  local new="$2"
  local range
  if [[ -z "$new" ]]; then
    echo "git-identity: verify-range requires a new tip" >&2
    return 2
  fi
  if [[ -z "$old" || "$old" =~ ^0+$ ]]; then
    range="$new"
    list_commits "$range" | verify_commit_list
  else
    list_commits "${old}..${new}" | verify_commit_list
  fi
}

# Verify identities for commits introduced by a tag push.
verify_tag_introduced_ancestry() {
  local local_sha="$1"
  local remote_sha="$2"
  local commit old_commit remotes_out

  commit="$(git rev-parse "${local_sha}^{commit}")" || {
    echo "git-identity: cannot resolve tagged commit from $local_sha" >&2
    return 1
  }

  if [[ -z "$remote_sha" || "$remote_sha" == "$ZERO_SHA" ]]; then
    # New tag: check commits reachable from the tag that are not already on remotes.
    remotes_out="$(git rev-parse --remotes 2>/dev/null || true)"
    if [[ -n "$remotes_out" ]]; then
      list_commits "$commit" --not --remotes | verify_commit_list
    else
      # No remotes configured — fail closed by verifying full tagged ancestry.
      verify_range "$ZERO_SHA" "$commit"
    fi
  else
    old_commit="$(git rev-parse "${remote_sha}^{commit}")" || {
      echo "git-identity: cannot resolve previous remote tag commit from $remote_sha" >&2
      return 1
    }
    verify_range "$old_commit" "$commit"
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
    old="${2:-}"
    new="${3:-}"
    if [[ -z "$new" ]]; then
      echo "usage: $0 verify-range <oldsha|000..0> <newsha>" >&2
      exit 2
    fi
    verify_range "$old" "$new"
    ;;
  pre-push)
    # Called from .githooks/pre-push; reads stdin ref update lines.
    while read -r local_ref local_sha remote_ref remote_sha; do
      [[ -z "${local_ref:-}" ]] && continue
      if [[ "$local_sha" == "$ZERO_SHA" ]]; then
        continue # delete
      fi
      if [[ "$local_ref" == refs/tags/* ]]; then
        type="$(git cat-file -t "$local_sha")" || {
          echo "git-identity: cannot determine type of $local_sha for $local_ref" >&2
          exit 1
        }
        if [[ "$type" == "tag" ]]; then
          # Prefer the ref name; fall back to the pushed object SHA.
          if ! check_tag_object "$local_ref" 2>/dev/null; then
            check_tag_object "$local_sha"
          fi
        elif [[ "$type" != "commit" ]]; then
          echo "git-identity: refusing tag push $local_ref with unexpected object type $type" >&2
          exit 1
        fi
        verify_tag_introduced_ancestry "$local_sha" "${remote_sha:-$ZERO_SHA}"
        continue
      fi
      if [[ "${remote_sha:-$ZERO_SHA}" == "$ZERO_SHA" || -z "${remote_sha:-}" ]]; then
        verify_range "$ZERO_SHA" "$local_sha"
      else
        verify_range "$remote_sha" "$local_sha"
      fi
    done
    ;;
  *)
    echo "usage: $0 commit|tag|verify-tip|verify-range|pre-push" >&2
    exit 2
    ;;
esac
