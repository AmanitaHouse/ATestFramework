/* Non-persistent application interactions — ephemeral window + System(). */
#include "common.h"

#include <intuition/intuition.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <proto/intuition.h>
#include <string.h>

LONG run_batch_apps(void)
{
    struct CovState st;
    char out_path[96];
    struct Window *win;
    BOOL ok;
    LONG free0, free1;
    LONG rc;
    BPTR fh;
    UBYTE buf[64];
    LONG n;

    strcpy(out_path, STAGING_ROOT);
    strcat(out_path, "/apps.out");
    cov_init(&st, out_path);

    IntuitionBase = (struct IntuitionBase *)OpenLibrary(
        (CONST_STRPTR) "intuition.library", 37);
    ok = (IntuitionBase != NULL);
    cov_case(&st, "app_open_intuition", ok, ok ? NULL : "OpenLibrary");
    if (!ok) {
        cov_finish_batch(&st, "apps");
        cov_close(&st);
        cov_write_done("apps.done");
        return st.fails;
    }

    /* Ephemeral window: open, activate, close — measure reclaim tightly. */
    free0 = AvailMem(MEMF_ANY);
    win = OpenWindowTags(
        NULL,
        WA_Left, 60,
        WA_Top, 60,
        WA_Width, 160,
        WA_Height, 50,
        WA_Title, (ULONG) "ATEST Ephemeral",
        WA_Flags, WFLG_DRAGBAR | WFLG_DEPTHGADGET | WFLG_ACTIVATE,
        WA_IDCMP, 0,
        TAG_DONE);
    ok = (win != NULL);
    cov_case(&st, "app_window_ephemeral_open", ok, ok ? NULL : "OpenWindowTags");
    if (ok) {
        ActivateWindow(win);
        Delay(5);
        CloseWindow(win);
        win = NULL;
        cov_case(&st, "app_window_ephemeral_close", TRUE, NULL);
    } else {
        cov_case(&st, "app_window_ephemeral_close", FALSE, "no window");
    }
    free1 = AvailMem(MEMF_ANY);
    ok = (free1 + 16384 >= free0);
    cov_case(&st, "app_availmem_recovery", ok,
             ok ? NULL : "AvailMem not recovered after ephemeral window");

    /* Non-persistent CLI: System() waits for Echo redirect to complete. */
    DeleteFile((CONST_STRPTR)STAGING_ROOT "/apps_echo.out");
    rc = System(
        (CONST_STRPTR) "C:Echo >" STAGING_ROOT "/apps_echo.out ATEST_APP_OK",
        NULL);
    ok = (rc == 0);
    if (ok) {
        fh = Open((CONST_STRPTR)STAGING_ROOT "/apps_echo.out", MODE_OLDFILE);
        ok = (fh != 0);
        if (ok) {
            n = Read(fh, buf, (LONG)sizeof(buf) - 1);
            Close(fh);
            if (n < 0)
                n = 0;
            buf[n] = 0;
            ok = (strstr((char *)buf, "ATEST_APP_OK") != NULL);
        }
    }
    cov_case(&st, "app_systemtags_echo", ok, ok ? NULL : "System Echo");

    CloseLibrary((struct Library *)IntuitionBase);
    IntuitionBase = NULL;

    cov_finish_batch(&st, "apps");
    cov_close(&st);
    cov_write_done("apps.done");
    return st.fails;
}
