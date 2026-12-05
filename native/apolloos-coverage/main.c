/* ApolloOS native behavioural coverage harness — Shell-route only. */
#include "common.h"

#include <proto/dos.h>
#include <string.h>

extern LONG run_batch_exec(void);
extern LONG run_batch_dos(void);
extern LONG run_batch_intuition(void);
extern LONG run_batch_graphics(void);
extern LONG run_batch_workbench(void);

int main(int argc, char **argv)
{
    LONG fails = 0;
    const char *mode = "all";

    if (argc > 1 && argv[1] && argv[1][0])
        mode = argv[1];

    if (!cov_ensure_staging())
        return RETURN_FAIL;

    if (strcmp(mode, "exec") == 0 || strcmp(mode, "all") == 0)
        fails += run_batch_exec();
    if (strcmp(mode, "dos") == 0 || strcmp(mode, "all") == 0)
        fails += run_batch_dos();
    if (strcmp(mode, "intuition") == 0 || strcmp(mode, "all") == 0)
        fails += run_batch_intuition();
    if (strcmp(mode, "graphics") == 0 || strcmp(mode, "all") == 0)
        fails += run_batch_graphics();
    if (strcmp(mode, "workbench") == 0 || strcmp(mode, "all") == 0)
        fails += run_batch_workbench();

    cov_write_suite_token(fails == 0);
    cov_write_done("suite.done");
    return (fails == 0) ? RETURN_OK : RETURN_ERROR;
}
