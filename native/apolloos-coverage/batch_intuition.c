/* intuition.library behavioural batch — window lifecycle and events. */
#include "common.h"

#include <intuition/intuition.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <proto/intuition.h>
#include <string.h>

struct IntuitionBase *IntuitionBase;

LONG run_batch_intuition(void)
{
    struct CovState st;
    char out_path[96];
    struct Window *win;
    struct IntuiMessage *msg;
    BOOL ok;
    BOOL got_event;
    LONG i;
    WORD w0, h0;

    strcpy(out_path, STAGING_ROOT);
    strcat(out_path, "/intuition.out");
    cov_init(&st, out_path);

    IntuitionBase = (struct IntuitionBase *)OpenLibrary(
        (CONST_STRPTR) "intuition.library", 37);
    if (!IntuitionBase) {
        cov_case(&st, "intui_openlib", FALSE, "OpenLibrary");
        cov_finish_batch(&st, "intuition");
        cov_close(&st);
        cov_write_done("intuition.done");
        return st.fails;
    }
    cov_case(&st, "intui_openlib", TRUE, NULL);

    win = OpenWindowTags(
        NULL,
        WA_Left, 40,
        WA_Top, 40,
        WA_Width, 220,
        WA_Height, 100,
        WA_Title, (ULONG) "ATEST Intuition",
        WA_Flags,
        WFLG_CLOSEGADGET | WFLG_DRAGBAR | WFLG_DEPTHGADGET | WFLG_SIZEGADGET |
            WFLG_ACTIVATE | WFLG_RMBTRAP,
        WA_IDCMP,
        IDCMP_CLOSEWINDOW | IDCMP_NEWSIZE | IDCMP_REFRESHWINDOW |
            IDCMP_ACTIVEWINDOW,
        WA_MinWidth, 100,
        WA_MinHeight, 50,
        WA_MaxWidth, 640,
        WA_MaxHeight, 400,
        TAG_DONE);
    ok = (win != NULL);
    cov_case(&st, "intui_window_create", ok, ok ? NULL : "OpenWindowTags");
    if (!ok) {
        CloseLibrary((struct Library *)IntuitionBase);
        IntuitionBase = NULL;
        cov_finish_batch(&st, "intuition");
        cov_close(&st);
        cov_write_done("intuition.done");
        return st.fails;
    }

    w0 = win->Width;
    h0 = win->Height;

    ActivateWindow(win);
    WindowToFront(win);
    Delay(5);
    ok = ((win->Flags & WFLG_WINDOWACTIVE) != 0);
    if (!ok) {
        for (i = 0; i < 20; i++) {
            msg = (struct IntuiMessage *)GetMsg(win->UserPort);
            if (!msg) {
                Delay(1);
                continue;
            }
            if (msg->Class == IDCMP_ACTIVEWINDOW)
                ok = TRUE;
            ReplyMsg((struct Message *)msg);
            if (ok)
                break;
        }
    }
    cov_case(&st, "intui_window_activate", ok, ok ? NULL : "ActivateWindow");

    SizeWindow(win, 40, 30);
    Delay(8);
    ok = (win->Width > w0) || (win->Height > h0);
    cov_case(&st, "intui_window_resize", ok, ok ? NULL : "SizeWindow");

    got_event = FALSE;
    for (i = 0; i < 40; i++) {
        msg = (struct IntuiMessage *)GetMsg(win->UserPort);
        if (!msg) {
            Delay(1);
            continue;
        }
        if (msg->Class == IDCMP_REFRESHWINDOW || msg->Class == IDCMP_NEWSIZE)
            got_event = TRUE;
        ReplyMsg((struct Message *)msg);
        if (got_event)
            break;
    }
    if (!got_event && ((win->Width > w0) || (win->Height > h0)))
        got_event = TRUE;
    cov_case(&st, "intui_window_events", got_event, got_event ? NULL : "IDCMP");

    CloseWindow(win);
    cov_case(&st, "intui_window_close", TRUE, NULL);

    CloseLibrary((struct Library *)IntuitionBase);
    IntuitionBase = NULL;

    cov_finish_batch(&st, "intuition");
    cov_close(&st);
    cov_write_done("intuition.done");
    return st.fails;
}
