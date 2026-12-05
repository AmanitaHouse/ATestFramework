/* Non-persistent application interactions — ephemeral window + System(). */
#include "common.h"

#include <devices/timer.h>
#include <exec/errors.h>
#include <exec/io.h>
#include <intuition/intuition.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <proto/intuition.h>
#include <stdio.h>
#include <string.h>

#ifndef TIMERNAME
#define TIMERNAME "timer.device"
#endif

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

    /* Ephemeral window lifecycle with reclaim measured without intervening
     * case-file writes (RAM: block allocation is not window leakage). */
    Delay(5);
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
    if (ok) {
        ActivateWindow(win);
        Delay(5);
        CloseWindow(win);
        win = NULL;
    }
    Delay(10);
    free1 = AvailMem(MEMF_ANY);
    cov_case(&st, "app_window_ephemeral_open", ok, ok ? NULL : "OpenWindowTags");
    cov_case(&st, "app_window_ephemeral_close", ok, ok ? NULL : "no window");
    {
        char detail[96];
        BOOL reclaim_ok = (free1 >= free0 - 512);
        sprintf(detail, "delta=%ld free0=%ld free1=%ld",
                (long)(free1 - free0), (long)free0, (long)free1);
        cov_case(&st, "app_availmem_recovery", reclaim_ok, detail);
        /* Intermittent defect candidate: capture samples on fail only —
         * do not widen the 512-byte reclaim slack. */
        if (!reclaim_ok) {
            cov_write_mem_sample("apps.availmem_fail.before");
            {
                char path[160];
                BPTR dfh;
                strcpy(path, STAGING_ROOT);
                strcat(path, "/mem.apps.availmem_fail.detail");
                dfh = Open((CONST_STRPTR)path, MODE_NEWFILE);
                if (dfh) {
                    FPrintf(dfh,
                            (CONST_STRPTR) "free0=%ld\nfree1=%ld\ndelta=%ld\n",
                            (long)free0, (long)free1,
                            (long)(free1 - free0));
                    Close(dfh);
                }
            }
            Delay(5);
            cov_write_mem_sample("apps.availmem_fail.after_delay");
        }
    }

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

    /* Mixed: window open while DOS write/read, then close — both succeed. */
    {
        const char *path = STAGING_ROOT "/apps_mixed.bin";
        const char *fail = "mixed window+dos";

        DeleteFile((CONST_STRPTR)path);
        win = OpenWindowTags(
            NULL,
            WA_Left, 80,
            WA_Top, 80,
            WA_Width, 140,
            WA_Height, 40,
            WA_Title, (ULONG) "ATEST Mixed",
            WA_Flags, WFLG_DRAGBAR | WFLG_ACTIVATE,
            WA_IDCMP, 0,
            TAG_DONE);
        ok = (win != NULL);
        if (!ok)
            fail = "OpenWindowTags";
        if (ok) {
            fh = Open((CONST_STRPTR)path, MODE_NEWFILE);
            ok = (fh != 0);
            if (!ok)
                fail = "Open NEWFILE";
            if (ok) {
                ok = (Write(fh, (APTR) "MIXED_OK", 8) == 8);
                Close(fh);
                if (!ok)
                    fail = "Write";
            }
            if (ok) {
                fh = Open((CONST_STRPTR)path, MODE_OLDFILE);
                ok = (fh != 0);
                if (ok) {
                    memset(buf, 0, sizeof(buf));
                    n = Read(fh, buf, 8);
                    Close(fh);
                    ok = (n == 8 && memcmp(buf, "MIXED_OK", 8) == 0);
                    if (!ok)
                        fail = "Read verify";
                }
            }
            CloseWindow(win);
            win = NULL;
        }
        DeleteFile((CONST_STRPTR)path);
        cov_case(&st, "app_mixed_window_dos", ok, ok ? NULL : fail);
    }

    /* Dual-window lifecycle: open two, close both, no hang. */
    {
        struct Window *w2;
        const char *fail = "dual window";

        win = OpenWindowTags(
            NULL,
            WA_Left, 30,
            WA_Top, 30,
            WA_Width, 120,
            WA_Height, 40,
            WA_Title, (ULONG) "ATEST DualA",
            WA_Flags, WFLG_DRAGBAR | WFLG_ACTIVATE,
            WA_IDCMP, 0,
            TAG_DONE);
        w2 = OpenWindowTags(
            NULL,
            WA_Left, 160,
            WA_Top, 50,
            WA_Width, 120,
            WA_Height, 40,
            WA_Title, (ULONG) "ATEST DualB",
            WA_Flags, WFLG_DRAGBAR | WFLG_ACTIVATE,
            WA_IDCMP, 0,
            TAG_DONE);
        ok = (win != NULL && w2 != NULL);
        if (!ok)
            fail = "OpenWindowTags";
        if (w2) {
            WindowToFront(w2);
            Delay(3);
            CloseWindow(w2);
        }
        if (win) {
            CloseWindow(win);
            win = NULL;
        }
        cov_case(&st, "app_dual_window_lifecycle", ok, ok ? NULL : fail);
    }

    /* System() while a window is held — child completes; window closes cleanly. */
    {
        const char *outp = STAGING_ROOT "/apps_win_sys.out";
        const char *fail = "window+System";

        DeleteFile((CONST_STRPTR)outp);
        win = OpenWindowTags(
            NULL,
            WA_Left, 50,
            WA_Top, 100,
            WA_Width, 130,
            WA_Height, 36,
            WA_Title, (ULONG) "ATEST SysWin",
            WA_Flags, WFLG_DRAGBAR | WFLG_ACTIVATE,
            WA_IDCMP, 0,
            TAG_DONE);
        ok = (win != NULL);
        if (!ok)
            fail = "OpenWindowTags";
        if (ok) {
            rc = System(
                (CONST_STRPTR) "C:Echo >" STAGING_ROOT
                               "/apps_win_sys.out WIN_SYS_OK",
                NULL);
            ok = (rc == 0);
            if (!ok)
                fail = "System rc";
            if (ok) {
                fh = Open((CONST_STRPTR)outp, MODE_OLDFILE);
                ok = (fh != 0);
                if (ok) {
                    memset(buf, 0, sizeof(buf));
                    n = Read(fh, buf, (LONG)sizeof(buf) - 1);
                    Close(fh);
                    if (n < 0)
                        n = 0;
                    buf[n] = 0;
                    ok = (strstr((char *)buf, "WIN_SYS_OK") != NULL);
                    if (!ok)
                        fail = "Echo body";
                }
            }
            CloseWindow(win);
            win = NULL;
        }
        DeleteFile((CONST_STRPTR)outp);
        cov_case(&st, "app_window_system_overlap", ok, ok ? NULL : fail);
    }

    /*
     * Mixed subsystem: DOS I/O while a window and a pending async timer
     * request remain active; then AbortIO (controlled cancellation) and
     * reclaim after normal completion of the surviving resources.
     */
    {
        struct MsgPort *tport;
        struct timerequest *tr;
        struct Window *wmix;
        const char *path = STAGING_ROOT "/apps_async_mix.bin";
        const char *fail = "dos+window+async";
        BYTE werr;
        LONG free_before, free_after;
        BOOL dos_ok = FALSE;
        BOOL cancel_ok = FALSE;
        char detail[96];

        DeleteFile((CONST_STRPTR)path);
        Delay(5);
        free_before = AvailMem(MEMF_ANY);

        tport = CreateMsgPort();
        tr = tport ? (struct timerequest *)CreateIORequest(
                         tport, (ULONG)sizeof(struct timerequest))
                   : NULL;
        wmix = OpenWindowTags(
            NULL,
            WA_Left, 70,
            WA_Top, 70,
            WA_Width, 150,
            WA_Height, 44,
            WA_Title, (ULONG) "ATEST AsyncMix",
            WA_Flags, WFLG_DRAGBAR | WFLG_ACTIVATE,
            WA_IDCMP, 0,
            TAG_DONE);
        ok = (tport != NULL && tr != NULL && wmix != NULL);
        if (!ok)
            fail = "setup window/timer";
        if (ok) {
            ok = (OpenDevice((CONST_STRPTR)TIMERNAME, UNIT_VBLANK,
                             (struct IORequest *)tr, 0) == 0);
            if (!ok)
                fail = "OpenDevice timer";
        }
        if (ok) {
            tr->tr_node.io_Command = TR_ADDREQUEST;
            tr->tr_time.tv_secs = 4;
            tr->tr_time.tv_micro = 0;
            SendIO((struct IORequest *)tr);

            fh = Open((CONST_STRPTR)path, MODE_NEWFILE);
            ok = (fh != 0);
            if (!ok)
                fail = "Open NEWFILE under async";
            if (ok) {
                ok = (Write(fh, (APTR) "ASYNC_MIX", 9) == 9);
                Close(fh);
                if (!ok)
                    fail = "Write under async";
            }
            if (ok) {
                fh = Open((CONST_STRPTR)path, MODE_OLDFILE);
                ok = (fh != 0);
                if (ok) {
                    memset(buf, 0, sizeof(buf));
                    n = Read(fh, buf, 9);
                    Close(fh);
                    ok = (n == 9 && memcmp(buf, "ASYNC_MIX", 9) == 0);
                    if (!ok)
                        fail = "Read verify under async";
                }
            }
            dos_ok = ok;

            /* Controlled cancellation of the still-pending request. */
            if (CheckIO((struct IORequest *)tr) == NULL) {
                AbortIO((struct IORequest *)tr);
                werr = WaitIO((struct IORequest *)tr);
                cancel_ok = (werr == (BYTE)IOERR_ABORTED) ||
                            (tr->tr_node.io_Error == (BYTE)IOERR_ABORTED);
                if (!cancel_ok)
                    fail = "AbortIO status";
            } else {
                WaitIO((struct IORequest *)tr);
                cancel_ok = FALSE;
                fail = "timer completed before cancel";
            }
            CloseDevice((struct IORequest *)tr);
        } else if (tr && tr->tr_node.io_Device) {
            CloseDevice((struct IORequest *)tr);
        }

        if (wmix)
            CloseWindow(wmix);
        if (tr)
            DeleteIORequest((struct IORequest *)tr);
        if (tport)
            DeleteMsgPort(tport);
        DeleteFile((CONST_STRPTR)path);

        Delay(10);
        free_after = AvailMem(MEMF_ANY);
        cov_case(&st, "app_mixed_dos_async_window", dos_ok,
                 dos_ok ? "DOS under window+SendIO" : fail);
        cov_case(&st, "app_async_cancel", cancel_ok,
                 cancel_ok ? "AbortIO while window held" : fail);
        {
            BOOL reclaim_ok = (free_after >= free_before - 1024);
            sprintf(detail, "delta=%ld", (long)(free_after - free_before));
            cov_case(&st, "app_cancel_reclaim", reclaim_ok, detail);
        }
    }

    CloseLibrary((struct Library *)IntuitionBase);
    IntuitionBase = NULL;

    cov_finish_batch(&st, "apps");
    cov_close(&st);
    cov_write_done("apps.done");
    return st.fails;
}
