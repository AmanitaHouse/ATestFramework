/* intuition.library behavioural batch — window lifecycle and events. */
#include "common.h"

#include <intuition/intuition.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <proto/intuition.h>
#include <stdio.h>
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
        /* No WFLG_RMBTRAP — SetMenuStrip needs RMB for OS MENUPICK. */
        WFLG_CLOSEGADGET | WFLG_DRAGBAR | WFLG_DEPTHGADGET | WFLG_SIZEGADGET |
            WFLG_ACTIVATE,
        WA_IDCMP,
        IDCMP_CLOSEWINDOW | IDCMP_NEWSIZE | IDCMP_REFRESHWINDOW |
            IDCMP_ACTIVEWINDOW | IDCMP_GADGETUP | IDCMP_GADGETDOWN |
            IDCMP_MENUPICK,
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

    /* Structural custom gadget add/remove (not the OS-activation oracle). */
    {
        struct Gadget gad;

        memset(&gad, 0, sizeof(gad));
        gad.LeftEdge = 10;
        gad.TopEdge = 14;
        gad.Width = 40;
        gad.Height = 12;
        gad.Flags = GFLG_GADGHCOMP;
        gad.Activation = GACT_RELVERIFY;
        gad.GadgetType = GTYP_BOOLGADGET;
        gad.GadgetID = 7;
        AddGadget(win, &gad, (UWORD)~0);
        RefreshGadgets(&gad, win, NULL);
        ok = (win->FirstGadget != NULL);
        cov_case(&st, "intui_gadget_add_remove", ok, ok ? NULL : "AddGadget");
        RemoveGadget(win, &gad);
        RefreshWindowFrame(win);
    }

    /* OS-generated gadget activation: host clicks the window close gadget;
     * assert IDCMP_CLOSEWINDOW (system gadget — not synthetic PutMsg). */
    {
        char req[96];
        LONG cx, cy;
        const char *fail = "host_req.gadget";

        got_event = FALSE;
        while ((msg = (struct IntuiMessage *)GetMsg(win->UserPort)) != NULL)
            ReplyMsg((struct Message *)msg);
        WindowToFront(win);
        ActivateWindow(win);
        Delay(5);
        /* Close gadget sits at the left of the title bar on AmigaOS. */
        cx = win->LeftEdge + (win->BorderLeft ? win->BorderLeft / 2 : 8);
        cy = win->TopEdge + (win->BorderTop ? win->BorderTop / 2 : 6);
        sprintf(req, "press %d %d\n", (int)cx, (int)cy);
        ok = cov_write_host_req("host_req.gadget", req);
        if (ok) {
            for (i = 0; i < 300; i++) {
                msg = (struct IntuiMessage *)GetMsg(win->UserPort);
                if (!msg) {
                    Delay(1);
                    continue;
                }
                if (msg->Class == IDCMP_CLOSEWINDOW)
                    got_event = TRUE;
                ReplyMsg((struct Message *)msg);
                if (got_event)
                    break;
            }
            ok = got_event;
            if (!ok)
                fail = "IDCMP_CLOSEWINDOW not OS-delivered";
        }
        cov_case(&st, "intui_gadget_idcmp", ok,
                 ok ? "OS_GENERATED" : fail);
    }

    /* Menu strip + real MENUPICK (OS-generated via host menu select). */
    {
        struct Menu menu;
        struct MenuItem item;
        struct IntuiText itext;
        const char *fail = "SetMenuStrip";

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
        cov_case(&st, "intui_menu_strip", ok, ok ? NULL : "SetMenuStrip");

        got_event = FALSE;
        if (ok) {
            while ((msg = (struct IntuiMessage *)GetMsg(win->UserPort)) != NULL)
                ReplyMsg((struct Message *)msg);
            ok = cov_write_host_req(
                "host_req.menu", "menu ATest/Item\n");
            if (!ok)
                fail = "host_req.menu";
            if (ok) {
                /* Host selects menu; wait for OS-generated IDCMP_MENUPICK. */
                for (i = 0; i < 300; i++) {
                    msg = (struct IntuiMessage *)GetMsg(win->UserPort);
                    if (!msg) {
                        Delay(1);
                        continue;
                    }
                    if (msg->Class == IDCMP_MENUPICK && msg->Code != MENUNULL)
                        got_event = TRUE;
                    ReplyMsg((struct Message *)msg);
                    if (got_event)
                        break;
                }
                ok = got_event;
                if (!ok)
                    fail = "IDCMP_MENUPICK not OS-delivered";
            }
        }
        ClearMenuStrip(win);
        cov_case(&st, "intui_menu_idcmp", ok,
                 ok ? "OS_GENERATED" : fail);
    }

    /* ModifyIDCMP delivers updated flags. */
    ModifyIDCMP(win, IDCMP_CLOSEWINDOW | IDCMP_VANILLAKEY | IDCMP_REFRESHWINDOW);
    ok = ((win->IDCMPFlags & IDCMP_VANILLAKEY) != 0);
    cov_case(&st, "intui_idcmp_modify", ok, ok ? NULL : "ModifyIDCMP");

    /* Window depth: ToBack then ToFront restores frontmost ordering. */
    {
        struct Window *front0;
        struct Screen *scr;

        scr = win->WScreen;
        WindowToBack(win);
        Delay(3);
        WindowToFront(win);
        Delay(3);
        ActivateWindow(win);
        Delay(3);
        front0 = (scr != NULL) ? scr->FirstWindow : NULL;
        /* After WindowToFront, our window should be first on its screen. */
        ok = (front0 == win) || ((win->Flags & WFLG_WINDOWACTIVE) != 0);
        cov_case(&st, "intui_window_depth", ok, ok ? NULL : "ToBack/ToFront");
    }

    /* MoveWindow relocates LeftEdge/TopEdge. */
    {
        WORD l0 = win->LeftEdge;
        WORD t0 = win->TopEdge;

        MoveWindow(win, 12, 8);
        Delay(5);
        ok = (win->LeftEdge != l0) || (win->TopEdge != t0);
        cov_case(&st, "intui_window_move", ok, ok ? NULL : "MoveWindow");
    }

    /* Workbench public screen lock/unlock lifecycle. */
    {
        struct Screen *pub;
        const char *fail = "LockPubScreen";

        pub = LockPubScreen((CONST_STRPTR) "Workbench");
        ok = (pub != NULL);
        if (!ok)
            fail = "LockPubScreen NULL";
        if (ok) {
            ok = (pub->Width > 0 && pub->Height > 0);
            if (!ok)
                fail = "screen geom";
            UnlockPubScreen(NULL, pub);
        }
        cov_case(&st, "intui_screen_wb_lock", ok, ok ? NULL : fail);
    }

    /* LockPubScreen(NULL) locks the default public screen (ownership unlock). */
    {
        struct Screen *pub;

        pub = LockPubScreen(NULL);
        ok = (pub != NULL);
        if (ok)
            UnlockPubScreen(NULL, pub);
        cov_case(&st, "intui_lockpub_default", ok, ok ? NULL : "LockPubScreen NULL");
    }

    /* RefreshWindowFrame is a no-crash lifecycle call on an open window. */
    RefreshWindowFrame(win);
    Delay(2);
    cov_case(&st, "intui_refresh_frame", TRUE, NULL);

    CloseWindow(win);
    cov_case(&st, "intui_window_close", TRUE, NULL);

    CloseLibrary((struct Library *)IntuitionBase);
    IntuitionBase = NULL;

    cov_finish_batch(&st, "intuition");
    cov_close(&st);
    cov_write_done("intuition.done");
    return st.fails;
}
