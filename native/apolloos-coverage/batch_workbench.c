/* Workbench / RAM drawer behavioural batch — drawer + icon + file ops. */
#include "common.h"

#include <dos/dos.h>
#include <workbench/workbench.h>
#include <workbench/icon.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <proto/icon.h>
#include <string.h>

#define STAGING STAGING_ROOT
#define DRAWER STAGING_ROOT "/wbdrawer"
#define FILE_IN DRAWER "/note.txt"

struct Library *IconBase;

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

    DeleteFile((CONST_STRPTR)FILE_IN);
    DeleteFile((CONST_STRPTR)(STAGING_ROOT "/wbdrawer.info"));
    DeleteFile((CONST_STRPTR)DRAWER);

    cov_finish_batch(&st, "workbench");
    cov_close(&st);
    cov_write_done("workbench.done");
    return st.fails;
}
