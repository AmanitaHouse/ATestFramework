/* dos.library behavioural batch — handles, locks, seek, IoErr. */
#include "common.h"

#include <dos/dos.h>
#include <dos/dosextens.h>
#include <proto/dos.h>
#include <string.h>

#define STAGING STAGING_ROOT
#define PATH_FILE STAGING_ROOT "/dos_probe.bin"
#define PATH_MISS STAGING_ROOT "/dos_missing_no_such"
#define PATH_DIR STAGING_ROOT "/dos_lockdir"

LONG run_batch_dos(void)
{
    struct CovState st;
    char out_path[96];
    BPTR fh;
    BPTR lock;
    LONG n;
    LONG pos;
    LONG err;
    UBYTE buf[32];
    BOOL ok;
    struct FileInfoBlock *fib;

    strcpy(out_path, STAGING);
    strcat(out_path, "/dos.out");
    cov_init(&st, out_path);

    /* Native Open/Write/Read/Close round-trip. */
    fh = Open((CONST_STRPTR)PATH_FILE, MODE_NEWFILE);
    ok = (fh != 0);
    if (ok) {
        n = Write(fh, (APTR) "ATEST_DOS_BODY", 14);
        ok = (n == 14);
        Close(fh);
    }
    if (ok) {
        fh = Open((CONST_STRPTR)PATH_FILE, MODE_OLDFILE);
        ok = (fh != 0);
        if (ok) {
            memset(buf, 0, sizeof(buf));
            n = Read(fh, buf, 14);
            ok = (n == 14 && memcmp(buf, "ATEST_DOS_BODY", 14) == 0);
            Close(fh);
        }
    }
    cov_case(&st, "dos_fh_write_read", ok, ok ? NULL : "Open/Write/Read");

    /* Seek OFFSET_BEGINNING / CURRENT / END. */
    fh = Open((CONST_STRPTR)PATH_FILE, MODE_OLDFILE);
    ok = (fh != 0);
    if (ok) {
        pos = Seek(fh, 6, OFFSET_BEGINNING);
        ok = (pos >= 0);
        if (ok) {
            memset(buf, 0, sizeof(buf));
            n = Read(fh, buf, 4);
            ok = (n == 4 && memcmp(buf, "DOS_", 4) == 0);
        }
        if (ok) {
            pos = Seek(fh, 0, OFFSET_END);
            ok = (pos >= 0);
            pos = Seek(fh, 0, OFFSET_CURRENT);
            /* After END seek + CURRENT, position should be EOF (14). */
            ok = ok && (pos == 14);
        }
        if (ok) {
            pos = Seek(fh, -4, OFFSET_CURRENT);
            ok = (pos >= 0);
            memset(buf, 0, sizeof(buf));
            n = Read(fh, buf, 4);
            ok = ok && (n == 4 && memcmp(buf, "BODY", 4) == 0);
        }
        Close(fh);
    }
    cov_case(&st, "dos_seek", ok, ok ? NULL : "Seek/Read");

    /* Lock SHARED + Examine. */
    lock = CreateDir((CONST_STRPTR)PATH_DIR);
    if (lock)
        UnLock(lock);
    lock = Lock((CONST_STRPTR)PATH_DIR, SHARED_LOCK);
    ok = (lock != 0);
    if (ok) {
        fib = (struct FileInfoBlock *)AllocDosObject(DOS_FIB, NULL);
        ok = (fib != NULL);
        if (ok) {
            ok = Examine(lock, fib);
            if (ok)
                ok = (fib->fib_DirEntryType > 0);
            FreeDosObject(DOS_FIB, fib);
        }
        UnLock(lock);
    }
    cov_case(&st, "dos_lock_examine", ok, ok ? NULL : "Lock/Examine");

    /* Exclusive lock then release. */
    lock = Lock((CONST_STRPTR)PATH_DIR, EXCLUSIVE_LOCK);
    ok = (lock != 0);
    if (lock)
        UnLock(lock);
    cov_case(&st, "dos_lock_exclusive", ok, ok ? NULL : "EXCLUSIVE_LOCK");

    /* Missing Open → IoErr ERROR_OBJECT_NOT_FOUND (205). */
    SetIoErr(0);
    fh = Open((CONST_STRPTR)PATH_MISS, MODE_OLDFILE);
    ok = (fh == 0);
    err = IoErr();
    if (fh)
        Close(fh);
    ok = ok && (err == ERROR_OBJECT_NOT_FOUND);
    cov_case(&st, "dos_ioerr_missing", ok, ok ? NULL : "IoErr!=205");

    /* Delete probe artefacts (best-effort). */
    DeleteFile((CONST_STRPTR)PATH_FILE);
    DeleteFile((CONST_STRPTR)PATH_DIR);

    cov_finish_batch(&st, "dos");
    cov_close(&st);
    cov_write_done("dos.done");
    return st.fails;
}
