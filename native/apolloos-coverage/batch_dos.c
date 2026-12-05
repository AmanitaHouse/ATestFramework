/* dos.library behavioural batch — handles, locks, seek, IoErr. */
#include "common.h"

#include <dos/datetime.h>
#include <dos/dos.h>
#include <dos/dosextens.h>
#include <proto/dos.h>
#include <stdio.h>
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

    /* Competing locks: exclusive held → second exclusive AND shared fail with
     * ERROR_OBJECT_IN_USE (actual contention, not merely a NULL lock). */
    {
        BPTR lock2;
        BPTR shared;
        const char *fail = "exclusive contention";

        lock = Lock((CONST_STRPTR)PATH_DIR, EXCLUSIVE_LOCK);
        ok = (lock != 0);
        if (!ok)
            fail = "EXCLUSIVE_LOCK";
        if (ok) {
            SetIoErr(0);
            lock2 = Lock((CONST_STRPTR)PATH_DIR, EXCLUSIVE_LOCK);
            ok = (lock2 == 0) && (IoErr() == ERROR_OBJECT_IN_USE);
            if (!ok)
                fail = "2nd exclusive IoErr";
            if (lock2)
                UnLock(lock2);
            if (ok) {
                SetIoErr(0);
                shared = Lock((CONST_STRPTR)PATH_DIR, SHARED_LOCK);
                ok = (shared == 0) && (IoErr() == ERROR_OBJECT_IN_USE);
                if (!ok)
                    fail = "shared vs exclusive IoErr";
                if (shared)
                    UnLock(shared);
            }
            UnLock(lock);
        }
        cov_case(&st, "dos_lock_contention", ok, ok ? NULL : fail);
    }

    /* Concurrent shared locks succeed. */
    {
        BPTR lock2;

        lock = Lock((CONST_STRPTR)PATH_DIR, SHARED_LOCK);
        lock2 = Lock((CONST_STRPTR)PATH_DIR, SHARED_LOCK);
        ok = (lock != 0) && (lock2 != 0);
        if (lock2)
            UnLock(lock2);
        if (lock)
            UnLock(lock);
        cov_case(&st, "dos_shared_concurrent", ok, ok ? NULL : "shared locks");
    }

    /* Object-in-use: exclusive lock held → DeleteFile fails with IoErr. */
    {
        BPTR flock;

        fh = Open((CONST_STRPTR)PATH_FILE, MODE_NEWFILE);
        if (fh) {
            Write(fh, (APTR) "X", 1);
            Close(fh);
        }
        flock = Lock((CONST_STRPTR)PATH_FILE, EXCLUSIVE_LOCK);
        ok = (flock != 0);
        if (ok) {
            SetIoErr(0);
            ok = !DeleteFile((CONST_STRPTR)PATH_FILE);
            err = IoErr();
            /* Require documented ERROR_OBJECT_IN_USE (202). */
            ok = ok && (err == ERROR_OBJECT_IN_USE);
            UnLock(flock);
        }
        DeleteFile((CONST_STRPTR)PATH_FILE);
        cov_case(&st, "dos_ioerr_object_in_use", ok, ok ? NULL : "IoErr!=202");
    }

    /* Rename round-trip: write, Rename, open under new name. */
    {
        BPTR fh2;
        const char *src = STAGING_ROOT "/dos_ren_src.bin";
        const char *dst = STAGING_ROOT "/dos_ren_dst.bin";

        DeleteFile((CONST_STRPTR)dst);
        DeleteFile((CONST_STRPTR)src);
        fh = Open((CONST_STRPTR)src, MODE_NEWFILE);
        ok = (fh != 0);
        if (ok) {
            ok = (Write(fh, (APTR) "RENAME_OK", 9) == 9);
            Close(fh);
        }
        if (ok)
            ok = Rename((CONST_STRPTR)src, (CONST_STRPTR)dst);
        if (ok) {
            fh2 = Open((CONST_STRPTR)dst, MODE_OLDFILE);
            ok = (fh2 != 0);
            if (ok) {
                memset(buf, 0, sizeof(buf));
                n = Read(fh2, buf, 9);
                ok = (n == 9 && memcmp(buf, "RENAME_OK", 9) == 0);
                Close(fh2);
            }
            /* Source must be gone after successful Rename. */
            if (ok) {
                SetIoErr(0);
                fh2 = Open((CONST_STRPTR)src, MODE_OLDFILE);
                ok = (fh2 == 0);
                if (fh2)
                    Close(fh2);
            }
        }
        DeleteFile((CONST_STRPTR)dst);
        DeleteFile((CONST_STRPTR)src);
        cov_case(&st, "dos_rename_roundtrip", ok, ok ? NULL : "Rename");
    }

    /* ParentDir of a lock returns a usable parent lock. */
    {
        BPTR parent;
        BPTR child;
        const char *fail = "ParentDir";

        lock = CreateDir((CONST_STRPTR)PATH_DIR);
        if (lock)
            UnLock(lock);
        child = Lock((CONST_STRPTR)PATH_DIR, SHARED_LOCK);
        ok = (child != 0);
        if (!ok)
            fail = "Lock child";
        if (ok) {
            parent = ParentDir(child);
            ok = (parent != 0);
            if (!ok)
                fail = "ParentDir NULL";
            if (ok) {
                fib = (struct FileInfoBlock *)AllocDosObject(DOS_FIB, NULL);
                ok = (fib != NULL);
                if (!ok)
                    fail = "AllocDosObject FIB";
                if (ok) {
                    if (!Examine(parent, fib)) {
                        ok = FALSE;
                        fail = "Examine parent";
                    } else if (fib->fib_DirEntryType <= 0) {
                        ok = FALSE;
                        fail = "parent not dir";
                    }
                    FreeDosObject(DOS_FIB, fib);
                }
                UnLock(parent);
            }
            UnLock(child);
        }
        DeleteFile((CONST_STRPTR)PATH_DIR);
        cov_case(&st, "dos_parent_of_lock", ok, ok ? NULL : fail);
    }

    /* CurrentDir change and restore — process directory lifecycle. */
    {
        BPTR old;
        BPTR neu;
        BPTR cur;
        const char *fail = "CurrentDir";

        lock = CreateDir((CONST_STRPTR)PATH_DIR);
        if (lock)
            UnLock(lock);
        neu = Lock((CONST_STRPTR)PATH_DIR, SHARED_LOCK);
        ok = (neu != 0);
        if (!ok)
            fail = "Lock PATH_DIR";
        if (ok) {
            old = CurrentDir(neu);
            cur = Lock((CONST_STRPTR) "", SHARED_LOCK);
            ok = (cur != 0);
            if (!ok)
                fail = "Lock \"\"";
            if (ok) {
                fib = (struct FileInfoBlock *)AllocDosObject(DOS_FIB, NULL);
                ok = (fib != NULL);
                if (ok) {
                    ok = Examine(cur, fib);
                    /* Current dir should be our staging subdir. */
                    if (ok)
                        ok = (strstr((char *)fib->fib_FileName, "dos_lockdir") !=
                              NULL);
                    if (!ok)
                        fail = "CurrentDir name";
                    FreeDosObject(DOS_FIB, fib);
                }
                UnLock(cur);
            }
            /* Restore previous CurrentDir; unlock the lock we installed. */
            CurrentDir(old);
            UnLock(neu);
        }
        DeleteFile((CONST_STRPTR)PATH_DIR);
        cov_case(&st, "dos_currentdir_restore", ok, ok ? NULL : fail);
    }

    /* DupLock yields an independent shared lock. */
    {
        BPTR dup;
        const char *fail = "DupLock";

        fh = Open((CONST_STRPTR)PATH_FILE, MODE_NEWFILE);
        if (fh) {
            Write(fh, (APTR) "DUP", 3);
            Close(fh);
        }
        lock = Lock((CONST_STRPTR)PATH_FILE, SHARED_LOCK);
        ok = (lock != 0);
        if (!ok)
            fail = "Lock";
        if (ok) {
            dup = DupLock(lock);
            ok = (dup != 0);
            if (!ok)
                fail = "DupLock NULL";
            if (ok) {
                UnLock(lock);
                lock = 0;
                fib = (struct FileInfoBlock *)AllocDosObject(DOS_FIB, NULL);
                ok = (fib != NULL);
                if (ok) {
                    ok = Examine(dup, fib);
                    if (!ok)
                        fail = "Examine dup";
                    FreeDosObject(DOS_FIB, fib);
                }
                UnLock(dup);
            }
            if (lock)
                UnLock(lock);
        }
        DeleteFile((CONST_STRPTR)PATH_FILE);
        cov_case(&st, "dos_duplock", ok, ok ? NULL : fail);
    }

    /* Process lifecycle: System() waits for Echo; rc 0 and stdout file. */
    {
        BPTR fh2;
        const char *outp = STAGING_ROOT "/dos_sys_echo.out";
        LONG rc;
        const char *fail = "System Echo";

        DeleteFile((CONST_STRPTR)outp);
        rc = System(
            (CONST_STRPTR) "C:Echo >" STAGING_ROOT "/dos_sys_echo.out DOS_SYS_OK",
            NULL);
        ok = (rc == 0);
        if (!ok)
            fail = "System rc";
        if (ok) {
            fh2 = Open((CONST_STRPTR)outp, MODE_OLDFILE);
            ok = (fh2 != 0);
            if (!ok)
                fail = "Open echo out";
            if (ok) {
                memset(buf, 0, sizeof(buf));
                n = Read(fh2, buf, (LONG)sizeof(buf) - 1);
                Close(fh2);
                if (n < 0)
                    n = 0;
                buf[n] = 0;
                ok = (strstr((char *)buf, "DOS_SYS_OK") != NULL);
                if (!ok)
                    fail = "Echo body";
            }
        }
        DeleteFile((CONST_STRPTR)outp);
        cov_case(&st, "dos_system_echo_rc", ok, ok ? NULL : fail);
    }

    /* ExNext enumerates directory entries after Examine. */
    {
        BPTR dlock;
        BOOL saw_probe = FALSE;
        const char *fail = "ExNext";

        DeleteFile((CONST_STRPTR)PATH_FILE);
        fh = Open((CONST_STRPTR)PATH_FILE, MODE_NEWFILE);
        if (fh) {
            Write(fh, (APTR) "E", 1);
            Close(fh);
        }
        lock = CreateDir((CONST_STRPTR)PATH_DIR);
        if (lock)
            UnLock(lock);
        /* Place a file inside PATH_DIR for ExNext. */
        {
            char child[96];
            strcpy(child, PATH_DIR);
            strcat(child, "/child.bin");
            fh = Open((CONST_STRPTR)child, MODE_NEWFILE);
            if (fh) {
                Write(fh, (APTR) "C", 1);
                Close(fh);
            }
            dlock = Lock((CONST_STRPTR)PATH_DIR, SHARED_LOCK);
            ok = (dlock != 0);
            if (!ok)
                fail = "Lock dir";
            if (ok) {
                fib = (struct FileInfoBlock *)AllocDosObject(DOS_FIB, NULL);
                ok = (fib != NULL);
                if (!ok)
                    fail = "AllocDosObject";
                if (ok) {
                    ok = Examine(dlock, fib);
                    if (!ok)
                        fail = "Examine";
                    while (ok && ExNext(dlock, fib)) {
                        if (strstr((char *)fib->fib_FileName, "child") != NULL)
                            saw_probe = TRUE;
                    }
                    /* ExNext ends with ERROR_NO_MORE_ENTRIES. */
                    err = IoErr();
                    ok = saw_probe && (err == ERROR_NO_MORE_ENTRIES);
                    if (!saw_probe)
                        fail = "child not listed";
                    else if (err != ERROR_NO_MORE_ENTRIES)
                        fail = "IoErr!=NO_MORE_ENTRIES";
                    FreeDosObject(DOS_FIB, fib);
                }
                UnLock(dlock);
            }
            DeleteFile((CONST_STRPTR)child);
        }
        DeleteFile((CONST_STRPTR)PATH_DIR);
        DeleteFile((CONST_STRPTR)PATH_FILE);
        cov_case(&st, "dos_exnext_enumerate", ok, ok ? NULL : fail);
    }

    /* SetProtection round-trip on a probe file. */
    {
        LONG prot;
        const char *fail = "SetProtection";

        fh = Open((CONST_STRPTR)PATH_FILE, MODE_NEWFILE);
        ok = (fh != 0);
        if (ok) {
            Write(fh, (APTR) "P", 1);
            Close(fh);
        }
        if (ok) {
            ok = SetProtection((CONST_STRPTR)PATH_FILE, FIBF_ARCHIVE);
            if (!ok)
                fail = "SetProtection archive";
        }
        if (ok) {
            lock = Lock((CONST_STRPTR)PATH_FILE, SHARED_LOCK);
            ok = (lock != 0);
            if (!ok)
                fail = "Lock";
            if (ok) {
                fib = (struct FileInfoBlock *)AllocDosObject(DOS_FIB, NULL);
                ok = (fib != NULL);
                if (ok) {
                    ok = Examine(lock, fib);
                    prot = fib->fib_Protection;
                    /* ARCHIVE bit set in protection word. */
                    ok = ok && ((prot & FIBF_ARCHIVE) != 0);
                    if (!ok)
                        fail = "FIBF_ARCHIVE not set";
                    FreeDosObject(DOS_FIB, fib);
                }
                UnLock(lock);
            }
        }
        SetProtection((CONST_STRPTR)PATH_FILE, 0);
        DeleteFile((CONST_STRPTR)PATH_FILE);
        cov_case(&st, "dos_setprotection", ok, ok ? NULL : fail);
    }

    /* DeleteFile removes a freshly written file (Lock after must fail). */
    {
        const char *fail = "DeleteFile";
        const char *path = STAGING_ROOT "/dos_del_probe.bin";

        DeleteFile((CONST_STRPTR)path);
        fh = Open((CONST_STRPTR)path, MODE_NEWFILE);
        ok = (fh != 0);
        if (ok) {
            Write(fh, (APTR) "D", 1);
            Close(fh);
        }
        if (ok) {
            ok = DeleteFile((CONST_STRPTR)path);
            if (!ok)
                fail = "DeleteFile returned FALSE";
        }
        if (ok) {
            lock = Lock((CONST_STRPTR)path, SHARED_LOCK);
            ok = (lock == 0);
            if (!ok) {
                UnLock(lock);
                fail = "file still lockable";
            }
        }
        DeleteFile((CONST_STRPTR)path);
        cov_case(&st, "dos_delete_file", ok, ok ? NULL : fail);
    }

    /* CreateDir then DeleteFile removes the empty drawer. */
    {
        const char *fail = "CreateDir";
        const char *dpath = STAGING_ROOT "/dos_mkdir_probe";

        DeleteFile((CONST_STRPTR)dpath);
        lock = CreateDir((CONST_STRPTR)dpath);
        ok = (lock != 0);
        if (ok)
            UnLock(lock);
        if (ok) {
            ok = DeleteFile((CONST_STRPTR)dpath);
            if (!ok)
                fail = "DeleteFile dir";
        }
        if (ok) {
            lock = Lock((CONST_STRPTR)dpath, SHARED_LOCK);
            ok = (lock == 0);
            if (!ok) {
                UnLock(lock);
                fail = "dir still lockable";
            }
        }
        DeleteFile((CONST_STRPTR)dpath);
        cov_case(&st, "dos_create_delete_dir", ok, ok ? NULL : fail);
    }

    /* SetComment round-trip via Examine. */
    {
        const char *fail = "SetComment";

        fh = Open((CONST_STRPTR)PATH_FILE, MODE_NEWFILE);
        ok = (fh != 0);
        if (ok) {
            Write(fh, (APTR) "C", 1);
            Close(fh);
        }
        if (ok) {
            ok = SetComment((CONST_STRPTR)PATH_FILE, (CONST_STRPTR) "ATEST_CMT");
            if (!ok)
                fail = "SetComment FALSE";
        }
        if (ok) {
            lock = Lock((CONST_STRPTR)PATH_FILE, SHARED_LOCK);
            ok = (lock != 0);
            if (!ok)
                fail = "Lock";
            if (ok) {
                fib = (struct FileInfoBlock *)AllocDosObject(DOS_FIB, NULL);
                ok = (fib != NULL);
                if (ok) {
                    ok = Examine(lock, fib);
                    if (!ok)
                        fail = "Examine";
                    else if (strcmp((char *)fib->fib_Comment, "ATEST_CMT") != 0) {
                        ok = FALSE;
                        fail = "comment mismatch";
                    }
                    FreeDosObject(DOS_FIB, fib);
                }
                UnLock(lock);
            }
        }
        SetComment((CONST_STRPTR)PATH_FILE, (CONST_STRPTR) "");
        DeleteFile((CONST_STRPTR)PATH_FILE);
        cov_case(&st, "dos_setcomment", ok, ok ? NULL : fail);
    }

    /* DeleteFile missing object: FALSE and IoErr set (error handling). */
    {
        const char *miss = STAGING_ROOT "/dos_no_such_delete_xyz";
        LONG ierr;

        DeleteFile((CONST_STRPTR)miss);
        SetIoErr(0);
        ok = !DeleteFile((CONST_STRPTR)miss);
        ierr = IoErr();
        if (ok && ierr == 0)
            ok = FALSE;
        cov_case(&st, "dos_ioerr_delete_missing", ok,
                 ok ? NULL : "DeleteFile/IoErr");
    }

    /* NameFromLock ownership: lock → name buffer → UnLock. */
    {
        char nbuf[108];
        const char *fail = "NameFromLock";

        fh = Open((CONST_STRPTR)PATH_FILE, MODE_NEWFILE);
        ok = (fh != 0);
        if (ok) {
            Write(fh, (APTR) "N", 1);
            Close(fh);
        }
        if (ok) {
            lock = Lock((CONST_STRPTR)PATH_FILE, SHARED_LOCK);
            ok = (lock != 0);
            if (!ok)
                fail = "Lock";
        }
        if (ok) {
            memset(nbuf, 0, sizeof(nbuf));
            ok = NameFromLock(lock, (STRPTR)nbuf, (LONG)sizeof(nbuf));
            if (!ok)
                fail = "NameFromLock FALSE";
            else if (strstr(nbuf, "dos_probe") == NULL) {
                ok = FALSE;
                fail = "name missing dos_probe";
            }
            UnLock(lock);
        }
        DeleteFile((CONST_STRPTR)PATH_FILE);
        cov_case(&st, "dos_namefromlock", ok, ok ? NULL : fail);
    }

    /* SetFileDate lifecycle: stamp → Examine DateStamp compare. */
    {
        struct DateStamp ds;
        const char *fail = "SetFileDate";

        fh = Open((CONST_STRPTR)PATH_FILE, MODE_NEWFILE);
        ok = (fh != 0);
        if (ok) {
            Write(fh, (APTR) "T", 1);
            Close(fh);
        }
        if (ok) {
            DateStamp(&ds);
            ds.ds_Tick = 0;
            ok = SetFileDate((CONST_STRPTR)PATH_FILE, &ds);
            if (!ok)
                fail = "SetFileDate FALSE";
        }
        if (ok) {
            lock = Lock((CONST_STRPTR)PATH_FILE, SHARED_LOCK);
            ok = (lock != 0);
            if (!ok)
                fail = "Lock";
            if (ok) {
                fib = (struct FileInfoBlock *)AllocDosObject(DOS_FIB, NULL);
                ok = (fib != NULL);
                if (ok) {
                    ok = Examine(lock, fib);
                    if (!ok)
                        fail = "Examine";
                    else if (fib->fib_Date.ds_Days != ds.ds_Days ||
                             fib->fib_Date.ds_Minute != ds.ds_Minute) {
                        ok = FALSE;
                        fail = "DateStamp mismatch";
                    }
                    FreeDosObject(DOS_FIB, fib);
                }
                UnLock(lock);
            }
        }
        DeleteFile((CONST_STRPTR)PATH_FILE);
        cov_case(&st, "dos_setfiledate", ok, ok ? NULL : fail);
    }

    /*
     * Boundary past EOF: Seek beyond EOF may return error (dos Autodoc /
     * version-dependent) OR succeed with subsequent Read returning 0.
     * Either documented outcome PASSes; nonzero Read FAILs.
     */
    {
        const char *fail = "past EOF";
        char detail[80];

        fh = Open((CONST_STRPTR)PATH_FILE, MODE_NEWFILE);
        ok = (fh != 0);
        if (ok) {
            Write(fh, (APTR) "XY", 2);
            Close(fh);
        }
        if (ok) {
            fh = Open((CONST_STRPTR)PATH_FILE, MODE_OLDFILE);
            ok = (fh != 0);
            if (ok) {
                pos = Seek(fh, 100, OFFSET_BEGINNING);
                if (pos < 0) {
                    ok = TRUE;
                    sprintf(detail, "Seek rejected IoErr=%ld", (long)IoErr());
                    fail = NULL;
                } else {
                    n = Read(fh, buf, 8);
                    ok = (n == 0);
                    if (!ok)
                        fail = "Read past EOF nonzero";
                    else {
                        sprintf(detail, "Seek ok Read=0");
                        fail = NULL;
                    }
                }
                Close(fh);
            }
        }
        DeleteFile((CONST_STRPTR)PATH_FILE);
        cov_case(&st, "dos_seek_past_eof", ok,
                 ok ? (fail ? NULL : detail) : fail);
    }

    /* Empty file: Open/Read returns 0 (boundary). */
    {
        fh = Open((CONST_STRPTR)PATH_FILE, MODE_NEWFILE);
        ok = (fh != 0);
        if (ok)
            Close(fh);
        if (ok) {
            fh = Open((CONST_STRPTR)PATH_FILE, MODE_OLDFILE);
            ok = (fh != 0);
            if (ok) {
                n = Read(fh, buf, 8);
                ok = (n == 0);
                Close(fh);
            }
        }
        DeleteFile((CONST_STRPTR)PATH_FILE);
        cov_case(&st, "dos_read_empty", ok, ok ? NULL : "empty Read");
    }

    /* Exclusive lock prevents DeleteFile (object in use / protected). */
    {
        const char *fail = "exclusive vs DeleteFile";
        const char *path = STAGING_ROOT "/dos_excl_del.bin";

        DeleteFile((CONST_STRPTR)path);
        fh = Open((CONST_STRPTR)path, MODE_NEWFILE);
        ok = (fh != 0);
        if (ok) {
            Write(fh, (APTR) "E", 1);
            Close(fh);
        }
        if (ok) {
            lock = Lock((CONST_STRPTR)path, EXCLUSIVE_LOCK);
            ok = (lock != 0);
            if (!ok)
                fail = "EXCLUSIVE_LOCK";
            if (ok) {
                ok = !DeleteFile((CONST_STRPTR)path);
                if (!ok)
                    fail = "DeleteFile succeeded under exclusive";
                UnLock(lock);
            }
        }
        DeleteFile((CONST_STRPTR)path);
        cov_case(&st, "dos_excl_blocks_delete", ok, ok ? NULL : fail);
    }

    /* Delete probe artefacts (best-effort). */
    DeleteFile((CONST_STRPTR)PATH_FILE);
    DeleteFile((CONST_STRPTR)PATH_DIR);

    cov_finish_batch(&st, "dos");
    cov_close(&st);
    cov_write_done("dos.done");
    return st.fails;
}
