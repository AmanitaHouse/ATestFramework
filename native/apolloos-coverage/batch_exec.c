/* Exec.library behavioural batch — independent AmigaOS Exec oracles. */
#include "common.h"

#include <clib/alib_protos.h>
#include <exec/memory.h>
#include <exec/ports.h>
#include <exec/tasks.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <string.h>

static struct Task *g_parent;
static ULONG g_sigmask;
static volatile LONG g_worker_ran;

static void worker_entry(void)
{
    g_worker_ran = 1;
    if (g_parent && g_sigmask)
        Signal(g_parent, g_sigmask);
    Wait(0);
}

LONG run_batch_exec(void)
{
    struct CovState st;
    char out_path[96];
    UBYTE *mem;
    UBYTE *zmem;
    struct MsgPort *port;
    BYTE sig;
    struct Task *task;
    LONG i;
    BOOL ok;

    strcpy(out_path, STAGING_ROOT);
    strcat(out_path, "/exec.out");
    cov_init(&st, out_path);

    mem = (UBYTE *)AllocMem(4096, MEMF_ANY);
    ok = (mem != NULL);
    if (ok) {
        for (i = 0; i < 4096; i++)
            mem[i] = (UBYTE)(i & 0xff);
        FreeMem(mem, 4096);
        mem = (UBYTE *)AllocMem(4096, MEMF_ANY);
        ok = (mem != NULL);
        if (mem)
            FreeMem(mem, 4096);
    }
    cov_case(&st, "exec_mem_alloc_free", ok, ok ? NULL : "AllocMem");

    zmem = (UBYTE *)AllocMem(256, MEMF_ANY | MEMF_CLEAR);
    ok = (zmem != NULL);
    if (ok) {
        for (i = 0; i < 256; i++) {
            if (zmem[i] != 0) {
                ok = FALSE;
                break;
            }
        }
        FreeMem(zmem, 256);
    }
    cov_case(&st, "exec_mem_clear", ok, ok ? NULL : "MEMF_CLEAR");

    port = CreateMsgPort();
    ok = (port != NULL && port->mp_SigBit != (UBYTE)-1);
    if (port)
        DeleteMsgPort(port);
    cov_case(&st, "exec_msgport", ok, ok ? NULL : "CreateMsgPort");

    sig = AllocSignal(-1);
    ok = (sig >= 0);
    if (ok)
        FreeSignal(sig);
    cov_case(&st, "exec_signal_alloc", ok, ok ? NULL : "AllocSignal");

    g_worker_ran = 0;
    g_parent = FindTask(NULL);
    sig = AllocSignal(-1);
    ok = (sig >= 0);
    if (ok) {
        g_sigmask = 1UL << sig;
        SetSignal(0, g_sigmask);
        task = CreateTask((STRPTR) "atest-worker", 0L, (APTR)worker_entry, 4096L);
        ok = (task != NULL);
        if (ok) {
            Wait(g_sigmask);
            ok = (g_worker_ran == 1);
            RemTask(task);
            Delay(2);
        }
        FreeSignal(sig);
        g_sigmask = 0;
    }
    cov_case(&st, "exec_task_lifecycle", ok, ok ? NULL : "CreateTask/Signal");

    Forbid();
    Forbid();
    Permit();
    Permit();
    cov_case(&st, "exec_forbid_permit", TRUE, NULL);

    cov_finish_batch(&st, "exec");
    cov_close(&st);
    cov_write_done("exec.done");
    return st.fails;
}
