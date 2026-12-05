/* intuition.library behavioural batch — window lifecycle and events. */
#include "common.h"

#include <intuition/intuition.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <proto/intuition.h>
#include <string.h>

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

    /* Actual IDCMP delivery — drain, force refresh, require GetMsg class. */
    while ((msg = (struct IntuiMessage *)GetMsg(win->UserPort)) != NULL)
        ReplyMsg((struct Message *)msg);
    RefreshWindowFrame(win);
    SizeWindow(win, -10, -5);
    Delay(5);
    got_event = FALSE;
    for (i = 0; i < 60; i++) {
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
    cov_case(&st, "intui_window_events", got_event,
             got_event ? NULL : "IDCMP not delivered");

    /* Gadget add/remove on the live window. */
    {
        struct Gadget gad;

        memset(&gad, 0, sizeof(gad));
        gad.LeftEdge = 8;
        gad.TopEdge = 12;
        gad.Width = 48;
        gad.Height = 12;
        gad.Flags = GFLG_GADGHCOMP;
        gad.Activation = GACT_RELVERIFY;
        gad.GadgetType = GTYP_BOOLGADGET;
        AddGadget(win, &gad, (UWORD)~0);
        RefreshGadgets(&gad, win, NULL);
        ok = (win->FirstGadget != NULL);
        RemoveGadget(win, &gad);
        RefreshWindowFrame(win);
        cov_case(&st, "intui_gadget_add_remove", ok, ok ? NULL : "AddGadget");
    }

    /* Menu strip install/clear. */
    {
        struct Menu menu;
        struct MenuItem item;
        struct IntuiText itext;

        memset(&menu, 0, sizeof(menu));
        memset(&item, 0, sizeof(item));
        memset(&itext, 0, sizeof(itext));
        itext.IText = (UBYTE *) "Item";
        itext.ITextFont = NULL;
        item.LeftEdge = 0;
        item.TopEdge = 0;
        item.Width = 60;
        item.Height = 10;
        item.Flags = ITEMTEXT | ITEMENABLED;
        item.ItemFill = (APTR)&itext;
        menu.LeftEdge = 0;
        menu.TopEdge = 0;
        menu.Width = 50;
        menu.Height = 10;
        menu.Flags = MENUENABLED;
        menu.MenuName = (STRPTR) "ATest";
        menu.FirstItem = &item;
        SetMenuStrip(win, &menu);
        ok = (win->MenuStrip != NULL);
        ClearMenuStrip(win);
        cov_case(&st, "intui_menu_strip", ok, ok ? NULL : "SetMenuStrip");
    }

    /* ModifyIDCMP delivers updated flags. */
    ModifyIDCMP(win, IDCMP_CLOSEWINDOW | IDCMP_VANILLAKEY | IDCMP_REFRESHWINDOW);
    ok = ((win->IDCMPFlags & IDCMP_VANILLAKEY) != 0);
    cov_case(&st, "intui_idcmp_modify", ok, ok ? NULL : "ModifyIDCMP");

    CloseWindow(win);
    cov_case(&st, "intui_window_close", TRUE, NULL);

    CloseLibrary((struct Library *)IntuitionBase);
    IntuitionBase = NULL;

    cov_finish_batch(&st, "intuition");
    cov_close(&st);
    cov_write_done("intuition.done");
    return st.fails;
}
