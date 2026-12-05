/* ARexx behavioural batch — RexxMast, script exec, host port, honest reclaim. */
#include "common.h"

#include <dos/dostags.h>
#include <exec/ports.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <proto/rexxsyslib.h>
#include <rexx/storage.h>
#include <stdio.h>
#include <string.h>

struct RxsLib *RexxSysBase;

static BOOL ensure_rexxmast(void)
{
    struct MsgPort *rexx;
    BPTR sys_lock;
    BPTR old_cd;

    rexx = FindPort((CONST_STRPTR) "REXX");
    if (rexx)
        return TRUE;
    /* Fallback when Shell-route pre-start missed. Always SystemTags with
     * CurrentDir=SYS: so any retained lock lands on SYS: (not session-deleted
     * drawers), never staging or RUN_ROOT. */
    cov_write_mem_sample("rexxmast.before_start");
    sys_lock = Lock((CONST_STRPTR) "SYS:", SHARED_LOCK);
    old_cd = CurrentDir(sys_lock);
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

    RexxSysBase = (struct RxsLib *)OpenLibrary(
        (CONST_STRPTR) "rexxsyslib.library", 0);
    ok = (RexxSysBase != NULL);
    cov_case(&st, "arexx_open_rexxsyslib", ok,
             ok ? NULL : "OpenLibrary rexxsyslib.library");

    mast_ok = ensure_rexxmast();
    cov_case(&st, "arexx_find_rexx_port", mast_ok,
             mast_ok ? "REXX present" : "RexxMast unavailable");

    /* Script + stdout under explicit RAM:T/ (not staging, not RUN_ROOT, not
     * unverified T:). CurrentDir stays on SYS: during rx. */
    DeleteFile((CONST_STRPTR) AREXX_SCRATCH "atest_ping.rexx");
    DeleteFile((CONST_STRPTR) AREXX_SCRATCH "atest_rexx_out");
    fh = Open((CONST_STRPTR) AREXX_SCRATCH "atest_ping.rexx", MODE_NEWFILE);
    ok = (fh != 0);
    if (ok) {
        FPuts(fh, (CONST_STRPTR) "/* ATest ping */\n");
        FPuts(fh, (CONST_STRPTR) "SAY 'ATEST_REXX_OK'\n");
        Close(fh);
    }
    cov_case(&st, "arexx_script_write", ok, ok ? NULL : "write .rexx");

    ok = FALSE;
    if (mast_ok) {
        BPTR sys_cd = Lock((CONST_STRPTR) "SYS:", SHARED_LOCK);
        BPTR oldcd2 = CurrentDir(sys_cd);
        rc = System(
            (CONST_STRPTR) "C:rx " AREXX_SCRATCH "atest_ping.rexx >"
            AREXX_SCRATCH "atest_rexx_out",
            NULL);
        CurrentDir(oldcd2);
        if (sys_cd)
            UnLock(sys_cd);
        ok = (rc == 0);
        cov_case(&st, "arexx_script_exec", ok, ok ? NULL : "rx rc nonzero");
        if (ok) {
            fh = Open((CONST_STRPTR) AREXX_SCRATCH "atest_rexx_out", MODE_OLDFILE);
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
    DeleteFile((CONST_STRPTR) AREXX_SCRATCH "atest_ping.rexx");
    DeleteFile((CONST_STRPTR) AREXX_SCRATCH "atest_rexx_out");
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

    /* Error path: FindPort of a never-registered name must return NULL. */
    {
        struct MsgPort *absent;

        absent = FindPort((CONST_STRPTR) "ATEST_REXX_ABSENT_XYZ");
        ok = (absent == NULL);
        cov_case(&st, "arexx_findport_absent", ok, ok ? NULL : "FindPort hit");
    }

    /*
     * Baseline Exec port PutMsg/GetMsg/ReplyMsg (not a RexxMsg exchange).
     */
    {
        struct MsgPort *a;
        struct MsgPort *b;
        struct Message *m;
        struct Message *got;
        const char *fail = "port PutMsg/GetMsg";

        a = CreateMsgPort();
        b = CreateMsgPort();
        ok = (a != NULL && b != NULL);
        if (!ok)
            fail = "CreateMsgPort";
        if (ok) {
            a->mp_Node.ln_Name = (char *) "ATEST_IPC_A";
            b->mp_Node.ln_Name = (char *) "ATEST_IPC_B";
            AddPort(a);
            AddPort(b);
            ok = (FindPort((CONST_STRPTR) "ATEST_IPC_B") == b);
            if (!ok)
                fail = "FindPort B";
            if (ok) {
                m = (struct Message *)AllocMem(sizeof(struct Message),
                                               MEMF_PUBLIC | MEMF_CLEAR);
                ok = (m != NULL);
                if (!ok)
                    fail = "AllocMem Message";
                if (ok) {
                    m->mn_ReplyPort = a;
                    m->mn_Node.ln_Type = NT_MESSAGE;
                    m->mn_Length = sizeof(struct Message);
                    PutMsg(b, m);
                    WaitPort(b);
                    got = GetMsg(b);
                    ok = (got == m);
                    if (!ok)
                        fail = "GetMsg identity";
                    if (got) {
                        ReplyMsg(got);
                        WaitPort(a);
                        got = GetMsg(a);
                        ok = ok && (got == m);
                        if (got)
                            FreeMem(got, sizeof(struct Message));
                        else if (m)
                            FreeMem(m, sizeof(struct Message));
                    }
                }
            }
            RemPort(a);
            RemPort(b);
            DeleteMsgPort(a);
            DeleteMsgPort(b);
        } else {
            if (a)
                DeleteMsgPort(a);
            if (b)
                DeleteMsgPort(b);
        }
        cov_case(&st, "arexx_ipc_putget_reply", ok, ok ? NULL : fail);
    }

    /*
     * Genuine ARexx interprocess command/result: ADDRESS host receives a
     * RexxMsg (RXCOMM), replies with rm_Result1=0 and optional RESULT string.
     */
    {
        struct MsgPort *rxhost;
        struct RexxMsg *rm;
        BPTR sys_cd;
        BPTR oldcd;
        LONG i;
        const char *fail = "RexxMsg host exchange";
        BOOL exchanged = FALSE;
        BOOL result_ok = FALSE;

        DeleteFile((CONST_STRPTR) AREXX_SCRATCH "atest_host_cmd.rexx");
        DeleteFile((CONST_STRPTR) AREXX_SCRATCH "atest_rx_host_out");

        rxhost = NULL;
        if (!RexxSysBase || !mast_ok) {
            cov_case(&st, "arexx_host_cmd_exchange", FALSE,
                     RexxSysBase ? "no RexxMast" : "no rexxsyslib");
            cov_case(&st, "arexx_host_cmd_result", FALSE, "precondition");
        } else {
            rxhost = CreateMsgPort();
            ok = (rxhost != NULL);
            if (!ok)
                fail = "CreateMsgPort host";
            if (ok) {
                rxhost->mp_Node.ln_Name = (char *) "ATEST_RXCMD";
                rxhost->mp_Node.ln_Pri = 0;
                AddPort(rxhost);
                fh = Open((CONST_STRPTR) AREXX_SCRATCH "atest_host_cmd.rexx",
                          MODE_NEWFILE);
                ok = (fh != 0);
                if (!ok)
                    fail = "write host script";
            }
            if (ok) {
                /* Script uses OPTIONS RESULTS so ADDRESS command returns
                 * RESULT from rm_Result2; SAY marks successful exchange. */
                FPuts(fh, (CONST_STRPTR) "/* ATest RexxMsg host command */\n");
                FPuts(fh, (CONST_STRPTR) "OPTIONS RESULTS\n");
                FPuts(fh, (CONST_STRPTR) "ADDRESS 'ATEST_RXCMD'\n");
                FPuts(fh, (CONST_STRPTR) "'ATEST_PING'\n");
                FPuts(fh, (CONST_STRPTR) "IF RC ~= 0 THEN EXIT 10\n");
                FPuts(fh, (CONST_STRPTR)
                      "IF RESULT ~= 'PONG' THEN EXIT 11\n");
                FPuts(fh, (CONST_STRPTR) "SAY 'ATEST_HOST_OK'\n");
                FPuts(fh, (CONST_STRPTR) "EXIT 0\n");
                Close(fh);
                fh = 0;

                sys_cd = Lock((CONST_STRPTR) "SYS:", SHARED_LOCK);
                oldcd = CurrentDir(sys_cd);
                SystemTags(
                    (CONST_STRPTR) "C:rx " AREXX_SCRATCH
                    "atest_host_cmd.rexx >" AREXX_SCRATCH "atest_rx_host_out",
                    SYS_Asynch, TRUE,
                    SYS_Input, (ULONG)0,
                    SYS_Output, (ULONG)0,
                    TAG_DONE);
                CurrentDir(oldcd);
                if (sys_cd)
                    UnLock(sys_cd);

                rm = NULL;
                for (i = 0; i < 400 && rm == NULL; i++) {
                    rm = (struct RexxMsg *)GetMsg(rxhost);
                    if (rm == NULL)
                        Delay(1);
                }
                ok = (rm != NULL);
                if (!ok)
                    fail = "no RexxMsg from ADDRESS";
                if (ok) {
                    STRPTR arg0;
                    UBYTE *argstr;

                    ok = IsRexxMsg(rm);
                    if (!ok)
                        fail = "IsRexxMsg false";
                    arg0 = ARG0(rm);
                    if (ok && (arg0 == NULL ||
                               strstr((char *)arg0, "ATEST_PING") == NULL)) {
                        ok = FALSE;
                        fail = "ARG0 missing ATEST_PING";
                    }
                    if (ok) {
                        rm->rm_Result1 = 0;
                        rm->rm_Result2 = 0;
                        if (rm->rm_Action & RXFF_RESULT) {
                            argstr = CreateArgstring(
                                (CONST_STRPTR) "PONG", 4);
                            if (argstr == NULL) {
                                ok = FALSE;
                                fail = "CreateArgstring";
                                rm->rm_Result1 = 20;
                            } else {
                                rm->rm_Result2 = (LONG)argstr;
                            }
                        }
                    } else {
                        rm->rm_Result1 = 20;
                        rm->rm_Result2 = 0;
                    }
                    ReplyMsg((struct Message *)rm);
                    exchanged = ok;
                }

                for (i = 0; i < 200 && !result_ok; i++) {
                    fh = Open((CONST_STRPTR) AREXX_SCRATCH "atest_rx_host_out",
                              MODE_OLDFILE);
                    if (fh) {
                        n = Read(fh, buf, (LONG)sizeof(buf) - 1);
                        Close(fh);
                        if (n < 0)
                            n = 0;
                        buf[n] = 0;
                        result_ok =
                            (strstr((char *)buf, "ATEST_HOST_OK") != NULL);
                    } else {
                        Delay(1);
                    }
                }
            }

            if (rxhost) {
                RemPort(rxhost);
                while ((rm = (struct RexxMsg *)GetMsg(rxhost)) != NULL) {
                    rm->rm_Result1 = 20;
                    rm->rm_Result2 = 0;
                    ReplyMsg((struct Message *)rm);
                }
                DeleteMsgPort(rxhost);
            }
            cov_case(&st, "arexx_host_cmd_exchange", exchanged,
                     exchanged ? "RexxMsg ADDRESS+reply" : fail);
            cov_case(&st, "arexx_host_cmd_result", result_ok,
                     result_ok ? "ATEST_HOST_OK" : "missing host result file");
        }
        DeleteFile((CONST_STRPTR) AREXX_SCRATCH "atest_host_cmd.rexx");
        DeleteFile((CONST_STRPTR) AREXX_SCRATCH "atest_rx_host_out");
        Delay(5);
    }

    /*
     * Application command error path: host replies rm_Result1 != 0; script
     * observes nonzero RC and reports ATEST_HOST_ERR (ARexx host contract).
     */
    {
        struct MsgPort *rxhost;
        struct RexxMsg *rm;
        BPTR sys_cd;
        BPTR oldcd;
        LONG i;
        const char *fail = "host error reply";
        BOOL err_ok = FALSE;

        DeleteFile((CONST_STRPTR) AREXX_SCRATCH "atest_host_err.rexx");
        DeleteFile((CONST_STRPTR) AREXX_SCRATCH "atest_rx_err_out");

        rxhost = NULL;
        if (!RexxSysBase || !mast_ok) {
            cov_case(&st, "arexx_host_cmd_error", FALSE, "precondition");
        } else {
            rxhost = CreateMsgPort();
            ok = (rxhost != NULL);
            if (!ok)
                fail = "CreateMsgPort";
            if (ok) {
                rxhost->mp_Node.ln_Name = (char *) "ATEST_RXERR";
                rxhost->mp_Node.ln_Pri = 0;
                AddPort(rxhost);
                fh = Open((CONST_STRPTR) AREXX_SCRATCH "atest_host_err.rexx",
                          MODE_NEWFILE);
                ok = (fh != 0);
                if (!ok)
                    fail = "write err script";
            }
            if (ok) {
                FPuts(fh, (CONST_STRPTR) "/* ATest host error response */\n");
                FPuts(fh, (CONST_STRPTR) "ADDRESS 'ATEST_RXERR'\n");
                FPuts(fh, (CONST_STRPTR) "'ATEST_FAIL'\n");
                FPuts(fh, (CONST_STRPTR) "IF RC = 0 THEN EXIT 12\n");
                FPuts(fh, (CONST_STRPTR) "SAY 'ATEST_HOST_ERR'\n");
                FPuts(fh, (CONST_STRPTR) "EXIT 0\n");
                Close(fh);
                fh = 0;

                sys_cd = Lock((CONST_STRPTR) "SYS:", SHARED_LOCK);
                oldcd = CurrentDir(sys_cd);
                SystemTags(
                    (CONST_STRPTR) "C:rx " AREXX_SCRATCH
                    "atest_host_err.rexx >" AREXX_SCRATCH "atest_rx_err_out",
                    SYS_Asynch, TRUE,
                    SYS_Input, (ULONG)0,
                    SYS_Output, (ULONG)0,
                    TAG_DONE);
                CurrentDir(oldcd);
                if (sys_cd)
                    UnLock(sys_cd);

                rm = NULL;
                for (i = 0; i < 400 && rm == NULL; i++) {
                    rm = (struct RexxMsg *)GetMsg(rxhost);
                    if (rm == NULL)
                        Delay(1);
                }
                ok = (rm != NULL && IsRexxMsg(rm));
                if (!ok)
                    fail = "no RexxMsg";
                if (ok) {
                    rm->rm_Result1 = 15; /* documented nonzero command RC */
                    rm->rm_Result2 = 0;
                    ReplyMsg((struct Message *)rm);
                }

                for (i = 0; i < 200 && !err_ok; i++) {
                    fh = Open((CONST_STRPTR) AREXX_SCRATCH "atest_rx_err_out",
                              MODE_OLDFILE);
                    if (fh) {
                        n = Read(fh, buf, (LONG)sizeof(buf) - 1);
                        Close(fh);
                        if (n < 0)
                            n = 0;
                        buf[n] = 0;
                        err_ok =
                            (strstr((char *)buf, "ATEST_HOST_ERR") != NULL);
                    } else {
                        Delay(1);
                    }
                }
                if (!err_ok)
                    fail = "missing ATEST_HOST_ERR";
            }
            if (rxhost) {
                RemPort(rxhost);
                while ((rm = (struct RexxMsg *)GetMsg(rxhost)) != NULL) {
                    rm->rm_Result1 = 20;
                    rm->rm_Result2 = 0;
                    ReplyMsg((struct Message *)rm);
                }
                DeleteMsgPort(rxhost);
            }
            cov_case(&st, "arexx_host_cmd_error", err_ok,
                     err_ok ? "RC nonzero from host" : fail);
        }
        DeleteFile((CONST_STRPTR) AREXX_SCRATCH "atest_host_err.rexx");
        DeleteFile((CONST_STRPTR) AREXX_SCRATCH "atest_rx_err_out");
        Delay(5);
    }

    if (RexxSysBase) {
        CloseLibrary((struct Library *)RexxSysBase);
        RexxSysBase = NULL;
    }

    cov_finish_batch(&st, "arexx");
    cov_close(&st);
    cov_write_done("arexx.done");
    return st.fails;
}
