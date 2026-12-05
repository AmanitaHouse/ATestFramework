#!/usr/bin/env bash
# Fail closed unless Git author/committer/tagger matches the authorised identity.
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

case "$mode" in
  commit)
    an="$(git config --get user.name || true)"
    ae="$(git config --get user.email || true)"
    an="${GIT_AUTHOR_NAME:-$an}"
    ae="${GIT_AUTHOR_EMAIL:-$ae}"
    cn="${GIT_COMMITTER_NAME:-${GIT_AUTHOR_NAME:-$(git config --get user.name || true)}}"
    ce="${GIT_COMMITTER_EMAIL:-${GIT_AUTHOR_EMAIL:-$(git config --get user.email || true)}}"

    if ! canon_ok "$an" "$ae"; then
      echo "git-identity: refused author '$an <$ae>'" >&2
      echo "git-identity: required '$CANON_NAME <$CANON_EMAIL>'" >&2
      exit 1
    fi
    if ! canon_ok "$cn" "$ce"; then
      echo "git-identity: refused committer '$cn <$ce>' for local commit" >&2
      echo "git-identity: required '$CANON_NAME <$CANON_EMAIL>'" >&2
      echo "git-identity: note: GitHub <$WEB_EMAIL> is valid only on GitHub web-flow merges" >&2
      exit 1
    fi
    ;;
  tag)
    tn="${GIT_COMMITTER_NAME:-$(git config --get user.name || true)}"
    te="${GIT_COMMITTER_EMAIL:-$(git config --get user.email || true)}"
    if ! canon_ok "$tn" "$te"; then
      echo "git-identity: refused tagger '$tn <$te>'" >&2
      echo "git-identity: required '$CANON_NAME <$CANON_EMAIL>'" >&2
      exit 1
    fi
    ;;
  verify-tip)
    an="$(git log -1 --format=%an)"
    ae="$(git log -1 --format=%ae)"
    cn="$(git log -1 --format=%cn)"
    ce="$(git log -1 --format=%ce)"
    if ! canon_ok "$an" "$ae"; then
      echo "git-identity: HEAD author is not canonical: $an <$ae>" >&2
      exit 1
    fi
    if ! canon_ok "$cn" "$ce" && ! web_ok "$cn" "$ce"; then
      echo "git-identity: HEAD committer is neither canonical nor GitHub web-flow: $cn <$ce>" >&2
      exit 1
    fi
    ;;
  *)
    echo "usage: $0 commit|tag|verify-tip" >&2
    exit 2
    ;;
esac
