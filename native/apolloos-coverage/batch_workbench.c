/* Workbench / RAM drawer behavioural batch — drawer + icon + file ops. */
#include "common.h"

#include <dos/dos.h>
#include <intuition/intuition.h>
#include <workbench/workbench.h>
#include <workbench/icon.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <proto/icon.h>
#include <proto/intuition.h>
#include <proto/wb.h>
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

    /* AppWindow port message delivery — AddAppWindow, deliver AppMessage on the
     * registered port, GetMsg/verify, RemoveAppWindow. */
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
                WA_Title, (ULONG) "ATEST AppWin",
                WA_Flags, WFLG_DRAGBAR | WFLG_DEPTHGADGET | WFLG_ACTIVATE,
                WA_IDCMP, 0,
                TAG_DONE);
            ok = (win != NULL);
            if (!ok)
                fail = "OpenWindowTags";
            if (ok) {
                awport = CreateMsgPort();
                ok = (awport != NULL);
                if (!ok)
                    fail = "CreateMsgPort";
                if (ok) {
                    aw = AddAppWindow(1, 0, win, awport, TAG_DONE);
                    ok = (aw != NULL);
                    if (!ok)
                        fail = "AddAppWindow";
                    if (ok) {
                        am = (struct AppMessage *)AllocMem(
                            sizeof(struct AppMessage), MEMF_PUBLIC | MEMF_CLEAR);
                        ok = (am != NULL);
                        if (!ok)
                            fail = "AllocMem AppMessage";
                        if (ok) {
                            am->am_Message.mn_Node.ln_Type = NT_MESSAGE;
                            am->am_Message.mn_Length =
                                (UWORD)sizeof(struct AppMessage);
                            am->am_Message.mn_ReplyPort = NULL;
                            am->am_Type = AMTYPE_APPWINDOW;
                            am->am_ID = 1;
                            am->am_NumArgs = 0;
                            PutMsg(awport, (struct Message *)am);
                            WaitPort(awport);
                            got = (struct AppMessage *)GetMsg(awport);
                            ok = (got == am) &&
                                 (got->am_Type == AMTYPE_APPWINDOW) &&
                                 (got->am_ID == 1);
                            if (!ok)
                                fail = "AppMessage delivery";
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
        cov_case(&st, "wb_appwindow_add_remove", ok, ok ? NULL : fail);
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

    DeleteFile((CONST_STRPTR)FILE_IN);
    DeleteFile((CONST_STRPTR)(STAGING_ROOT "/wbdrawer.info"));
    DeleteFile((CONST_STRPTR)DRAWER);

    cov_finish_batch(&st, "workbench");
    cov_close(&st);
    cov_write_done("workbench.done");
    return st.fails;
}
