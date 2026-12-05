/* Exec.library behavioural batch — independent AmigaOS Exec oracles. */
#include "common.h"

#include <clib/alib_protos.h>
#include <exec/memory.h>
#include <exec/ports.h>
#include <exec/semaphores.h>
#include <exec/tasks.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <stdio.h>
#include <string.h>

static struct Task *g_parent;
static ULONG g_sigmask;
static ULONG g_sig_a;
static ULONG g_sig_b;
static volatile LONG g_worker_ran;
static struct MsgPort *g_msg_dst;
static struct SignalSemaphore g_sem;
static volatile LONG g_sem_hits;
static volatile LONG g_attempt_ok;

static void worker_entry(void)
{
    g_worker_ran = 1;
    if (g_parent && g_sigmask)
        Signal(g_parent, g_sigmask);
    Wait(0);
}

static void worker_a_entry(void)
{
    if (g_parent && g_sig_a)
        Signal(g_parent, g_sig_a);
    Wait(0);
}

static void worker_b_entry(void)
{
    if (g_parent && g_sig_b)
        Signal(g_parent, g_sig_b);
    Wait(0);
}

static void msg_worker_entry(void)
{
    struct Message *m;

    m = (struct Message *)AllocMem(sizeof(struct Message), MEMF_PUBLIC | MEMF_CLEAR);
    if (m && g_msg_dst) {
        m->mn_Node.ln_Type = NT_MESSAGE;
        m->mn_Length = sizeof(struct Message);
        PutMsg(g_msg_dst, m);
    } else if (m) {
        FreeMem(m, sizeof(struct Message));
    }
    Wait(0);
}

static void sem_worker_body(ULONG done_sig)
{
    LONG i;

    for (i = 0; i < 25; i++) {
        ObtainSemaphore(&g_sem);
        g_sem_hits++;
        ReleaseSemaphore(&g_sem);
    }
    if (g_parent && done_sig)
        Signal(g_parent, done_sig);
    Wait(0);
}

static void sem_worker_a_entry(void)
{
    sem_worker_body(g_sig_a);
}

static void sem_worker_b_entry(void)
{
    sem_worker_body(g_sig_b);
}

static void sem_attempt_worker_entry(void)
{
    /* Parent holds the semaphore; AttemptSemaphore must fail (return 0). */
    g_attempt_ok = AttemptSemaphore(&g_sem) ? 0 : 1;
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

    /* Inter-task PutMsg / GetMsg — WaitPort delivery + payload contract. */
    {
        struct MsgPort *port;
        struct Task *wtask;
        struct Message *got;
        const char *fail = "PutMsg/GetMsg";

        port = CreateMsgPort();
        ok = (port != NULL);
        g_msg_dst = port;
        if (!ok)
            fail = "CreateMsgPort";
        if (ok) {
            wtask = CreateTask((STRPTR) "atest-msg", 0L, (APTR)msg_worker_entry, 4096L);
            ok = (wtask != NULL);
            if (!ok)
                fail = "CreateTask";
            if (ok) {
                /* Block until the worker signals the port (actual delivery). */
                WaitPort(port);
                got = GetMsg(port);
                ok = (got != NULL);
                if (!ok)
                    fail = "GetMsg empty after WaitPort";
                if (ok) {
                    ok = (got->mn_Length == sizeof(struct Message)) &&
                         (got->mn_Node.ln_Type == NT_MESSAGE);
                    if (!ok)
                        fail = "message payload";
                    FreeMem(got, sizeof(struct Message));
                }
                RemTask(wtask);
                Delay(2);
            }
            DeleteMsgPort(port);
        }
        g_msg_dst = NULL;
        cov_case(&st, "exec_msg_putget", ok, ok ? NULL : fail);
    }

    /* Scheduling: SetTaskPri round-trip on self. */
    {
        struct Task *self = FindTask(NULL);
        BYTE oldpri;
        BYTE newpri;

        ok = (self != NULL);
        if (ok) {
            oldpri = self->tc_Node.ln_Pri;
            newpri = (BYTE)(oldpri == 127 ? oldpri - 1 : oldpri + 1);
            SetTaskPri(self, newpri);
            ok = (self->tc_Node.ln_Pri == newpri);
            SetTaskPri(self, oldpri);
            ok = ok && (self->tc_Node.ln_Pri == oldpri);
        }
        cov_case(&st, "exec_task_priority", ok, ok ? NULL : "SetTaskPri");
    }

    /* Resource reclamation stress then large alloc. */
    {
        UBYTE *blocks[32];
        UBYTE *big;
        LONG k;

        ok = TRUE;
        for (k = 0; k < 32; k++) {
            blocks[k] = (UBYTE *)AllocMem(1024, MEMF_ANY);
            if (!blocks[k]) {
                ok = FALSE;
                break;
            }
        }
        for (k = 0; k < 32; k++) {
            if (blocks[k])
                FreeMem(blocks[k], 1024);
        }
        if (ok) {
            big = (UBYTE *)AllocMem(32768, MEMF_ANY);
            ok = (big != NULL);
            if (big)
                FreeMem(big, 32768);
        }
        cov_case(&st, "exec_mem_reclaim_stress", ok, ok ? NULL : "reclaim");
    }

    /* Concurrent native workloads: two workers signal parent. */
    {
        struct Task *t1;
        struct Task *t2;
        BYTE s1, s2;
        ULONG got;

        g_parent = FindTask(NULL);
        s1 = AllocSignal(-1);
        s2 = AllocSignal(-1);
        ok = (s1 >= 0 && s2 >= 0);
        if (ok) {
            g_sig_a = 1UL << s1;
            g_sig_b = 1UL << s2;
            SetSignal(0, g_sig_a | g_sig_b);
            t1 = CreateTask((STRPTR) "atest-c1", 0L, (APTR)worker_a_entry, 4096L);
            t2 = CreateTask((STRPTR) "atest-c2", 0L, (APTR)worker_b_entry, 4096L);
            ok = (t1 != NULL && t2 != NULL);
            if (ok) {
                got = Wait(g_sig_a | g_sig_b);
                if ((got & g_sig_a) == 0 || (got & g_sig_b) == 0)
                    got |= Wait((g_sig_a | g_sig_b) & ~got);
                ok = ((got & g_sig_a) != 0) && ((got & g_sig_b) != 0);
                RemTask(t1);
                RemTask(t2);
                Delay(2);
            }
            FreeSignal(s1);
            FreeSignal(s2);
            g_sig_a = g_sig_b = 0;
        }
        cov_case(&st, "exec_concurrent_workers", ok, ok ? NULL : "concurrent Signal");
    }

    /* Repeated allocation/release cycles with AvailMem recovery check. */
    {
        ULONG before, after;
        UBYTE *p;
        LONG cyc;
        LONG j;

        before = AvailMem(MEMF_ANY);
        ok = TRUE;
        for (cyc = 0; cyc < 8 && ok; cyc++) {
            for (j = 0; j < 16; j++) {
                p = (UBYTE *)AllocMem(2048, MEMF_ANY);
                if (!p) {
                    ok = FALSE;
                    break;
                }
                FreeMem(p, 2048);
            }
        }
        after = AvailMem(MEMF_ANY);
        /* Allow small allocator jitter; require near-full recovery. */
        if (ok && after + 8192 < before)
            ok = FALSE;
        cov_case(&st, "exec_alloc_release_cycles", ok,
                 ok ? NULL : "AvailMem not recovered");
    }

    /*
     * AllocMem failure probe (ADR-0003): choose req with
     *   largest < req <= free - COV_MEM_RESERVE_BYTES
     * so AllocMem should fail (no contiguous block), yet even unexpected
     * success cannot consume the mandatory reserve. If no such req exists,
     * mark INCONCLUSIVE.
     */
    {
        ULONG freeb;
        ULONG largest;
        ULONG max_safe;
        ULONG req;
        ULONG after;
        APTR huge;
        char detail[112];

        freeb = AvailMem(MEMF_ANY);
        largest = AvailMem(MEMF_LARGEST);
        if (freeb <= COV_MEM_RESERVE_BYTES) {
            sprintf(detail, "no safe failure-inducing request free=%lu",
                    (unsigned long)freeb);
            cov_inconclusive(&st, "exec_allocmem_fail", detail);
        } else {
            max_safe = freeb - COV_MEM_RESERVE_BYTES;
            if (largest >= max_safe) {
                sprintf(detail,
                        "no safe failure-inducing request largest=%lu free=%lu",
                        (unsigned long)largest, (unsigned long)freeb);
                cov_inconclusive(&st, "exec_allocmem_fail", detail);
            } else {
                req = largest + 1UL;
                huge = AllocMem(req, MEMF_ANY);
                if (huge) {
                    FreeMem(huge, req);
                    after = AvailMem(MEMF_ANY);
                    sprintf(detail,
                            "unexpected success req=%lu largest=%lu free0=%lu free1=%lu",
                            (unsigned long)req, (unsigned long)largest,
                            (unsigned long)freeb, (unsigned long)after);
                    if (after < COV_MEM_RESERVE_BYTES)
                        cov_case(&st, "exec_allocmem_fail", FALSE,
                                 "reserve breached after unexpected success");
                    else
                        cov_case(&st, "exec_allocmem_fail", FALSE, detail);
                } else {
                    after = AvailMem(MEMF_ANY);
                    ok = (after >= COV_MEM_RESERVE_BYTES);
                    sprintf(detail, "req=%lu largest=%lu free0=%lu free1=%lu",
                            (unsigned long)req, (unsigned long)largest,
                            (unsigned long)freeb, (unsigned long)after);
                    cov_case(&st, "exec_allocmem_fail", ok, detail);
                }
            }
        }
    }

    /* AllocSignal / FreeSignal lifecycle (resource ownership). */
    {
        BYTE sig;
        BYTE sig2;

        sig = AllocSignal(-1);
        ok = (sig >= 0);
        if (ok) {
            FreeSignal(sig);
            sig2 = AllocSignal(sig);
            ok = (sig2 == sig);
            if (sig2 >= 0)
                FreeSignal(sig2);
        }
        cov_case(&st, "exec_signal_free", ok, ok ? NULL : "AllocSignal/FreeSignal");
    }

    /* Concurrent PutMsg from two workers into one shared MsgPort. */
    {
        struct MsgPort *dst;
        struct Message *m1;
        struct Message *m2;
        struct Task *ta;
        struct Task *tb;
        const char *fail = "concurrent PutMsg";

        g_msg_dst = NULL;
        dst = CreateMsgPort();
        ok = (dst != NULL);
        if (!ok)
            fail = "CreateMsgPort";
        if (ok) {
            g_msg_dst = dst;
            ta = CreateTask((STRPTR) "ATEST_MSG_A", 0L, (APTR)msg_worker_entry,
                            4096L);
            tb = CreateTask((STRPTR) "ATEST_MSG_B", 0L, (APTR)msg_worker_entry,
                            4096L);
            ok = (ta != NULL && tb != NULL);
            if (!ok)
                fail = "CreateTask";
            if (ok) {
                WaitPort(dst);
                m1 = GetMsg(dst);
                WaitPort(dst);
                m2 = GetMsg(dst);
                ok = (m1 != NULL && m2 != NULL && m1 != m2);
                if (!ok)
                    fail = "GetMsg count";
                if (m1)
                    FreeMem(m1, sizeof(struct Message));
                if (m2)
                    FreeMem(m2, sizeof(struct Message));
                RemTask(ta);
                RemTask(tb);
                Delay(2);
            } else {
                if (ta)
                    RemTask(ta);
                if (tb)
                    RemTask(tb);
            }
            g_msg_dst = NULL;
            DeleteMsgPort(dst);
        }
        cov_case(&st, "exec_msg_two_workers", ok, ok ? NULL : fail);
    }

    /*
     * Semaphore contention + AttemptSemaphore while held (Exec Autodoc).
     * Two workers serialise through ObtainSemaphore; a third Attempt fails.
     */
    {
        struct Task *ta;
        struct Task *tb;
        struct Task *tc;
        BYTE siga;
        BYTE sigb;
        BYTE sigc;
        const char *fail = "semaphore";
        char detail[80];

        memset(&g_sem, 0, sizeof(g_sem));
        InitSemaphore(&g_sem);
        g_sem_hits = 0;
        g_attempt_ok = 0;
        g_parent = FindTask(NULL);
        siga = AllocSignal(-1);
        sigb = AllocSignal(-1);
        sigc = AllocSignal(-1);
        ok = (siga >= 0 && sigb >= 0 && sigc >= 0);
        if (!ok)
            fail = "AllocSignal";
        if (ok) {
            g_sig_a = 1UL << siga;
            g_sig_b = 1UL << sigb;
            g_sigmask = 1UL << sigc;
            SetSignal(0, g_sig_a | g_sig_b | g_sigmask);

            ta = CreateTask((STRPTR) "ATEST_SEM_A", 0L,
                            (APTR)sem_worker_a_entry, 4096L);
            tb = CreateTask((STRPTR) "ATEST_SEM_B", 0L,
                            (APTR)sem_worker_b_entry, 4096L);
            ok = (ta != NULL && tb != NULL);
            if (!ok)
                fail = "CreateTask workers";
            if (ok) {
                Wait(g_sig_a);
                Wait(g_sig_b);
                ok = (g_sem_hits == 50);
                if (!ok)
                    fail = "hit count";
                RemTask(ta);
                RemTask(tb);
                Delay(2);
            } else {
                if (ta)
                    RemTask(ta);
                if (tb)
                    RemTask(tb);
            }
            sprintf(detail, "hits=%ld", (long)g_sem_hits);
            cov_case(&st, "exec_sem_contention", ok, ok ? detail : fail);

            /* Hold exclusively; peer AttemptSemaphore must return FALSE. */
            ObtainSemaphore(&g_sem);
            tc = CreateTask((STRPTR) "ATEST_SEM_C", 0L,
                            (APTR)sem_attempt_worker_entry, 4096L);
            ok = (tc != NULL);
            if (ok) {
                Wait(g_sigmask);
                ok = (g_attempt_ok == 1);
                if (!ok)
                    fail = "AttemptSemaphore succeeded while held";
                RemTask(tc);
                Delay(2);
            } else {
                fail = "CreateTask attempt";
            }
            ReleaseSemaphore(&g_sem);
            cov_case(&st, "exec_sem_attempt_held", ok, ok ? NULL : fail);

            FreeSignal(siga);
            FreeSignal(sigb);
            FreeSignal(sigc);
            g_sig_a = 0;
            g_sig_b = 0;
            g_sigmask = 0;
        } else {
            cov_case(&st, "exec_sem_contention", FALSE, fail);
            cov_case(&st, "exec_sem_attempt_held", FALSE, fail);
            if (siga >= 0)
                FreeSignal(siga);
            if (sigb >= 0)
                FreeSignal(sigb);
            if (sigc >= 0)
                FreeSignal(sigc);
        }
    }

    cov_finish_batch(&st, "exec");
    cov_close(&st);
    cov_write_done("exec.done");
    return st.fails;
}
