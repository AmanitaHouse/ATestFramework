/* ARexx behavioural batch — RexxMast, script exec, host port, honest reclaim. */
#include "common.h"

#include <dos/dostags.h>
#include <exec/ports.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <stdio.h>
#include <string.h>

struct Library *RexxSysBase;

static BOOL ensure_rexxmast(void)
{
    struct MsgPort *rexx;

    rexx = FindPort((CONST_STRPTR) "REXX");
    if (rexx)
        return TRUE;
    /* Safe when this harness is executed from RUN_ROOT (Shell-route). Launching
     * RexxMast while CurrentDir is RUN_ROOT/staging holds that drawer until
     * reboot — switch to SYS: before async start so the lock cannot migrate. */
    cov_write_mem_sample("rexxmast.before_start");
    {
        BPTR sys_lock = Lock((CONST_STRPTR) "SYS:", SHARED_LOCK);
        BPTR old_cd = CurrentDir(sys_lock);

        SystemTags(
            (CONST_STRPTR) "SYS:System/RexxMast",
            SYS_Asynch, TRUE,
            SYS_Input, (ULONG)0,
            SYS_Output, (ULONG)0,
            TAG_DONE);
        Delay(50);
        rexx = FindPort((CONST_STRPTR) "REXX");
        if (!rexx) {
            SystemTags(
                (CONST_STRPTR) "C:RexxMast",
                SYS_Asynch, TRUE,
                SYS_Input, (ULONG)0,
                SYS_Output, (ULONG)0,
                TAG_DONE);
            Delay(50);
            rexx = FindPort((CONST_STRPTR) "REXX");
        }
        CurrentDir(old_cd);
        if (sys_lock)
            UnLock(sys_lock);
    }
    cov_write_mem_sample("rexxmast.after_start");
    return (rexx != NULL);
}

LONG run_batch_arexx(void)
{
    struct CovState st;
    char out_path[96];
    struct MsgPort *host;
    BOOL ok;
    BOOL mast_ok;
    LONG free0, free1;
    LONG rc;
    BPTR fh;
    UBYTE buf[80];
    LONG n;
    char detail[64];

    strcpy(out_path, STAGING_ROOT);
    strcat(out_path, "/arexx.out");
    cov_init(&st, out_path);

    RexxSysBase = OpenLibrary((CONST_STRPTR) "rexxsyslib.library", 0);
    ok = (RexxSysBase != NULL);
    cov_case(&st, "arexx_open_rexxsyslib", ok,
             ok ? NULL : "OpenLibrary rexxsyslib.library");

    mast_ok = ensure_rexxmast();
    cov_case(&st, "arexx_find_rexx_port", mast_ok,
             mast_ok ? "REXX present" : "RexxMast unavailable");

    /* Actual ARexx script execution with result assertion.
     * Script + stdout live under RUN_ROOT (not staging, not global T:) so
     * rx/RexxMast cannot lock the deletable suite drawer. */
    {
        BPTR run_lock;

        run_lock = Lock((CONST_STRPTR) RUN_ROOT, SHARED_LOCK);
        if (!run_lock)
            run_lock = CreateDir((CONST_STRPTR) RUN_ROOT);
        if (run_lock)
            UnLock(run_lock);
    }
    DeleteFile((CONST_STRPTR) RUN_ROOT "/atest_ping.rexx");
    DeleteFile((CONST_STRPTR) RUN_ROOT "/atest_rexx_out");
    fh = Open((CONST_STRPTR) RUN_ROOT "/atest_ping.rexx", MODE_NEWFILE);
    ok = (fh != 0);
    if (ok) {
        FPuts(fh, (CONST_STRPTR) "/* ATest ping */\n");
        FPuts(fh, (CONST_STRPTR) "SAY 'ATEST_REXX_OK'\n");
        Close(fh);
    }
    cov_case(&st, "arexx_script_write", ok, ok ? NULL : "write .rexx");

    ok = FALSE;
    if (mast_ok) {
        /* Absolute script paths; keep CurrentDir on SYS: so rx/RexxMast
         * cannot retain a lock on RUN_ROOT. */
        BPTR sys_cd = Lock((CONST_STRPTR) "SYS:", SHARED_LOCK);
        BPTR oldcd2 = CurrentDir(sys_cd);
        rc = System(
            (CONST_STRPTR) "C:rx " RUN_ROOT "/atest_ping.rexx >"
            RUN_ROOT "/atest_rexx_out",
            NULL);
        CurrentDir(oldcd2);
        if (sys_cd)
            UnLock(sys_cd);
        ok = (rc == 0);
        cov_case(&st, "arexx_script_exec", ok, ok ? NULL : "rx rc nonzero");
        if (ok) {
            fh = Open((CONST_STRPTR) RUN_ROOT "/atest_rexx_out", MODE_OLDFILE);
            ok = (fh != 0);
            if (ok) {
                n = Read(fh, buf, (LONG)sizeof(buf) - 1);
                Close(fh);
                if (n < 0)
                    n = 0;
                buf[n] = 0;
                ok = (strstr((char *)buf, "ATEST_REXX_OK") != NULL);
            }
            cov_case(&st, "arexx_script_result", ok,
                     ok ? "ATEST_REXX_OK" : "missing ATEST_REXX_OK");
        } else {
            cov_case(&st, "arexx_script_result", FALSE, "exec failed");
        }
    } else {
        cov_case(&st, "arexx_script_exec", FALSE, "no RexxMast");
        cov_case(&st, "arexx_script_result", FALSE, "no RexxMast");
    }
    DeleteFile((CONST_STRPTR) RUN_ROOT "/atest_ping.rexx");
    DeleteFile((CONST_STRPTR) RUN_ROOT "/atest_rexx_out");
    Delay(10);

    /* Host port lifecycle with honest reclaim (no inflated tolerance).
     * Measure without intervening case-file writes (RAM: block growth). */
    {
        BOOL created = FALSE;
        BOOL found = FALSE;
        BOOL deleted = FALSE;

        Delay(5);
        free0 = AvailMem(MEMF_ANY);
        host = CreateMsgPort();
        created = (host != NULL);
        if (created) {
            host->mp_Node.ln_Name = (char *) "ATEST_REXX_HOST";
            host->mp_Node.ln_Pri = 0;
            AddPort(host);
            found = (FindPort((CONST_STRPTR) "ATEST_REXX_HOST") == host);
            RemPort(host);
            DeleteMsgPort(host);
            deleted = (FindPort((CONST_STRPTR) "ATEST_REXX_HOST") == NULL);
        }
        Delay(5);
        free1 = AvailMem(MEMF_ANY);
        cov_case(&st, "arexx_host_port_create", created,
                 created ? NULL : "CreateMsgPort/AddPort");
        cov_case(&st, "arexx_host_port_find", found,
                 found ? NULL : (created ? "FindPort host" : "no host port"));
        cov_case(&st, "arexx_host_port_delete", deleted,
                 deleted ? NULL : (created ? "port still present" : "no host port"));
        ok = (free1 >= free0 - 512);
        sprintf(detail, "delta=%ld", (long)(free1 - free0));
        cov_case(&st, "arexx_reclaim", ok, detail);
    }

    if (RexxSysBase) {
        CloseLibrary(RexxSysBase);
        RexxSysBase = NULL;
    }

    cov_finish_batch(&st, "arexx");
    cov_close(&st);
    cov_write_done("arexx.done");
    return st.fails;
}
