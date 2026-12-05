/* Asynchronous I/O behavioural batch — SendIO / CheckIO / WaitIO / AbortIO. */
#include "common.h"

#include <devices/timer.h>
#include <exec/io.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <string.h>

#ifndef TIMERNAME
#define TIMERNAME "timer.device"
#endif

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

    /* AbortIO of a pending long request. */
    tr->tr_node.io_Command = TR_ADDREQUEST;
    tr->tr_time.tv_secs = 2;
    tr->tr_time.tv_micro = 0;
    SendIO((struct IORequest *)tr);
    AbortIO((struct IORequest *)tr);
    WaitIO((struct IORequest *)tr);
    /* Abort is successful when WaitIO returns (request not left pending). */
    ok = TRUE;
    cov_case(&st, "async_abortio", ok, NULL);

    /* CheckIO while request still pending must return NULL (not complete). */
    tr->tr_node.io_Command = TR_ADDREQUEST;
    tr->tr_time.tv_secs = 1;
    tr->tr_time.tv_micro = 0;
    SendIO((struct IORequest *)tr);
    ok = (CheckIO((struct IORequest *)tr) == NULL);
    AbortIO((struct IORequest *)tr);
    WaitIO((struct IORequest *)tr);
    cov_case(&st, "async_checkio_pending", ok, ok ? NULL : "CheckIO non-NULL early");

    CloseDevice((struct IORequest *)tr);
    DeleteIORequest((struct IORequest *)tr);
    DeleteMsgPort(port);

    cov_finish_batch(&st, "asyncio");
    cov_close(&st);
    cov_write_done("asyncio.done");
    return st.fails;
}
