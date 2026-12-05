# Fail closed unless Git author/committer/tagger matches the authorised identity.
param(
    [ValidateSet("commit", "tag", "verify-tip")]
    [string]$Mode = "commit"
)

$ErrorActionPreference = "Stop"
$CanonName = "AmanitaHouse"
$CanonEmail = "226066545+AmanitaHouse@users.noreply.github.com"
$WebName = "GitHub"
$WebEmail = "noreply@github.com"

function Test-Canon([string]$Name, [string]$Email) {
    return ($Name -eq $CanonName -and $Email -eq $CanonEmail)
}
function Test-Web([string]$Name, [string]$Email) {
    return ($Name -eq $WebName -and $Email -eq $WebEmail)
}

function Get-GitConfig([string]$Key) {
    $v = git config --get $Key 2>$null
    if ($LASTEXITCODE -ne 0) { return "" }
    return [string]$v
}

switch ($Mode) {
    "commit" {
        $an = if ($env:GIT_AUTHOR_NAME) { $env:GIT_AUTHOR_NAME } else { Get-GitConfig "user.name" }
        $ae = if ($env:GIT_AUTHOR_EMAIL) { $env:GIT_AUTHOR_EMAIL } else { Get-GitConfig "user.email" }
        $cn = if ($env:GIT_COMMITTER_NAME) { $env:GIT_COMMITTER_NAME } elseif ($env:GIT_AUTHOR_NAME) { $env:GIT_AUTHOR_NAME } else { Get-GitConfig "user.name" }
        $ce = if ($env:GIT_COMMITTER_EMAIL) { $env:GIT_COMMITTER_EMAIL } elseif ($env:GIT_AUTHOR_EMAIL) { $env:GIT_AUTHOR_EMAIL } else { Get-GitConfig "user.email" }
        if (-not (Test-Canon $an $ae)) {
            Write-Error "git-identity: refused author '$an <$ae>'; required '$CanonName <$CanonEmail>'"
        }
        if (-not (Test-Canon $cn $ce)) {
            Write-Error "git-identity: refused committer '$cn <$ce>' for local commit; required '$CanonName <$CanonEmail>' (GitHub <$WebEmail> is valid only on GitHub web-flow merges)"
        }
    }
    "tag" {
        $tn = if ($env:GIT_COMMITTER_NAME) { $env:GIT_COMMITTER_NAME } else { Get-GitConfig "user.name" }
        $te = if ($env:GIT_COMMITTER_EMAIL) { $env:GIT_COMMITTER_EMAIL } else { Get-GitConfig "user.email" }
        if (-not (Test-Canon $tn $te)) {
            Write-Error "git-identity: refused tagger '$tn <$te>'; required '$CanonName <$CanonEmail>'"
        }
    }
    "verify-tip" {
        $an = git log -1 --format=%an
        $ae = git log -1 --format=%ae
        $cn = git log -1 --format=%cn
        $ce = git log -1 --format=%ce
        if (-not (Test-Canon $an $ae)) {
            Write-Error "git-identity: HEAD author is not canonical: $an <$ae>"
        }
        if (-not (Test-Canon $cn $ce) -and -not (Test-Web $cn $ce)) {
            Write-Error "git-identity: HEAD committer is neither canonical nor GitHub web-flow: $cn <$ce>"
        }
    }
}
