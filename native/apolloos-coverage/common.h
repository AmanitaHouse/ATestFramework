/* Shared helpers for ApolloOS native behavioural coverage harnesses. */
#ifndef ATEST_APOLLOOS_COV_COMMON_H
#define ATEST_APOLLOOS_COV_COMMON_H

#include <exec/types.h>
#include <dos/dos.h>

#define STAGING_ROOT "RAM:atest-apollo-cov"
/* Session-owned marker drawer (Shell-route). Executable + ARexx use explicit
 * RAM:T/ — never execute from RUN_ROOT; never rely on unverified T: assigns. */
#define RUN_ROOT "RAM:atest-run"
#define EXEC_SCRATCH "RAM:T"
#define AREXX_SCRATCH "RAM:T/"
/* ADR-0003: keep at least this much free around allocation-failure probes. */
#define COV_MEM_RESERVE_BYTES (1024UL * 1024UL)
#define SUITE_PASS_TOKEN "ATEST_NATIVE_SUITE_PASS"
#define SUITE_FAIL_TOKEN "ATEST_NATIVE_SUITE_FAIL"
#define BATCH_PASS_TOKEN "ATEST_NATIVE_BATCH_PASS"
#define BATCH_FAIL_TOKEN "ATEST_NATIVE_BATCH_FAIL"

struct CovState {
    BPTR out;
    LONG fails;
    LONG cases;
    LONG passes;
};

void cov_init(struct CovState *st, const char *out_path);
void cov_close(struct CovState *st);
void cov_case(struct CovState *st, const char *id, BOOL ok, const char *detail);
/* Invalid precondition / unsupported oracle path — not an OS FAIL. */
void cov_inconclusive(struct CovState *st, const char *id, const char *detail);
void cov_finish_batch(struct CovState *st, const char *batch_id);
BOOL cov_ensure_staging(void);
void cov_write_done(const char *name);
void cov_write_suite_token(BOOL ok);
void cov_write_process_rc(LONG rc);
/* Host-action request file under staging (Shell-route performs OS input). */
BOOL cov_write_host_req(const char *name, const char *body);
BOOL cov_wait_host_ack(const char *name, LONG ticks);
/* Write AvailMem(MEMF_ANY) sample as decimal line under staging/mem.<tag>. */
void cov_write_mem_sample(const char *tag);

/* Library bases required by Amiga proto headers (single definition in common.c). */
extern struct IntuitionBase *IntuitionBase;
extern struct GfxBase *GfxBase;
extern struct Library *LayersBase;
extern struct Library *WorkbenchBase;
extern struct Library *IconBase;

#endif
