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
$ZeroSha = "0000000000000000000000000000000000000000"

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
    $an = git log -1 --format=%an $Sha 2>$null
    if ($LASTEXITCODE -ne 0) { throw "git-identity: failed to read author for $Sha" }
    $ae = git log -1 --format=%ae $Sha 2>$null
    if ($LASTEXITCODE -ne 0) { throw "git-identity: failed to read author email for $Sha" }
    $cn = git log -1 --format=%cn $Sha 2>$null
    if ($LASTEXITCODE -ne 0) { throw "git-identity: failed to read committer for $Sha" }
    $ce = git log -1 --format=%ce $Sha 2>$null
    if ($LASTEXITCODE -ne 0) { throw "git-identity: failed to read committer email for $Sha" }
    if (-not (Test-Canon $an $ae)) {
        throw "git-identity: commit $Sha author not canonical: $an <$ae>"
    }
    if (-not (Test-Canon $cn $ce) -and -not (Test-Web $cn $ce)) {
        throw "git-identity: commit $Sha committer neither canonical nor GitHub web-flow: $cn <$ce>"
    }
}

function Get-CommitList {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$RevListArgs)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $out = & git rev-list @RevListArgs 2>&1
    $rc = $LASTEXITCODE
    $ErrorActionPreference = $prev
    if ($rc -ne 0) {
        throw "git-identity: failed to enumerate ancestry (git rev-list exit $rc; args: $($RevListArgs -join ' ')): $out"
    }
    return @($out | Where-Object { $_ -and ($_ -as [string]).Trim() -ne "" })
}

function Test-CommitRange([string]$Old, [string]$New) {
    if ([string]::IsNullOrWhiteSpace($New)) {
        throw "git-identity: verify-range requires a new tip"
    }
    $shas = if ([string]::IsNullOrWhiteSpace($Old) -or ($Old -match '^0+$')) {
        Get-CommitList $New
    } else {
        Get-CommitList "$Old..$New"
    }
    foreach ($sha in $shas) {
        Test-CommitObject $sha
    }
}

function Test-TagIntroducedAncestry([string]$LocalSha, [string]$RemoteSha) {
    $commit = git rev-parse "$LocalSha^{commit}" 2>$null
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($commit)) {
        throw "git-identity: cannot resolve tagged commit from $LocalSha"
    }
    if ([string]::IsNullOrWhiteSpace($RemoteSha) -or $RemoteSha -eq $ZeroSha) {
        $remotes = @(git rev-parse --remotes 2>$null)
        if ($remotes.Count -gt 0) {
            $shas = Get-CommitList $commit "--not" "--remotes"
            foreach ($sha in $shas) { Test-CommitObject $sha }
        } else {
            Test-CommitRange $ZeroSha $commit
        }
    } else {
        $oldCommit = git rev-parse "$RemoteSha^{commit}" 2>$null
        if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($oldCommit)) {
            throw "git-identity: cannot resolve previous remote tag commit from $RemoteSha"
        }
        Test-CommitRange $oldCommit $commit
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
        Test-CommitRange $OldSha $NewSha
    }
    "pre-push" {
        $inputText = [Console]::In.ReadToEnd()
        foreach ($line in ($inputText -split "`n")) {
            $line = $line.Trim()
            if (-not $line) { continue }
            $parts = $line -split "\s+"
            if ($parts.Count -lt 4) { continue }
            $localRef, $localSha, $remoteRef, $remoteSha = $parts[0..3]
            if ($localSha -eq $ZeroSha) { continue }
            if ($localRef -like "refs/tags/*") {
                $type = git cat-file -t $localSha 2>$null
                if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($type)) {
                    throw "git-identity: cannot determine type of $localSha for $localRef"
                }
                if ($type -eq "tag") {
                    $tagObj = git rev-parse $localRef 2>$null
                    if ($LASTEXITCODE -ne 0) { $tagObj = $localSha }
                    $taggerLine = (git cat-file tag $tagObj | Select-String -Pattern '^tagger ').ToString() -replace '^tagger ', ''
                    if ($taggerLine -notmatch '^(.*) <([^>]+)>') {
                        throw "git-identity: unparseable tagger for $localRef"
                    }
                    if (-not (Test-Canon $Matches[1] $Matches[2])) {
                        throw "git-identity: tag $localRef tagger not canonical: $($Matches[1]) <$($Matches[2])>"
                    }
                } elseif ($type -ne "commit") {
                    throw "git-identity: refusing tag push $localRef with unexpected object type $type"
                }
                Test-TagIntroducedAncestry $localSha $(if ($remoteSha) { $remoteSha } else { $ZeroSha })
                continue
            }
            if ($remoteSha -eq $ZeroSha -or [string]::IsNullOrWhiteSpace($remoteSha)) {
                Test-CommitRange $ZeroSha $localSha
            } else {
                Test-CommitRange $remoteSha $localSha
            }
        }
    }
}
