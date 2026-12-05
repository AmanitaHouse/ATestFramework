#include "common.h"

#include <proto/dos.h>
#include <proto/exec.h>
#include <string.h>

struct IntuitionBase *IntuitionBase;
struct GfxBase *GfxBase;
struct Library *LayersBase;
struct Library *WorkbenchBase;
struct Library *IconBase;

void cov_init(struct CovState *st, const char *out_path)
{
    st->fails = 0;
    st->cases = 0;
    st->passes = 0;
    st->out = Open((CONST_STRPTR)out_path, MODE_NEWFILE);
}

void cov_close(struct CovState *st)
{
    if (st->out) {
        Close(st->out);
        st->out = 0;
    }
}

void cov_case(struct CovState *st, const char *id, BOOL ok, const char *detail)
{
    st->cases++;
    if (ok) {
        st->passes++;
        if (st->out) {
            if (detail && detail[0])
                FPrintf(st->out, (CONST_STRPTR) "CASE %s PASS %s\n",
                        (ULONG)id, (ULONG)detail);
            else
                FPrintf(st->out, (CONST_STRPTR) "CASE %s PASS\n", (ULONG)id);
        }
    } else {
        st->fails++;
        if (st->out) {
            if (detail && detail[0])
                FPrintf(st->out, (CONST_STRPTR) "CASE %s FAIL %s\n",
                        (ULONG)id, (ULONG)detail);
            else
                FPrintf(st->out, (CONST_STRPTR) "CASE %s FAIL\n", (ULONG)id);
        }
    }
}

void cov_inconclusive(struct CovState *st, const char *id, const char *detail)
{
    st->cases++;
    /* Does not increment fails — invalid precondition, not an OS defect. */
    if (st->out) {
        if (detail && detail[0])
            FPrintf(st->out, (CONST_STRPTR) "CASE %s INCONCLUSIVE %s\n",
                    (ULONG)id, (ULONG)detail);
        else
            FPrintf(st->out, (CONST_STRPTR) "CASE %s INCONCLUSIVE\n",
                    (ULONG)id);
    }
}

void cov_finish_batch(struct CovState *st, const char *batch_id)
{
    const char *tok = (st->fails == 0 && st->cases > 0)
                          ? BATCH_PASS_TOKEN
                          : BATCH_FAIL_TOKEN;
    if (st->out) {
        FPrintf(st->out,
                (CONST_STRPTR) "BATCH %s cases=%ld passes=%ld fails=%ld %s\n",
                (ULONG)batch_id, st->cases, st->passes, st->fails, (ULONG)tok);
    }
}

BOOL cov_ensure_staging(void)
{
    BPTR lock;

    lock = Lock((CONST_STRPTR)STAGING_ROOT, SHARED_LOCK);
    if (lock) {
        UnLock(lock);
        return TRUE;
    }
    lock = CreateDir((CONST_STRPTR)STAGING_ROOT);
    if (!lock)
        return FALSE;
    UnLock(lock);
    return TRUE;
}

void cov_write_done(const char *name)
{
    char path[128];
    BPTR fh;

    strcpy(path, STAGING_ROOT);
    strcat(path, "/");
    strcat(path, name);
    fh = Open((CONST_STRPTR)path, MODE_NEWFILE);
    if (!fh)
        return;
    FPuts(fh, (CONST_STRPTR) "DONE\n");
    Close(fh);
}

void cov_write_suite_token(BOOL ok)
{
    char path[128];
    BPTR fh;

    strcpy(path, STAGING_ROOT);
    strcat(path, "/suite.token");
    fh = Open((CONST_STRPTR)path, MODE_NEWFILE);
    if (!fh)
        return;
    FPuts(fh, ok ? (CONST_STRPTR)SUITE_PASS_TOKEN : (CONST_STRPTR)SUITE_FAIL_TOKEN);
    FPuts(fh, (CONST_STRPTR) "\n");
    Close(fh);
}

void cov_write_process_rc(LONG rc)
{
    char path[128];
    BPTR fh;

    strcpy(path, STAGING_ROOT);
    strcat(path, "/suite.rc");
    fh = Open((CONST_STRPTR)path, MODE_NEWFILE);
    if (!fh)
        return;
    FPrintf(fh, (CONST_STRPTR) "%ld\n", rc);
    Close(fh);
}

BOOL cov_write_host_req(const char *name, const char *body)
{
    char path[128];
    BPTR fh;

    strcpy(path, STAGING_ROOT);
    strcat(path, "/");
    strcat(path, name);
    fh = Open((CONST_STRPTR)path, MODE_NEWFILE);
    if (!fh)
        return FALSE;
    if (body && body[0])
        FPuts(fh, (CONST_STRPTR)body);
    Close(fh);
    return TRUE;
}

BOOL cov_wait_host_ack(const char *name, LONG ticks)
{
    char path[128];
    BPTR lock;
    LONG i;

    strcpy(path, STAGING_ROOT);
    strcat(path, "/");
    strcat(path, name);
    for (i = 0; i < ticks; i++) {
        lock = Lock((CONST_STRPTR)path, SHARED_LOCK);
        if (lock) {
            UnLock(lock);
            return TRUE;
        }
        Delay(1);
    }
    return FALSE;
}

void cov_write_mem_sample(const char *tag)
{
    char path[160];
    BPTR fh;
    LONG freeb;

    if (!tag || !tag[0])
        return;
    strcpy(path, STAGING_ROOT);
    strcat(path, "/mem.");
    strcat(path, tag);
    fh = Open((CONST_STRPTR)path, MODE_NEWFILE);
    if (!fh)
        return;
    freeb = AvailMem(MEMF_ANY);
    FPrintf(fh, (CONST_STRPTR) "%ld\n", freeb);
    Close(fh);
}
