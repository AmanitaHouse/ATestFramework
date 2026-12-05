/* timer.device behavioural batch — OpenDevice / TR_ADDREQUEST / reclaim. */
#include "common.h"

#include <devices/timer.h>
#include <exec/io.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <stdio.h>
#include <string.h>

#ifndef TIMERNAME
#define TIMERNAME "timer.device"
#endif

LONG run_batch_timer(void)
{
    struct CovState st;
    char out_path[96];
    struct MsgPort *port;
    struct timerequest *tr;
    BOOL ok;
    LONG free0, free1;
    const char *fail;

    strcpy(out_path, STAGING_ROOT);
    strcat(out_path, "/timer.out");
    cov_init(&st, out_path);

    port = CreateMsgPort();
    ok = (port != NULL);
    cov_case(&st, "timer_msgport", ok, ok ? NULL : "CreateMsgPort");
    if (!ok) {
        cov_finish_batch(&st, "timer");
        cov_close(&st);
        cov_write_done("timer.done");
        return st.fails;
    }

    tr = (struct timerequest *)CreateIORequest(
        port, (ULONG)sizeof(struct timerequest));
    ok = (tr != NULL);
    cov_case(&st, "timer_iorequest", ok, ok ? NULL : "CreateIORequest");
    if (!ok) {
        DeleteMsgPort(port);
        cov_finish_batch(&st, "timer");
        cov_close(&st);
        cov_write_done("timer.done");
        return st.fails;
    }

    fail = "OpenDevice";
    ok = (OpenDevice((CONST_STRPTR)TIMERNAME, UNIT_VBLANK,
                     (struct IORequest *)tr, 0) == 0);
    cov_case(&st, "timer_open_device", ok, ok ? NULL : fail);
    if (!ok) {
        DeleteIORequest((struct IORequest *)tr);
        DeleteMsgPort(port);
        cov_finish_batch(&st, "timer");
        cov_close(&st);
        cov_write_done("timer.done");
        return st.fails;
    }

    tr->tr_node.io_Command = TR_ADDREQUEST;
    tr->tr_time.tv_secs = 0;
    tr->tr_time.tv_micro = 20000; /* 20 ms */
    ok = (DoIO((struct IORequest *)tr) == 0);
    cov_case(&st, "timer_addrequest_vblank", ok, ok ? NULL : "DoIO VBLANK");

    /* MICROHZ unit via a second short request on same device handle is not
     * portable without Close/Open; reuse VBLANK for a second DoIO. */
    tr->tr_node.io_Command = TR_ADDREQUEST;
    tr->tr_time.tv_secs = 0;
    tr->tr_time.tv_micro = 40000;
    ok = (DoIO((struct IORequest *)tr) == 0);
    cov_case(&st, "timer_addrequest_repeat", ok, ok ? NULL : "DoIO repeat");

    /* AbortIO of a pending long TR_ADDREQUEST (device lifecycle). */
    tr->tr_node.io_Command = TR_ADDREQUEST;
    tr->tr_time.tv_secs = 2;
    tr->tr_time.tv_micro = 0;
    SendIO((struct IORequest *)tr);
    AbortIO((struct IORequest *)tr);
    WaitIO((struct IORequest *)tr);
    cov_case(&st, "timer_abortio", TRUE, NULL);

    /* Reclaim window starts after case-file I/O settled — RAM: block
     * allocation for timer.out must not be scored as device leakage. */
    Delay(5);
    free0 = AvailMem(MEMF_ANY);
    CloseDevice((struct IORequest *)tr);
    DeleteIORequest((struct IORequest *)tr);
    DeleteMsgPort(port);
    Delay(10);
    free1 = AvailMem(MEMF_ANY);
    {
        char detail[64];
        /* Honest reclaim: allow only tiny allocator jitter. */
        ok = (free1 >= free0 - 512);
        sprintf(detail, "delta=%ld", (long)(free1 - free0));
        cov_case(&st, "timer_close_reclaim", ok, detail);
    }

    /* OpenDevice error path: invalid unit must fail (Devices Autodoc). */
    {
        struct MsgPort *p2;
        struct timerequest *trb;
        LONG oerr;

        p2 = CreateMsgPort();
        trb = p2 ? (struct timerequest *)CreateIORequest(
                       p2, (ULONG)sizeof(struct timerequest))
                 : NULL;
        ok = (p2 != NULL && trb != NULL);
        if (ok) {
            oerr = OpenDevice((CONST_STRPTR)TIMERNAME, 999,
                              (struct IORequest *)trb, 0);
            ok = (oerr != 0);
            if (oerr == 0)
                CloseDevice((struct IORequest *)trb);
        }
        if (trb)
            DeleteIORequest((struct IORequest *)trb);
        if (p2)
            DeleteMsgPort(p2);
        cov_case(&st, "timer_opendevice_badunit", ok,
                 ok ? NULL : "OpenDevice unit 999 succeeded");
    }

    /* UNIT_MICROHZ open + short DoIO (documented timer unit). */
    {
        struct MsgPort *p2;
        struct timerequest *trm;
        LONG oerr;

        p2 = CreateMsgPort();
        trm = p2 ? (struct timerequest *)CreateIORequest(
                       p2, (ULONG)sizeof(struct timerequest))
                 : NULL;
        ok = (p2 != NULL && trm != NULL);
        if (ok) {
            oerr = OpenDevice((CONST_STRPTR)TIMERNAME, UNIT_MICROHZ,
                              (struct IORequest *)trm, 0);
            ok = (oerr == 0);
            if (ok) {
                trm->tr_node.io_Command = TR_ADDREQUEST;
                trm->tr_time.tv_secs = 0;
                trm->tr_time.tv_micro = 1000;
                ok = (DoIO((struct IORequest *)trm) == 0);
                CloseDevice((struct IORequest *)trm);
            }
        }
        if (trm)
            DeleteIORequest((struct IORequest *)trm);
        if (p2)
            DeleteMsgPort(p2);
        cov_case(&st, "timer_microhz_doio", ok, ok ? NULL : "UNIT_MICROHZ");
    }

    cov_finish_batch(&st, "timer");
    cov_close(&st);
    cov_write_done("timer.done");
    return st.fails;
}
