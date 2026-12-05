/* Workbench / RAM drawer behavioural batch — drawer + icon + file ops. */
#include "common.h"

#include <dos/dos.h>
#include <intuition/intuition.h>
#include <workbench/workbench.h>
#include <workbench/startup.h>
#include <workbench/icon.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <proto/icon.h>
#include <proto/intuition.h>
#include <proto/wb.h>
#include <stdio.h>
#include <string.h>

#define STAGING STAGING_ROOT
#define DRAWER STAGING_ROOT "/wbdrawer"
#define FILE_IN DRAWER "/note.txt"

LONG run_batch_workbench(void)
{
    struct CovState st;
    char out_path[96];
    BPTR lock;
    BPTR fh;
    struct DiskObject *dobj;
    struct DiskObject *loaded;
    struct FileInfoBlock *fib;
    BOOL ok;
    BOOL saw_note;
    BOOL saw_info;
    LONG n;
    UBYTE buf[32];

    strcpy(out_path, STAGING);
    strcat(out_path, "/workbench.out");
    cov_init(&st, out_path);

    lock = Lock((CONST_STRPTR)DRAWER, SHARED_LOCK);
    if (lock) {
        UnLock(lock);
        DeleteFile((CONST_STRPTR)FILE_IN);
        DeleteFile((CONST_STRPTR)DRAWER);
    }
    DeleteFile((CONST_STRPTR)(STAGING_ROOT "/wbdrawer.info"));

    lock = CreateDir((CONST_STRPTR)DRAWER);
    ok = (lock != 0);
    if (lock)
        UnLock(lock);
    cov_case(&st, "wb_ram_drawer_create", ok, ok ? NULL : "CreateDir");

    fh = Open((CONST_STRPTR)FILE_IN, MODE_NEWFILE);
    ok = (fh != 0);
    if (ok) {
        n = Write(fh, (APTR) "WB_NOTE", 7);
        ok = (n == 7);
        Close(fh);
    }
    if (ok) {
        fh = Open((CONST_STRPTR)FILE_IN, MODE_OLDFILE);
        ok = (fh != 0);
        if (ok) {
            memset(buf, 0, sizeof(buf));
            n = Read(fh, buf, 7);
            ok = (n == 7 && memcmp(buf, "WB_NOTE", 7) == 0);
            Close(fh);
        }
    }
    cov_case(&st, "wb_drawer_file_io", ok, ok ? NULL : "file in drawer");

    IconBase = OpenLibrary((CONST_STRPTR) "icon.library", 37);
    ok = (IconBase != NULL);
    cov_case(&st, "wb_icon_openlib", ok, ok ? NULL : "icon.library");

    if (IconBase) {
        dobj = GetDefDiskObject(WBDRAWER);
        if (!dobj) {
            dobj = NewDiskObject(0);
            if (dobj)
                dobj->do_Type = WBDRAWER;
        }
        ok = (dobj != NULL);
        if (ok) {
            ok = PutDiskObject((CONST_STRPTR)DRAWER, dobj);
            FreeDiskObject(dobj);
        }
        if (ok) {
            loaded = GetDiskObject((CONST_STRPTR)DRAWER);
            ok = (loaded != NULL);
            if (loaded) {
                ok = (loaded->do_Type == WBDRAWER);
                FreeDiskObject(loaded);
            }
        }
        cov_case(&st, "wb_drawer_icon_roundtrip", ok, ok ? NULL : "Put/GetDiskObject");
        CloseLibrary(IconBase);
        IconBase = NULL;
    } else {
        cov_case(&st, "wb_drawer_icon_roundtrip", FALSE, "no icon.library");
    }

    saw_note = FALSE;
    saw_info = FALSE;
    lock = Lock((CONST_STRPTR)DRAWER, SHARED_LOCK);
    ok = (lock != 0);
    if (ok) {
        fib = (struct FileInfoBlock *)AllocDosObject(DOS_FIB, NULL);
        if (fib && Examine(lock, fib)) {
            while (ExNext(lock, fib)) {
                if (strcmp((const char *)fib->fib_FileName, "note.txt") == 0)
                    saw_note = TRUE;
            }
        }
        if (fib)
            FreeDosObject(DOS_FIB, fib);
        UnLock(lock);
    }
    lock = Lock((CONST_STRPTR)STAGING, SHARED_LOCK);
    if (lock) {
        fib = (struct FileInfoBlock *)AllocDosObject(DOS_FIB, NULL);
        if (fib && Examine(lock, fib)) {
            while (ExNext(lock, fib)) {
                if (strcmp((const char *)fib->fib_FileName, "wbdrawer.info") == 0)
                    saw_info = TRUE;
            }
        }
        if (fib)
            FreeDosObject(DOS_FIB, fib);
        UnLock(lock);
    }
    cov_case(&st, "wb_drawer_enumerate", saw_note, saw_note ? NULL : "note.txt missing");
    cov_case(&st, "wb_drawer_icon_present", saw_info, saw_info ? NULL : "no .info");

    /* SYNTHETIC AppMessage injection (not OS/Workbench-generated) — retained
     * as an explicit synthetic baseline, distinct from wb_appwindow_os_drop. */
    {
        struct Window *win;
        struct MsgPort *awport;
        struct AppWindow *aw;
        struct AppMessage *am;
        struct AppMessage *got;
        const char *fail = "AddAppWindow";

        WorkbenchBase = OpenLibrary((CONST_STRPTR) "workbench.library", 37);
        IntuitionBase = (struct IntuitionBase *)OpenLibrary(
            (CONST_STRPTR) "intuition.library", 37);
        ok = (WorkbenchBase != NULL && IntuitionBase != NULL);
        if (!ok)
            fail = "OpenLibrary";
        if (ok) {
            win = OpenWindowTags(
                NULL,
                WA_Left, 30,
                WA_Top, 30,
                WA_Width, 140,
                WA_Height, 60,
                WA_Title, (ULONG) "ATEST AppWin Syn",
                WA_Flags, WFLG_DRAGBAR | WFLG_DEPTHGADGET | WFLG_ACTIVATE,
                WA_IDCMP, 0,
                TAG_DONE);
            ok = (win != NULL);
            if (!ok)
                fail = "OpenWindowTags";
            if (ok) {
                awport = CreateMsgPort();
                ok = (awport != NULL);
                if (ok) {
                    aw = AddAppWindow(1, 0, win, awport, TAG_DONE);
                    ok = (aw != NULL);
                    if (ok) {
                        am = (struct AppMessage *)AllocMem(
                            sizeof(struct AppMessage), MEMF_PUBLIC | MEMF_CLEAR);
                        ok = (am != NULL);
                        if (ok) {
                            am->am_Message.mn_Node.ln_Type = NT_MESSAGE;
                            am->am_Message.mn_Length =
                                (UWORD)sizeof(struct AppMessage);
                            am->am_Type = AMTYPE_APPWINDOW;
                            am->am_ID = 1;
                            am->am_NumArgs = 0;
                            PutMsg(awport, (struct Message *)am);
                            WaitPort(awport);
                            got = (struct AppMessage *)GetMsg(awport);
                            ok = (got == am) && (got->am_Type == AMTYPE_APPWINDOW);
                            if (!ok)
                                fail = "SYNTHETIC AppMessage";
                            if (got)
                                FreeMem(got, sizeof(struct AppMessage));
                            else
                                FreeMem(am, sizeof(struct AppMessage));
                        }
                        RemoveAppWindow(aw);
                    }
                    DeleteMsgPort(awport);
                }
                CloseWindow(win);
            }
        }
        if (WorkbenchBase) {
            CloseLibrary(WorkbenchBase);
            WorkbenchBase = NULL;
        }
        if (IntuitionBase) {
            CloseLibrary((struct Library *)IntuitionBase);
            IntuitionBase = NULL;
        }
        /* Detail documents synthetic injection vs genuine OS events. */
        cov_case(&st, "wb_appwindow_add_remove", ok,
                 ok ? "SYNTHETIC" : fail);
    }

    /* Genuine Workbench AppWindow drop: host drags RAM icon onto AppWindow;
     * require AppMessage with am_NumArgs >= 1 (OS-generated args). */
    {
        struct Window *win;
        struct MsgPort *awport;
        struct AppWindow *aw;
        struct AppMessage *got;
        struct DiskObject *drop_icon;
        BPTR dfh;
        char req[128];
        LONG wi;
        const char *fail = "AddAppWindow";

        WorkbenchBase = OpenLibrary((CONST_STRPTR) "workbench.library", 37);
        IntuitionBase = (struct IntuitionBase *)OpenLibrary(
            (CONST_STRPTR) "intuition.library", 37);
        IconBase = OpenLibrary((CONST_STRPTR) "icon.library", 37);
        ok = (WorkbenchBase != NULL && IntuitionBase != NULL && IconBase != NULL);
        if (!ok)
            fail = "OpenLibrary";
        if (ok) {
            dfh = Open((CONST_STRPTR) "RAM:atest_drop", MODE_NEWFILE);
            if (dfh) {
                Write(dfh, (APTR) "DROP", 4);
                Close(dfh);
            }
            drop_icon = GetDefDiskObject(WBPROJECT);
            if (drop_icon) {
                /* Fixed drawer-relative icon position for host drag. */
                drop_icon->do_CurrentX = 24;
                drop_icon->do_CurrentY = 24;
                PutDiskObject((CONST_STRPTR) "RAM:atest_drop", drop_icon);
                FreeDiskObject(drop_icon);
            }
            /* Open RAM: drawer so WB shows the icon (listing refresh). */
            OpenWorkbenchObject((STRPTR) "RAM:", TAG_DONE);
            Delay(30);
            win = OpenWindowTags(
                NULL,
                WA_Left, 420,
                WA_Top, 80,
                WA_Width, 200,
                WA_Height, 120,
                WA_Title, (ULONG) "ATEST AppWin OS",
                WA_Flags, WFLG_DRAGBAR | WFLG_DEPTHGADGET | WFLG_ACTIVATE,
                WA_IDCMP, 0,
                TAG_DONE);
            ok = (win != NULL);
            if (!ok)
                fail = "OpenWindowTags";
            if (ok) {
                awport = CreateMsgPort();
                ok = (awport != NULL);
                if (ok) {
                    aw = AddAppWindow(2, 0, win, awport, TAG_DONE);
                    ok = (aw != NULL);
                    if (!ok)
                        fail = "AddAppWindow";
                    if (ok) {
                        sprintf(req,
                                "appwin_drop %d %d %d %d icon=atest_drop "
                                "icon_xy=36,36\n",
                                (int)win->LeftEdge, (int)win->TopEdge,
                                (int)win->Width, (int)win->Height);
                        cov_write_host_req("host_req.appwin", req);
                        got = NULL;
                        /* Host drags WB icon; wait for OS AppMessage with args.
                         * am_NumArgs>=1 distinguishes OS_GENERATED from SYNTHETIC. */
                        for (wi = 0; wi < 500; wi++) {
                            got = (struct AppMessage *)GetMsg(awport);
                            if (got)
                                break;
                            Delay(1);
                        }
                        if (got == NULL)
                            fail = "no AppMessage (drop not received)";
                        else if (got->am_Type != AMTYPE_APPWINDOW)
                            fail = "AppMessage wrong am_Type";
                        else if (got->am_NumArgs < 1)
                            fail = "AppMessage NumArgs=0 (SYNTHETIC-like)";
                        else if (got->am_ArgList == NULL)
                            fail = "AppMessage am_ArgList NULL";
                        else {
                            /* Argument identity: dropped object name must match. */
                            struct WBArg *arg0 = &got->am_ArgList[0];
                            const char *nm = arg0->wa_Name
                                ? (const char *)arg0->wa_Name
                                : "";
                            if (nm[0] == '\0')
                                fail = "AppMessage wa_Name empty";
                            else if (strstr(nm, "atest_drop") == NULL)
                                fail = "AppMessage wa_Name mismatch";
                            else
                                fail = NULL;
                        }
                        ok = (fail == NULL);
                        /* AppWindow lifecycle (Workbench docs): wa_Lock/wa_Name
                         * belong to Workbench — never UnLock or free them.
                         * ReplyMsg returns the message; drain before DeleteMsgPort. */
                        if (got)
                            ReplyMsg((struct Message *)got);
                        RemoveAppWindow(aw);
                        while ((got = (struct AppMessage *)GetMsg(awport)) != NULL)
                            ReplyMsg((struct Message *)got);
                    }
                    DeleteMsgPort(awport);
                }
                CloseWindow(win);
            }
            DeleteDiskObject((CONST_STRPTR) "RAM:atest_drop");
            DeleteFile((CONST_STRPTR) "RAM:atest_drop");
            /* Pair OpenWorkbenchObject — open RAM: drawer is a recurring lock holder. */
            CloseWorkbenchObject((CONST_STRPTR) "RAM:", TAG_DONE);
            Delay(20);
        }
        if (IconBase) {
            CloseLibrary(IconBase);
            IconBase = NULL;
        }
        if (WorkbenchBase) {
            CloseLibrary(WorkbenchBase);
            WorkbenchBase = NULL;
        }
        if (IntuitionBase) {
            CloseLibrary((struct Library *)IntuitionBase);
            IntuitionBase = NULL;
        }
        cov_case(&st, "wb_appwindow_os_drop", ok,
                 ok ? "OS_GENERATED arg_identity" : fail);
    }

    /* Drawer lock interaction: shared lock while reading file. */
    {
        BPTR dlock;
        BPTR fh2;
        UBYTE b2[8];

        dlock = Lock((CONST_STRPTR)DRAWER, SHARED_LOCK);
        ok = (dlock != 0);
        if (ok) {
            fh2 = Open((CONST_STRPTR)FILE_IN, MODE_OLDFILE);
            ok = (fh2 != 0);
            if (ok) {
                memset(b2, 0, sizeof(b2));
                n = Read(fh2, b2, 7);
                ok = (n == 7 && memcmp(b2, "WB_NOTE", 7) == 0);
                Close(fh2);
            }
            UnLock(dlock);
        }
        cov_case(&st, "wb_drawer_lock_interact", ok, ok ? NULL : "lock+read");
    }

    /* Volume lock: Examine RAM: as a directory/volume. */
    {
        BPTR vlock;
        const char *fail = "Lock RAM:";

        vlock = Lock((CONST_STRPTR) "RAM:", SHARED_LOCK);
        ok = (vlock != 0);
        if (ok) {
            fib = (struct FileInfoBlock *)AllocDosObject(DOS_FIB, NULL);
            ok = (fib != NULL);
            if (!ok)
                fail = "AllocDosObject";
            if (ok) {
                ok = Examine(vlock, fib);
                if (!ok)
                    fail = "Examine RAM:";
                if (ok)
                    ok = (fib->fib_DirEntryType > 0);
                if (!ok && fail[0] == 'E')
                    fail = "RAM: not dir";
                FreeDosObject(DOS_FIB, fib);
            }
            UnLock(vlock);
        }
        cov_case(&st, "wb_volume_lock_examine", ok, ok ? NULL : fail);
    }

    /* Project icon alongside drawer file — PutDiskObject for FILE_IN. */
    {
        struct DiskObject *fobj;
        struct DiskObject *got;
        const char *fail = "file icon";

        IconBase = OpenLibrary((CONST_STRPTR) "icon.library", 37);
        ok = (IconBase != NULL);
        if (!ok)
            fail = "icon.library";
        if (ok) {
            fobj = GetDefDiskObject(WBPROJECT);
            if (!fobj) {
                fobj = NewDiskObject(0);
                if (fobj)
                    fobj->do_Type = WBPROJECT;
            }
            ok = (fobj != NULL);
            if (!ok)
                fail = "GetDefDiskObject";
            if (ok) {
                ok = PutDiskObject((CONST_STRPTR)FILE_IN, fobj);
                FreeDiskObject(fobj);
                if (!ok)
                    fail = "PutDiskObject";
            }
            if (ok) {
                got = GetDiskObject((CONST_STRPTR)FILE_IN);
                ok = (got != NULL);
                if (!ok)
                    fail = "GetDiskObject";
                if (got)
                    FreeDiskObject(got);
            }
            /* .info sibling must be visible to ExamineNext-style listing. */
            if (ok) {
                BPTR dlock;
                BOOL saw_info = FALSE;

                dlock = Lock((CONST_STRPTR)DRAWER, SHARED_LOCK);
                ok = (dlock != 0);
                if (ok) {
                    fib = (struct FileInfoBlock *)AllocDosObject(DOS_FIB, NULL);
                    ok = (fib != NULL);
                    if (ok) {
                        if (Examine(dlock, fib)) {
                            while (ExNext(dlock, fib)) {
                                if (strstr((char *)fib->fib_FileName, "note.txt.info") != NULL ||
                                    strstr((char *)fib->fib_FileName, ".info") != NULL)
                                    saw_info = TRUE;
                            }
                        }
                        FreeDosObject(DOS_FIB, fib);
                    }
                    UnLock(dlock);
                    ok = saw_info;
                    if (!ok)
                        fail = "no .info in drawer";
                }
            }
            CloseLibrary(IconBase);
            IconBase = NULL;
        }
        DeleteFile((CONST_STRPTR)(FILE_IN ".info"));
        cov_case(&st, "wb_file_icon_present", ok, ok ? NULL : fail);
    }

    DeleteFile((CONST_STRPTR)FILE_IN);
    DeleteFile((CONST_STRPTR)(STAGING_ROOT "/wbdrawer.info"));
    DeleteFile((CONST_STRPTR)DRAWER);

    cov_finish_batch(&st, "workbench");
    cov_close(&st);
    cov_write_done("workbench.done");
    return st.fails;
}
