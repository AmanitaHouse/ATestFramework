/* Asynchronous I/O behavioural batch — SendIO / CheckIO / WaitIO / AbortIO. */
#include "common.h"

#include <devices/timer.h>
#include <exec/errors.h>
#include <exec/io.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <proto/timer.h>
#include <stdio.h>
#include <string.h>

#ifndef TIMERNAME
#define TIMERNAME "timer.device"
#endif

extern struct Device *TimerBase;

static ULONG async_timeval_ms(const struct timeval *t)
{
    return (ULONG)(t->tv_secs * 1000UL + t->tv_micro / 1000UL);
}

LONG run_batch_asyncio(void)
{
    struct CovState st;
    char out_path[96];
    struct MsgPort *port;
    struct timerequest *tr;
    struct timerequest *tr2;
    BOOL ok;
    LONG i;
    const char *fail;

    strcpy(out_path, STAGING_ROOT);
    strcat(out_path, "/asyncio.out");
    cov_init(&st, out_path);

    port = CreateMsgPort();
    tr = port ? (struct timerequest *)CreateIORequest(
                    port, (ULONG)sizeof(struct timerequest))
              : NULL;
    ok = (port != NULL && tr != NULL);
    cov_case(&st, "async_setup", ok, ok ? NULL : "port/ioreq");
    if (!ok) {
        if (tr)
            DeleteIORequest((struct IORequest *)tr);
        if (port)
            DeleteMsgPort(port);
        cov_finish_batch(&st, "asyncio");
        cov_close(&st);
        cov_write_done("asyncio.done");
        return st.fails;
    }

    fail = "OpenDevice";
    ok = (OpenDevice((CONST_STRPTR)TIMERNAME, UNIT_VBLANK,
                     (struct IORequest *)tr, 0) == 0);
    cov_case(&st, "async_open_timer", ok, ok ? NULL : fail);
    if (!ok) {
        DeleteIORequest((struct IORequest *)tr);
        DeleteMsgPort(port);
        cov_finish_batch(&st, "asyncio");
        cov_close(&st);
        cov_write_done("asyncio.done");
        return st.fails;
    }
    TimerBase = tr->tr_node.io_Device;

    /* SendIO → WaitIO completion (asynchronous request lifecycle). */
    tr->tr_node.io_Command = TR_ADDREQUEST;
    tr->tr_time.tv_secs = 0;
    tr->tr_time.tv_micro = 30000;
    SendIO((struct IORequest *)tr);
    ok = (WaitIO((struct IORequest *)tr) == 0);
    cov_case(&st, "async_sendio_waitio", ok, ok ? NULL : "SendIO/WaitIO");

    /* SendIO → poll CheckIO → WaitIO. */
    tr->tr_node.io_Command = TR_ADDREQUEST;
    tr->tr_time.tv_secs = 0;
    tr->tr_time.tv_micro = 50000;
    SendIO((struct IORequest *)tr);
    ok = FALSE;
    for (i = 0; i < 200; i++) {
        if (CheckIO((struct IORequest *)tr)) {
            ok = TRUE;
            break;
        }
        Delay(1);
    }
    if (WaitIO((struct IORequest *)tr) != 0)
        ok = FALSE;
    cov_case(&st, "async_checkio_complete", ok, ok ? NULL : "CheckIO/WaitIO");

    /* Overlapping second request on a separate IORequest (same device unit). */
    tr2 = (struct timerequest *)CreateIORequest(
        port, (ULONG)sizeof(struct timerequest));
    ok = (tr2 != NULL);
    if (ok) {
        ok = (OpenDevice((CONST_STRPTR)TIMERNAME, UNIT_VBLANK,
                         (struct IORequest *)tr2, 0) == 0);
        if (!ok)
            fail = "OpenDevice tr2";
    } else {
        fail = "CreateIORequest tr2";
    }
    if (ok) {
        tr->tr_node.io_Command = TR_ADDREQUEST;
        tr->tr_time.tv_secs = 0;
        tr->tr_time.tv_micro = 80000;
        tr2->tr_node.io_Command = TR_ADDREQUEST;
        tr2->tr_time.tv_secs = 0;
        tr2->tr_time.tv_micro = 40000;
        SendIO((struct IORequest *)tr);
        SendIO((struct IORequest *)tr2);
        ok = (WaitIO((struct IORequest *)tr2) == 0) &&
             (WaitIO((struct IORequest *)tr) == 0);
        if (!ok)
            fail = "overlap WaitIO";
        CloseDevice((struct IORequest *)tr2);
        DeleteIORequest((struct IORequest *)tr2);
    } else if (tr2) {
        DeleteIORequest((struct IORequest *)tr2);
    }
    cov_case(&st, "async_overlap_two_requests", ok, ok ? NULL : fail);

    /*
     * AbortIO oracle: pending state, IOERR_ABORTED completion status, and
     * elapsed time well below the scheduled TR_ADDREQUEST duration.
     */
    {
        struct timeval t0, t1;
        ULONG elapsed;
        BYTE werr;
        BOOL pending;
        char detail[96];

        tr->tr_node.io_Command = TR_ADDREQUEST;
        tr->tr_time.tv_secs = 3;
        tr->tr_time.tv_micro = 0;
        GetSysTime(&t0);
        SendIO((struct IORequest *)tr);
        pending = (CheckIO((struct IORequest *)tr) == NULL);
        AbortIO((struct IORequest *)tr);
        werr = WaitIO((struct IORequest *)tr);
        GetSysTime(&t1);
        elapsed = async_timeval_ms(&t1) - async_timeval_ms(&t0);
        ok = pending &&
             (werr == (BYTE)IOERR_ABORTED) &&
             (tr->tr_node.io_Error == (BYTE)IOERR_ABORTED) &&
             (elapsed < 1500UL);
        sprintf(detail, "pend=%d werr=%d ioerr=%d el=%lu",
                (int)pending, (int)werr, (int)tr->tr_node.io_Error,
                (unsigned long)elapsed);
        cov_case(&st, "async_abortio", ok, detail);
    }

    /* CheckIO while request still pending must return NULL (not complete). */
    tr->tr_node.io_Command = TR_ADDREQUEST;
    tr->tr_time.tv_secs = 1;
    tr->tr_time.tv_micro = 0;
    SendIO((struct IORequest *)tr);
    ok = (CheckIO((struct IORequest *)tr) == NULL);
    AbortIO((struct IORequest *)tr);
    WaitIO((struct IORequest *)tr);
    cov_case(&st, "async_checkio_pending", ok, ok ? NULL : "CheckIO non-NULL early");

    /*
     * Concurrent device ops: abort a long request while a peer short request
     * completes normally (documented AbortIO + WaitIO lifecycle).
     */
    tr2 = (struct timerequest *)CreateIORequest(
        port, (ULONG)sizeof(struct timerequest));
    ok = (tr2 != NULL);
    if (ok) {
        ok = (OpenDevice((CONST_STRPTR)TIMERNAME, UNIT_VBLANK,
                         (struct IORequest *)tr2, 0) == 0);
        if (!ok)
            fail = "OpenDevice peer";
    } else {
        fail = "CreateIORequest peer";
    }
    if (ok) {
        BYTE e1, e2;

        tr->tr_node.io_Command = TR_ADDREQUEST;
        tr->tr_time.tv_secs = 3;
        tr->tr_time.tv_micro = 0;
        tr2->tr_node.io_Command = TR_ADDREQUEST;
        tr2->tr_time.tv_secs = 0;
        tr2->tr_time.tv_micro = 40000;
        SendIO((struct IORequest *)tr);
        SendIO((struct IORequest *)tr2);
        AbortIO((struct IORequest *)tr);
        e2 = WaitIO((struct IORequest *)tr2);
        e1 = WaitIO((struct IORequest *)tr);
        ok = (e1 == (BYTE)IOERR_ABORTED) && (e2 == 0);
        if (!ok)
            fail = "abort/peer WaitIO status";
        CloseDevice((struct IORequest *)tr2);
        DeleteIORequest((struct IORequest *)tr2);
    } else if (tr2) {
        DeleteIORequest((struct IORequest *)tr2);
    }
    cov_case(&st, "async_abort_peer_overlap", ok, ok ? NULL : fail);

    CloseDevice((struct IORequest *)tr);
    TimerBase = NULL;
    DeleteIORequest((struct IORequest *)tr);
    DeleteMsgPort(port);

    cov_finish_batch(&st, "asyncio");
    cov_close(&st);
    cov_write_done("asyncio.done");
    return st.fails;
}
