/* ARexx / rexxsyslib behavioural batch — library + port lifecycle (non-EXEC). */
#include "common.h"

#include <dos/dostags.h>
#include <exec/ports.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <string.h>

struct Library *RexxSysBase;

LONG run_batch_arexx(void)
{
    struct CovState st;
    char out_path[96];
    struct MsgPort *host;
    struct MsgPort *rexx;
    BOOL ok;
    LONG free0, free1;

    strcpy(out_path, STAGING_ROOT);
    strcat(out_path, "/arexx.out");
    cov_init(&st, out_path);

    free0 = AvailMem(MEMF_ANY);
    RexxSysBase = OpenLibrary((CONST_STRPTR) "rexxsyslib.library", 0);
    ok = (RexxSysBase != NULL);
    cov_case(&st, "arexx_open_rexxsyslib", ok,
             ok ? NULL : "OpenLibrary rexxsyslib.library");

    /* Host port lifecycle measured before any RexxMast start (non-persistent). */
    host = CreateMsgPort();
    ok = (host != NULL);
    if (ok) {
        host->mp_Node.ln_Name = (char *) "ATEST_REXX_HOST";
        host->mp_Node.ln_Pri = 0;
        AddPort(host);
    }
    cov_case(&st, "arexx_host_port_create", ok, ok ? NULL : "CreateMsgPort/AddPort");
    if (ok) {
        ok = (FindPort((CONST_STRPTR) "ATEST_REXX_HOST") == host);
        cov_case(&st, "arexx_host_port_find", ok,
                 ok ? NULL : "FindPort host");
        RemPort(host);
        DeleteMsgPort(host);
        ok = (FindPort((CONST_STRPTR) "ATEST_REXX_HOST") == NULL);
        cov_case(&st, "arexx_host_port_delete", ok,
                 ok ? NULL : "port still present");
    } else {
        cov_case(&st, "arexx_host_port_find", FALSE, "no host port");
        cov_case(&st, "arexx_host_port_delete", FALSE, "no host port");
    }

    if (RexxSysBase) {
        CloseLibrary(RexxSysBase);
        RexxSysBase = NULL;
    }
    free1 = AvailMem(MEMF_ANY);
    /* Library open/close can leave small allocator fragmentation. */
    ok = (free1 + 65536 >= free0);
    cov_case(&st, "arexx_reclaim", ok,
             ok ? NULL : "AvailMem not recovered after host port/lib");

    /* RexxMast availability — start once if absent (documented helper). */
    RexxSysBase = OpenLibrary((CONST_STRPTR) "rexxsyslib.library", 0);
    rexx = FindPort((CONST_STRPTR) "REXX");
    if (rexx == NULL) {
        SystemTags(
            (CONST_STRPTR) "SYS:System/RexxMast",
            SYS_Asynch, TRUE,
            SYS_Input, (ULONG)0,
            SYS_Output, (ULONG)0,
            TAG_DONE);
        Delay(50);
        rexx = FindPort((CONST_STRPTR) "REXX");
    }
    if (rexx == NULL) {
        SystemTags(
            (CONST_STRPTR) "C:RexxMast",
            SYS_Asynch, TRUE,
            SYS_Input, (ULONG)0,
            SYS_Output, (ULONG)0,
            TAG_DONE);
        Delay(50);
        rexx = FindPort((CONST_STRPTR) "REXX");
    }
    ok = (rexx != NULL);
    cov_case(&st, "arexx_find_rexx_port", ok,
             ok ? "REXX present" : "FindPort REXX after RexxMast start attempt");
    if (RexxSysBase) {
        CloseLibrary(RexxSysBase);
        RexxSysBase = NULL;
    }

    cov_finish_batch(&st, "arexx");
    cov_close(&st);
    cov_write_done("arexx.done");
    return st.fails;
}
