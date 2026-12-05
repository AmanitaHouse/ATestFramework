/* ApolloOS native behavioural coverage harness — Shell-route only. */
#include "common.h"

#include <proto/dos.h>
#include <string.h>

extern LONG run_batch_exec(void);
extern LONG run_batch_dos(void);
extern LONG run_batch_intuition(void);
extern LONG run_batch_graphics(void);
extern LONG run_batch_workbench(void);
extern LONG run_batch_timer(void);
extern LONG run_batch_asyncio(void);
extern LONG run_batch_arexx(void);
extern LONG run_batch_apps(void);

static LONG run_named(const char *batch, LONG (*fn)(void))
{
    char before[64];
    char after[64];
    LONG fails;

    strcpy(before, batch);
    strcat(before, ".before");
    strcpy(after, batch);
    strcat(after, ".after");
    cov_write_mem_sample(before);
    fails = fn();
    cov_write_mem_sample(after);
    return fails;
}

int main(int argc, char **argv)
{
    LONG fails = 0;
    LONG process_rc;
    const char *mode = "all";

    if (argc > 1 && argv[1] && argv[1][0])
        mode = argv[1];

    if (!cov_ensure_staging()) {
        cov_write_process_rc(RETURN_FAIL);
        return RETURN_FAIL;
    }

    cov_write_mem_sample("suite.before");

    /* idle: create/invoke/terminate only — staging + suite tokens, no batches. */
    if (strcmp(mode, "idle") == 0) {
        cov_write_mem_sample("suite.after");
        cov_write_suite_token(TRUE);
        cov_write_process_rc(RETURN_OK);
        cov_write_done("suite.done");
        return RETURN_OK;
    }

    if (strcmp(mode, "exec") == 0 || strcmp(mode, "all") == 0 ||
        strcmp(mode, "mixed") == 0)
        fails += run_named("exec", run_batch_exec);
    if (strcmp(mode, "dos") == 0 || strcmp(mode, "all") == 0 ||
        strcmp(mode, "mixed") == 0)
        fails += run_named("dos", run_batch_dos);
    if (strcmp(mode, "intuition") == 0 || strcmp(mode, "all") == 0 ||
        strcmp(mode, "mixed") == 0)
        fails += run_named("intuition", run_batch_intuition);
    if (strcmp(mode, "graphics") == 0 || strcmp(mode, "all") == 0 ||
        strcmp(mode, "mixed") == 0)
        fails += run_named("graphics", run_batch_graphics);
    if (strcmp(mode, "workbench") == 0 || strcmp(mode, "all") == 0 ||
        strcmp(mode, "mixed") == 0)
        fails += run_named("workbench", run_batch_workbench);
    if (strcmp(mode, "timer") == 0 || strcmp(mode, "all") == 0 ||
        strcmp(mode, "mixed") == 0)
        fails += run_named("timer", run_batch_timer);
    if (strcmp(mode, "asyncio") == 0 || strcmp(mode, "all") == 0 ||
        strcmp(mode, "mixed") == 0)
        fails += run_named("asyncio", run_batch_asyncio);
    if (strcmp(mode, "arexx") == 0 || strcmp(mode, "all") == 0 ||
        strcmp(mode, "mixed") == 0)
        fails += run_named("arexx", run_batch_arexx);
    if (strcmp(mode, "apps") == 0 || strcmp(mode, "all") == 0 ||
        strcmp(mode, "mixed") == 0)
        fails += run_named("apps", run_batch_apps);

    cov_write_mem_sample("suite.after");

    process_rc = (fails == 0) ? RETURN_OK : RETURN_ERROR;

    cov_write_suite_token(fails == 0);
    cov_write_process_rc(process_rc);
    cov_write_done("suite.done");
    return (int)process_rc;
}
