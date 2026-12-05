/* timer.device behavioural batch — OpenDevice / TR_ADDREQUEST / reclaim. */
#include "common.h"

#include <devices/timer.h>
#include <exec/io.h>
#include <proto/dos.h>
#include <proto/exec.h>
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

    free0 = AvailMem(MEMF_ANY);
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

    CloseDevice((struct IORequest *)tr);
    DeleteIORequest((struct IORequest *)tr);
    DeleteMsgPort(port);
    free1 = AvailMem(MEMF_ANY);
    /* Allow small allocator jitter; require no large permanent loss. */
    ok = (free1 + 8192 >= free0);
    cov_case(&st, "timer_close_reclaim", ok,
             ok ? NULL : "AvailMem not recovered after CloseDevice");

    cov_finish_batch(&st, "timer");
    cov_close(&st);
    cov_write_done("timer.done");
    return st.fails;
}
