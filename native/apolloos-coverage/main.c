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

    if (strcmp(mode, "exec") == 0 || strcmp(mode, "all") == 0 ||
        strcmp(mode, "mixed") == 0)
        fails += run_batch_exec();
    if (strcmp(mode, "dos") == 0 || strcmp(mode, "all") == 0 ||
        strcmp(mode, "mixed") == 0)
        fails += run_batch_dos();
    if (strcmp(mode, "intuition") == 0 || strcmp(mode, "all") == 0 ||
        strcmp(mode, "mixed") == 0)
        fails += run_batch_intuition();
    if (strcmp(mode, "graphics") == 0 || strcmp(mode, "all") == 0 ||
        strcmp(mode, "mixed") == 0)
        fails += run_batch_graphics();
    if (strcmp(mode, "workbench") == 0 || strcmp(mode, "all") == 0 ||
        strcmp(mode, "mixed") == 0)
        fails += run_batch_workbench();
    if (strcmp(mode, "timer") == 0 || strcmp(mode, "all") == 0 ||
        strcmp(mode, "mixed") == 0)
        fails += run_batch_timer();
    if (strcmp(mode, "asyncio") == 0 || strcmp(mode, "all") == 0 ||
        strcmp(mode, "mixed") == 0)
        fails += run_batch_asyncio();
    if (strcmp(mode, "arexx") == 0 || strcmp(mode, "all") == 0 ||
        strcmp(mode, "mixed") == 0)
        fails += run_batch_arexx();
    if (strcmp(mode, "apps") == 0 || strcmp(mode, "all") == 0 ||
        strcmp(mode, "mixed") == 0)
        fails += run_batch_apps();

    /* Process rc is independent evidence; 0 only when all cases passed. */
    process_rc = (fails == 0) ? RETURN_OK : RETURN_ERROR;

    cov_write_suite_token(fails == 0);
    cov_write_process_rc(process_rc);
    cov_write_done("suite.done");
    return (int)process_rc;
}
