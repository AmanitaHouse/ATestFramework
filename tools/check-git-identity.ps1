# Fail closed unless Git author/committer/tagger matches the authorised identity.
# Prefer Git's resolved identities (`git var`) over ad-hoc config reads.
param(
    [ValidateSet("commit", "tag", "verify-tip", "verify-range", "pre-push")]
    [string]$Mode = "commit",
    [string]$OldSha = "",
    [string]$NewSha = ""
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

function Get-IdentParts([string]$Kind) {
    $ident = (git var $Kind 2>$null)
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($ident)) {
        throw "git-identity: unable to resolve $Kind via git var"
    }
    if ($ident -notmatch '^(.*) <([^>]+)>') {
        throw "git-identity: unparseable $Kind: $ident"
    }
    return @{ Name = $Matches[1]; Email = $Matches[2] }
}

function Test-CommitObject([string]$Sha) {
    $an = git log -1 --format=%an $Sha
    $ae = git log -1 --format=%ae $Sha
    $cn = git log -1 --format=%cn $Sha
    $ce = git log -1 --format=%ce $Sha
    if (-not (Test-Canon $an $ae)) {
        throw "git-identity: commit $Sha author not canonical: $an <$ae>"
    }
    if (-not (Test-Canon $cn $ce) -and -not (Test-Web $cn $ce)) {
        throw "git-identity: commit $Sha committer neither canonical nor GitHub web-flow: $cn <$ce>"
    }
}

switch ($Mode) {
    "commit" {
        $a = Get-IdentParts "GIT_AUTHOR_IDENT"
        $c = Get-IdentParts "GIT_COMMITTER_IDENT"
        if (-not (Test-Canon $a.Name $a.Email)) {
            Write-Error "git-identity: refused resolved author '$($a.Name) <$($a.Email)>'; required '$CanonName <$CanonEmail>'"
        }
        if (-not (Test-Canon $c.Name $c.Email)) {
            Write-Error "git-identity: refused resolved committer '$($c.Name) <$($c.Email)>' for local commit; required '$CanonName <$CanonEmail>' (GitHub <$WebEmail> is valid only on GitHub web-flow merges)"
        }
    }
    "tag" {
        $c = Get-IdentParts "GIT_COMMITTER_IDENT"
        if (-not (Test-Canon $c.Name $c.Email)) {
            Write-Error "git-identity: refused resolved tagger '$($c.Name) <$($c.Email)>'; required '$CanonName <$CanonEmail>'"
        }
    }
    "verify-tip" {
        Test-CommitObject "HEAD"
    }
    "verify-range" {
        if ([string]::IsNullOrWhiteSpace($NewSha)) {
            throw "usage: check-git-identity.ps1 -Mode verify-range -OldSha <old|000..0> -NewSha <new>"
        }
        $range = if ([string]::IsNullOrWhiteSpace($OldSha) -or ($OldSha -match '^0+$')) {
            $NewSha
        } else {
            "$OldSha..$NewSha"
        }
        $shas = git rev-list $range
        foreach ($sha in $shas) {
            if ($sha) { Test-CommitObject $sha }
        }
    }
    "pre-push" {
        $zero = "0000000000000000000000000000000000000000"
        $input = [Console]::In.ReadToEnd()
        foreach ($line in ($input -split "`n")) {
            $line = $line.Trim()
            if (-not $line) { continue }
            $parts = $line -split "\s+"
            if ($parts.Count -lt 4) { continue }
            $localRef, $localSha, $remoteRef, $remoteSha = $parts[0..3]
            if ($localSha -eq $zero) { continue }
            if ($localRef -like "refs/tags/*") {
                $type = git cat-file -t $localSha 2>$null
                if ($type -eq "tag") {
                    $tn = git for-each-ref --format="%(taggername)" $localRef
                    $te = (git for-each-ref --format="%(taggeremail)" $localRef).Trim("<", ">")
                    if (-not (Test-Canon $tn $te)) {
                        throw "git-identity: tag $localRef tagger not canonical: $tn <$te>"
                    }
                    Test-CommitObject "${localSha}^{commit}"
                } else {
                    Test-CommitObject $localSha
                }
                continue
            }
            if ($remoteSha -eq $zero -or [string]::IsNullOrWhiteSpace($remoteSha)) {
                & $PSCommandPath -Mode verify-range -OldSha $zero -NewSha $localSha
            } else {
                & $PSCommandPath -Mode verify-range -OldSha $remoteSha -NewSha $localSha
            }
        }
    }
}
