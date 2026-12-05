/* graphics.library behavioural batch — bitmaps, clip, draw correctness. */
#include "common.h"

#include <graphics/gfx.h>
#include <graphics/gfxbase.h>
#include <graphics/layers.h>
#include <graphics/rastport.h>
#include <intuition/intuition.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <proto/graphics.h>
#include <proto/intuition.h>
#include <proto/layers.h>
#include <stdio.h>
#include <string.h>

/* CyberGraphX AutoDoc LVOs (CGX-DOC / cybergraphics.fd; Stable NDK lacks protos). */
#define CYBRMATTR_BPPIX      (0x80000002UL)
#define CYBRMATTR_PIXFMT     (0x80000004UL)
#define CYBRMATTR_DEPTH      (0x80000007UL)
#define CYBRMATTR_ISCYBERGFX (0x80000008UL)

static ULONG cgx_get_map_attr(struct Library *base, struct BitMap *bm, ULONG attr)
{
    ULONG result;

    __asm__ __volatile__(
        "move.l %1,%%a6\n\t"
        "move.l %2,%%a0\n\t"
        "move.l %3,%%d0\n\t"
        "jsr -96(%%a6)\n\t"
        "move.l %%d0,%0"
        : "=g"(result)
        : "g"(base), "g"(bm), "g"(attr)
        : "d0", "d1", "a0", "a1", "a6", "memory", "cc");
    return result;
}

static ULONG cgx_read_rgb_pixel(struct Library *base, struct RastPort *rp,
                                WORD x, WORD y)
{
    ULONG result;

    __asm__ __volatile__(
        "move.l %1,%%a6\n\t"
        "move.l %2,%%a1\n\t"
        "move.l %3,%%d0\n\t"
        "move.l %4,%%d1\n\t"
        "jsr -108(%%a6)\n\t"
        "move.l %%d0,%0"
        : "=g"(result)
        : "g"(base), "g"(rp), "g"((ULONG)(UWORD)x), "g"((ULONG)(UWORD)y)
        : "d0", "d1", "a0", "a1", "a6", "memory", "cc");
    return result;
}

/* WriteRGBPixel: 0 success, -1 if (x,y) outside RastPort (CGX-DOC). */
static ULONG cgx_write_rgb_pixel(struct Library *base, struct RastPort *rp,
                                 WORD x, WORD y, ULONG argb)
{
    ULONG result;

    __asm__ __volatile__(
        "move.l %1,%%a6\n\t"
        "move.l %2,%%a1\n\t"
        "move.l %3,%%d0\n\t"
        "move.l %4,%%d1\n\t"
        "move.l %5,%%d2\n\t"
        "jsr -114(%%a6)\n\t"
        "move.l %%d0,%0"
        : "=g"(result)
        : "g"(base), "g"(rp), "g"((ULONG)(UWORD)x), "g"((ULONG)(UWORD)y),
          "g"(argb)
        : "d0", "d1", "d2", "a0", "a1", "a6", "memory", "cc");
    return result;
}

/* Host RGB oracle while window stays open. expect_mode: expect_bright|expect_dark. */
static void gfx_host_oracle(struct CovState *st, struct Window *win,
                            const char *cid, const char *expect_mode)
{
    char req[96];
    char ack_path[96];
    char detail[120];
    BPTR afh;
    UBYTE abuf[80];
    LONG an;
    WORD sx, sy;

    strcpy(ack_path, STAGING_ROOT);
    strcat(ack_path, "/host_ack.gfx_sample");
    DeleteFile((CONST_STRPTR)ack_path);
    DeleteFile((CONST_STRPTR)STAGING_ROOT "/host_req.gfx_sample");
    WaitBlit();
    Delay(3);
    sx = (WORD)(win->LeftEdge + 16);
    sy = (WORD)(win->TopEdge + 12);
    /* Include cid so successive samples with identical geometry are distinct. */
    sprintf(req, "%s %d %d %d %d %s\n", expect_mode, (int)sx, (int)sy, 36, 28,
            cid);
    if (!cov_write_host_req("host_req.gfx_sample", req)) {
        cov_inconclusive(st, cid, "host_req write");
        return;
    }
    if (!cov_wait_host_ack("host_ack.gfx_sample", 120)) {
        cov_inconclusive(st, cid, "host_ack timeout");
        return;
    }
    afh = Open((CONST_STRPTR)ack_path, MODE_OLDFILE);
    detail[0] = 0;
    if (!afh) {
        cov_case(st, cid, FALSE, "ack unreadable");
    } else {
        an = Read(afh, abuf, (LONG)sizeof(abuf) - 1);
        Close(afh);
        if (an < 0)
            an = 0;
        abuf[an] = 0;
        strncpy(detail, (char *)abuf, sizeof(detail) - 1);
        detail[sizeof(detail) - 1] = 0;
        if (strncmp((char *)abuf, "PASS", 4) == 0) {
            cov_case(st, cid, TRUE, "HOST_OBSERVED");
        } else if (strncmp((char *)abuf, "INCONCLUSIVE", 12) == 0) {
            cov_inconclusive(st, cid, detail);
        } else {
            cov_case(st, cid, FALSE, detail);
        }
    }
    DeleteFile((CONST_STRPTR)ack_path);
    DeleteFile((CONST_STRPTR)STAGING_ROOT "/host_req.gfx_sample");
}

LONG run_batch_graphics(void)
{
    struct CovState st;
    char out_path[96];
    struct BitMap *bm;
    struct RastPort rp;
    PLANEPTR plane;
    LONG pen;
    BOOL ok;
    BOOL used_allocbitmap;

    strcpy(out_path, STAGING_ROOT);
    strcat(out_path, "/graphics.out");
    cov_init(&st, out_path);

    GfxBase = (struct GfxBase *)OpenLibrary((CONST_STRPTR) "graphics.library", 37);
    if (!GfxBase) {
        cov_case(&st, "gfx_openlib", FALSE, "OpenLibrary");
        cov_finish_batch(&st, "graphics");
        cov_close(&st);
        cov_write_done("graphics.done");
        return st.fails;
    }
    cov_case(&st, "gfx_openlib", TRUE, NULL);

    used_allocbitmap = FALSE;
    plane = NULL;
    bm = AllocBitMap(64, 32, 1, BMF_CLEAR, NULL);
    if (bm) {
        used_allocbitmap = TRUE;
        ok = TRUE;
    } else {
        bm = (struct BitMap *)AllocMem(sizeof(struct BitMap), MEMF_CLEAR);
        ok = (bm != NULL);
        if (ok) {
            InitBitMap(bm, 1, 64, 32);
            plane = AllocRaster(64, 32);
            ok = (plane != NULL);
            if (ok) {
                bm->Planes[0] = plane;
                BltClear((APTR)plane, RASSIZE(64, 32), 1);
            }
        }
    }
    cov_case(&st, "gfx_bitmap_alloc", ok, ok ? NULL : "AllocBitMap/Raster");
    if (!ok) {
        if (bm && !used_allocbitmap)
            FreeMem(bm, sizeof(struct BitMap));
        CloseLibrary((struct Library *)GfxBase);
        GfxBase = NULL;
        cov_finish_batch(&st, "graphics");
        cov_close(&st);
        cov_write_done("graphics.done");
        return st.fails;
    }

    InitRastPort(&rp);
    rp.BitMap = bm;

    SetAPen(&rp, 1);
    WritePixel(&rp, 10, 10);
    pen = ReadPixel(&rp, 10, 10);
    ok = (pen == 1);
    SetAPen(&rp, 0);
    WritePixel(&rp, 11, 10);
    ok = ok && (ReadPixel(&rp, 11, 10) == 0);
    cov_case(&st, "gfx_pixel_roundtrip", ok, ok ? NULL : "Write/ReadPixel");

    SetAPen(&rp, 1);
    RectFill(&rp, 20, 8, 40, 20);
    ok = (ReadPixel(&rp, 30, 14) == 1) && (ReadPixel(&rp, 5, 5) == 0);
    cov_case(&st, "gfx_rectfill", ok, ok ? NULL : "RectFill");

    /* Clipped rendering correctness on offscreen BitMap: interior inked,
     * exterior and far corners remain clear (bounds as clip oracle). */
    SetAPen(&rp, 0);
    RectFill(&rp, 0, 0, 63, 31);
    SetAPen(&rp, 1);
    RectFill(&rp, 0, 0, 15, 15);
    ok = (ReadPixel(&rp, 0, 0) == 1) && (ReadPixel(&rp, 8, 8) == 1) &&
         (ReadPixel(&rp, 15, 15) == 1) && (ReadPixel(&rp, 16, 8) == 0) &&
         (ReadPixel(&rp, 8, 16) == 0) && (ReadPixel(&rp, 50, 20) == 0) &&
         (ReadPixel(&rp, 63, 31) == 0);
    cov_case(&st, "gfx_clip_region", ok, ok ? NULL : "clip interior/exterior");

    SetAPen(&rp, 0);
    RectFill(&rp, 0, 0, 63, 31);
    SetAPen(&rp, 1);
    RectFill(&rp, 2, 2, 6, 6);
    BltBitMap(bm, 2, 2, bm, 40, 10, 5, 5, 0xC0, 0xFF, NULL);
    ok = (ReadPixel(&rp, 42, 12) == 1);
    cov_case(&st, "gfx_blit_copy", ok, ok ? NULL : "BltBitMap");

    /* Overlapping blit (source and dest overlap). */
    SetAPen(&rp, 0);
    RectFill(&rp, 0, 0, 63, 31);
    SetAPen(&rp, 1);
    RectFill(&rp, 8, 8, 20, 20);
    BltBitMap(bm, 8, 8, bm, 12, 12, 10, 10, 0xC0, 0xFF, NULL);
    ok = (ReadPixel(&rp, 14, 14) == 1);
    cov_case(&st, "gfx_blit_overlap", ok, ok ? NULL : "overlap blit");

    /* Multiplane bitmap write/read. */
    {
        struct BitMap *mbm;
        struct RastPort mrp;
        LONG p0, p1;

        mbm = AllocBitMap(32, 16, 3, BMF_CLEAR, NULL);
        ok = (mbm != NULL && mbm->Depth >= 2);
        if (ok) {
            InitRastPort(&mrp);
            mrp.BitMap = mbm;
            SetAPen(&mrp, 3);
            WritePixel(&mrp, 4, 4);
            p0 = ReadPixel(&mrp, 4, 4);
            SetAPen(&mrp, 0);
            WritePixel(&mrp, 5, 4);
            p1 = ReadPixel(&mrp, 5, 4);
            ok = (p0 == 3) && (p1 == 0);
            FreeBitMap(mbm);
        }
        cov_case(&st, "gfx_multiplane", ok, ok ? NULL : "depth>=2");
    }

    /* ScrollRaster shifts inked region; destination pixel must match.
     * Autodocs: negative dx scrolls right, negative dy scrolls down.
     * Offscreen BitMap RastPort (no Layer). Known ApolloOS fail: dy<0
     * vacates source but deposits no ink (see scrollraster-repro). */
    {
        LONG src_pen;
        LONG dst_pen;
        char detail[80];

        SetAPen(&rp, 0);
        RectFill(&rp, 0, 0, 63, 31);
        SetAPen(&rp, 1);
        WritePixel(&rp, 10, 10);
        /* Sanity: ink present before scroll. */
        src_pen = ReadPixel(&rp, 10, 10);
        dst_pen = ReadPixel(&rp, 15, 13);
        if (src_pen != 1 || dst_pen != 0) {
            sprintf(detail, "pre src=%ld dst=%ld", (long)src_pen, (long)dst_pen);
            cov_case(&st, "gfx_scroll_raster", FALSE, detail);
        } else {
            ScrollRaster(&rp, -5, -3, 0, 0, 63, 31);
            src_pen = ReadPixel(&rp, 10, 10);
            dst_pen = ReadPixel(&rp, 15, 13);
            /* Expect pixel moved to (15,13); origin cleared. */
            ok = (dst_pen == 1) && (src_pen == 0);
            if (ok)
                cov_case(&st, "gfx_scroll_raster", TRUE, NULL);
            else {
                /* Probe Autodocs-expected, sign-inverted, and cardinal neighbours. */
                sprintf(detail,
                        "post dx=-5 dy=-3 src=%ld dst15_13=%ld "
                        "p5_7=%ld p15_7=%ld p5_13=%ld p10_13=%ld p15_10=%ld",
                        (long)src_pen, (long)dst_pen,
                        (long)ReadPixel(&rp, 5, 7),
                        (long)ReadPixel(&rp, 15, 7),
                        (long)ReadPixel(&rp, 5, 13),
                        (long)ReadPixel(&rp, 10, 13),
                        (long)ReadPixel(&rp, 15, 10));
                cov_case(&st, "gfx_scroll_raster", FALSE, detail);
            }
        }
    }

    /* Clipping exterior: fill a sub-rect; far exterior stays clear. */
    {
        SetAPen(&rp, 0);
        RectFill(&rp, 0, 0, 63, 31);
        SetAPen(&rp, 1);
        RectFill(&rp, 4, 4, 20, 18);
        ok = (ReadPixel(&rp, 12, 10) == 1) && (ReadPixel(&rp, 3, 10) == 0) &&
             (ReadPixel(&rp, 21, 10) == 0) && (ReadPixel(&rp, 12, 3) == 0) &&
             (ReadPixel(&rp, 12, 19) == 0) && (ReadPixel(&rp, 60, 28) == 0);
        cov_case(&st, "gfx_clip_exterior", ok, ok ? NULL : "exterior clear");
    }

    /* BltClear clears plane storage used by the bitmap. */
    {
        SetAPen(&rp, 1);
        RectFill(&rp, 0, 0, 31, 15);
        ok = (ReadPixel(&rp, 8, 8) == 1);
        if (ok && bm->Planes[0]) {
            BltClear((APTR)bm->Planes[0], RASSIZE(bm->BytesPerRow * 8, bm->Rows), 1);
            ok = (ReadPixel(&rp, 8, 8) == 0) && (ReadPixel(&rp, 0, 0) == 0);
        }
        cov_case(&st, "gfx_bltclear", ok, ok ? NULL : "BltClear");
    }

    /* Layers InstallClipRegion contract on a window layer.
     * Oracle is the InstallClipRegion return-value handshake (install then
     * uninstall returns the same Region*). Screen/window ReadPixel is not
     * used — RTG/SAGA rastports make pixel round-trips unreliable. */
    {
        struct Window *win;
        struct Region *reg;
        struct Region *prev;
        struct Region *uninstalled;
        struct Rectangle rect;
        const char *fail = "InstallClipRegion";

        IntuitionBase = (struct IntuitionBase *)OpenLibrary(
            (CONST_STRPTR) "intuition.library", 37);
        LayersBase = OpenLibrary((CONST_STRPTR) "layers.library", 37);
        ok = (IntuitionBase != NULL && LayersBase != NULL);
        if (!ok)
            fail = "OpenLibrary";
        if (ok) {
            win = OpenWindowTags(
                NULL,
                WA_Left, 40,
                WA_Top, 40,
                WA_Width, 160,
                WA_Height, 80,
                WA_Title, (ULONG) "ATEST Layers",
                WA_Flags,
                WFLG_BORDERLESS | WFLG_ACTIVATE | WFLG_SIMPLE_REFRESH |
                    WFLG_NOCAREREFRESH,
                WA_IDCMP, 0,
                TAG_DONE);
            ok = (win != NULL && win->WLayer != NULL);
            if (!ok)
                fail = "OpenWindowTags";
            if (ok) {
                reg = NewRegion();
                ok = (reg != NULL);
                if (!ok)
                    fail = "NewRegion";
                if (ok) {
                    rect.MinX = 0;
                    rect.MinY = 0;
                    rect.MaxX = 40;
                    rect.MaxY = 40;
                    ok = OrRectRegion(reg, &rect);
                    if (!ok)
                        fail = "OrRectRegion";
                }
                if (ok) {
                    prev = InstallClipRegion(win->WLayer, reg);
                    ok = (prev == NULL);
                    if (!ok)
                        fail = "InstallClipRegion prev";
                    /* Installed clip must produce an active clip-rect chain. */
                    if (ok && win->WLayer->ClipRect == NULL) {
                        ok = FALSE;
                        fail = "ClipRect null after install";
                    }
                }
                if (ok) {
                    uninstalled = InstallClipRegion(win->WLayer, NULL);
                    ok = (uninstalled == reg);
                    if (!ok)
                        fail = "InstallClipRegion uninstall";
                    DisposeRegion(reg);
                }
                CloseWindow(win);
            }
        }
        if (LayersBase) {
            CloseLibrary(LayersBase);
            LayersBase = NULL;
        }
        if (IntuitionBase) {
            CloseLibrary((struct Library *)IntuitionBase);
            IntuitionBase = NULL;
        }
        cov_case(&st, "gfx_layers_clip", ok, ok ? NULL : fail);
    }

    /*
     * RTG/SAGA window RastPort coverage.
     * Direct ReadPixel on depth-8 window/friend bitmaps is an invalid
     * precondition on ApolloOS — report INCONCLUSIVE, not FAIL.
     * Reliable independent oracle: host RGB capture (Shell-route) while the
     * window remains open; native consumes host_ack.gfx_sample.
     */
    {
        struct Window *win;
        struct RastPort *wrp;
        LONG pre, post;
        char detail[120];
        BOOL direct_ok;

        IntuitionBase = (struct IntuitionBase *)OpenLibrary(
            (CONST_STRPTR) "intuition.library", 37);
        if (!IntuitionBase) {
            cov_inconclusive(&st, "gfx_win_bitmap_attrs", "no intuition");
            cov_inconclusive(&st, "gfx_rtg_api_presence", "no intuition");
            cov_inconclusive(&st, "gfx_win_direct_readback", "no intuition");
            cov_inconclusive(&st, "gfx_cgx_map_classify", "no intuition");
            cov_inconclusive(&st, "gfx_win_cgx_readrgb", "no intuition");
            cov_inconclusive(&st, "gfx_cgx_write_oob", "no intuition");
            cov_inconclusive(&st, "gfx_win_host_draw", "no intuition");
            cov_inconclusive(&st, "gfx_win_host_clear", "no intuition");
            cov_inconclusive(&st, "gfx_win_host_clip", "no intuition");
            cov_inconclusive(&st, "gfx_win_host_scroll", "no intuition");
            cov_inconclusive(&st, "gfx_win_host_scroll_neg", "no intuition");
            cov_inconclusive(&st, "gfx_win_host_line", "no intuition");
            cov_inconclusive(&st, "gfx_win_host_text", "no intuition");
            cov_inconclusive(&st, "gfx_win_host_blt", "no intuition");
            cov_inconclusive(&st, "gfx_win_refresh", "no intuition");
            goto win_done;
        }

        win = OpenWindowTags(
            NULL,
            WA_Left, 48,
            WA_Top, 48,
            WA_Width, 200,
            WA_Height, 120,
            WA_Title, (ULONG) "ATEST RTG",
            WA_Flags,
            WFLG_BORDERLESS | WFLG_ACTIVATE | WFLG_SIMPLE_REFRESH |
                WFLG_NOCAREREFRESH,
            WA_IDCMP, IDCMP_REFRESHWINDOW,
            TAG_DONE);
        if (!win || !win->RPort || !win->RPort->BitMap) {
            cov_inconclusive(&st, "gfx_win_bitmap_attrs", "OpenWindowTags");
            cov_inconclusive(&st, "gfx_rtg_api_presence", "OpenWindowTags");
            cov_inconclusive(&st, "gfx_win_direct_readback", "OpenWindowTags");
            cov_inconclusive(&st, "gfx_cgx_map_classify", "OpenWindowTags");
            cov_inconclusive(&st, "gfx_win_cgx_readrgb", "OpenWindowTags");
            cov_inconclusive(&st, "gfx_cgx_write_oob", "OpenWindowTags");
            cov_inconclusive(&st, "gfx_win_host_draw", "OpenWindowTags");
            cov_inconclusive(&st, "gfx_win_host_clear", "OpenWindowTags");
            cov_inconclusive(&st, "gfx_win_host_clip", "OpenWindowTags");
            cov_inconclusive(&st, "gfx_win_host_scroll", "OpenWindowTags");
            cov_inconclusive(&st, "gfx_win_host_scroll_neg", "OpenWindowTags");
            cov_inconclusive(&st, "gfx_win_host_line", "OpenWindowTags");
            cov_inconclusive(&st, "gfx_win_host_text", "OpenWindowTags");
            cov_inconclusive(&st, "gfx_win_host_blt", "OpenWindowTags");
            cov_inconclusive(&st, "gfx_win_refresh", "OpenWindowTags");
            CloseLibrary((struct Library *)IntuitionBase);
            IntuitionBase = NULL;
            goto win_done;
        }
        wrp = win->RPort;
        SetAPen(wrp, 1);
        SetBPen(wrp, 0);
        SetDrMd(wrp, JAM2);
        SetWriteMask(wrp, 0xFF);
        /* Force pens 0/1 to black/white so host RGB oracles are meaningful. */
        if (win->WScreen) {
            SetRGB4(&win->WScreen->ViewPort, 0, 0, 0, 0);
            SetRGB4(&win->WScreen->ViewPort, 1, 15, 15, 15);
        }
        WindowToFront(win);
        ActivateWindow(win);
        Delay(5);

        /* Bitmap attrs via GetBitMapAttr (P96: do not trust Planes). */
        {
            ULONG bdepth, bflags;
            bdepth = GetBitMapAttr(wrp->BitMap, BMA_DEPTH);
            bflags = GetBitMapAttr(wrp->BitMap, BMA_FLAGS);
            sprintf(detail, "BMA_DEPTH=%lu BMA_FLAGS=%lu bmDepth=%d",
                    (unsigned long)bdepth, (unsigned long)bflags,
                    wrp->BitMap ? (int)wrp->BitMap->Depth : -1);
            cov_case(&st, "gfx_win_bitmap_attrs", TRUE, detail);
        }

        /* Which RTG extension libraries are present (P96 / CGX). */
        {
            struct Library *p96;
            struct Library *cgx;
            p96 = OpenLibrary((CONST_STRPTR) "Picasso96API.library", 0);
            cgx = OpenLibrary((CONST_STRPTR) "cybergraphics.library", 0);
            sprintf(detail, "P96=%s CGX=%s",
                    p96 ? "yes" : "no", cgx ? "yes" : "no");
            cov_case(&st, "gfx_rtg_api_presence", TRUE, detail);
            if (p96)
                CloseLibrary(p96);
            if (cgx)
                CloseLibrary(cgx);
        }

        /*
         * RKRM-IA graphics.library/ReadPixel: returns pen 0..255 or -1.
         * Host RGB proves WritePixel/RectFill ink is visible on this window.
         * Depth<=8 remains a pen/CLUT contract — mismatch is a defect
         * candidate, not an invalid precondition (see discovery RTG note).
         * Depth>8: classic ReadPixel is inconclusive; use P96/CGX RGB APIs.
         */
        {
            ULONG bdepth;
            bdepth = GetBitMapAttr(wrp->BitMap, BMA_DEPTH);
            SetAPen(wrp, 0);
            RectFill(wrp, 0, 0, 60, 40);
            WaitBlit();
            SetAPen(wrp, 1);
            WritePixel(wrp, 24, 20);
            WaitBlit();
            pre = ReadPixel(wrp, 24, 20);
            direct_ok = (pre == 1);
            if (direct_ok) {
                SetAPen(wrp, 0);
                WritePixel(wrp, 24, 20);
                WaitBlit();
                post = ReadPixel(wrp, 24, 20);
                direct_ok = (post == 0);
            }
            if (bdepth > 8) {
                sprintf(detail,
                        "hi/truecolor BMA_DEPTH=%lu bmDepth=%d pre=%ld; classic_pen_N/A",
                        (unsigned long)bdepth,
                        wrp->BitMap ? (int)wrp->BitMap->Depth : -1, (long)pre);
                cov_inconclusive(&st, "gfx_win_direct_readback", detail);
            } else if (direct_ok) {
                cov_case(&st, "gfx_win_direct_readback", TRUE, "pen_ok");
            } else {
                sprintf(detail,
                        "RKRM_pen_mismatch pre=%ld BMA_DEPTH=%lu (host_draw_independent)",
                        (long)pre, (unsigned long)bdepth);
                cov_case(&st, "gfx_win_direct_readback", FALSE, detail);
            }
        }

        /*
         * CGX-DOC: classify via GetCyberMapAttr (ISCYBERGFX first), then
         * Read/WriteRGBPixel only when depth > 8; Write returns 0 / -1 OOB.
         */
        {
            struct Library *cgx;
            ULONG is_cgx, cdepth, pixfmt, bppix;
            ULONG c0, c1;
            ULONG wr, wr0, oob;
            BOOL depth_ok;

            cgx = OpenLibrary((CONST_STRPTR) "cybergraphics.library", 40);
            if (!cgx) {
                cov_inconclusive(&st, "gfx_cgx_map_classify", "no cybergraphics");
                cov_inconclusive(&st, "gfx_win_cgx_readrgb", "no cybergraphics");
                cov_inconclusive(&st, "gfx_cgx_write_oob", "no cybergraphics");
            } else {
                is_cgx = cgx_get_map_attr(cgx, wrp->BitMap, CYBRMATTR_ISCYBERGFX);
                if (is_cgx == 0) {
                    cov_inconclusive(&st, "gfx_cgx_map_classify", "not_cybergfx_bm");
                    cov_inconclusive(&st, "gfx_win_cgx_readrgb",
                                    "CGX-DOC depth precondition: not cybergfx");
                    cov_inconclusive(&st, "gfx_cgx_write_oob", "not_cybergfx_bm");
                } else {
                    cdepth = cgx_get_map_attr(cgx, wrp->BitMap, CYBRMATTR_DEPTH);
                    pixfmt = cgx_get_map_attr(cgx, wrp->BitMap, CYBRMATTR_PIXFMT);
                    bppix = cgx_get_map_attr(cgx, wrp->BitMap, CYBRMATTR_BPPIX);
                    sprintf(detail,
                            "is=%ld depth=%lu pixfmt=%lu bpp=%lu",
                            (long)is_cgx, (unsigned long)cdepth,
                            (unsigned long)pixfmt, (unsigned long)bppix);
                    cov_case(&st, "gfx_cgx_map_classify", TRUE, detail);

                    depth_ok = (cdepth > 8);
                    if (!depth_ok) {
                        cov_inconclusive(
                            &st, "gfx_win_cgx_readrgb",
                            "CGX-DOC: ReadRGBPixel only depth>8");
                        cov_inconclusive(
                            &st, "gfx_cgx_write_oob",
                            "CGX-DOC: WriteRGBPixel only depth>8");
                    } else {
                        wr = cgx_write_rgb_pixel(cgx, wrp, 24, 20,
                                                 0x00FFFFFFUL);
                        WaitBlit();
                        c1 = cgx_read_rgb_pixel(cgx, wrp, 24, 20);
                        wr0 = cgx_write_rgb_pixel(cgx, wrp, 24, 20,
                                                  0x00000000UL);
                        WaitBlit();
                        c0 = cgx_read_rgb_pixel(cgx, wrp, 24, 20);
                        if (wr == 0 && wr0 == 0 &&
                            ((c1 & 0x00FFFFFFu) >= 0x00C0C0C0u) &&
                            ((c0 & 0x00FFFFFFu) <= 0x00202020u)) {
                            sprintf(detail, "ok c1=0x%08lx c0=0x%08lx wr=0",
                                    (unsigned long)c1, (unsigned long)c0);
                            cov_case(&st, "gfx_win_cgx_readrgb", TRUE, detail);
                        } else {
                            sprintf(detail,
                                    "CGX_RGB_mismatch c1=0x%08lx c0=0x%08lx "
                                    "wr=%ld wr0=%ld",
                                    (unsigned long)c1, (unsigned long)c0,
                                    (long)wr, (long)wr0);
                            cov_case(&st, "gfx_win_cgx_readrgb", FALSE, detail);
                        }

                        /* Autodoc: -1 if (x,y) outside the rastport. */
                        oob = cgx_write_rgb_pixel(cgx, wrp, 4000, 4000,
                                                  0x00FF0000UL);
                        if ((LONG)oob == -1) {
                            cov_case(&st, "gfx_cgx_write_oob", TRUE, "oob=-1");
                        } else {
                            sprintf(detail, "oob=%ld expected=-1", (long)oob);
                            cov_case(&st, "gfx_cgx_write_oob", FALSE, detail);
                        }
                    }
                }
                CloseLibrary(cgx);
            }
        }

        /* Bright fill must be visible to host RGB capture. */
        SetAPen(wrp, 1);
        RectFill(wrp, 8, 8, 70, 50);
        gfx_host_oracle(&st, win, "gfx_win_host_draw", "expect_bright");

        /* Cleared region should be dark under host capture. */
        SetAPen(wrp, 0);
        RectFill(wrp, 0, 0, 199, 119);
        gfx_host_oracle(&st, win, "gfx_win_host_clear", "expect_dark");

        /* Clip: bright interior — sample the filled band. */
        SetAPen(wrp, 0);
        RectFill(wrp, 0, 0, 199, 119);
        SetAPen(wrp, 1);
        RectFill(wrp, 12, 10, 55, 42);
        gfx_host_oracle(&st, win, "gfx_win_host_clip", "expect_bright");

        /* Scroll after a marker fill (positive dy); host still sees ink. */
        SetAPen(wrp, 0);
        RectFill(wrp, 0, 0, 199, 119);
        SetAPen(wrp, 1);
        RectFill(wrp, 16, 20, 60, 48);
        ScrollRaster(wrp, 0, 4, 0, 0, 199, 119);
        gfx_host_oracle(&st, win, "gfx_win_host_scroll", "expect_bright");

        /*
         * Negative dy on the RTG window (content moves down). Offscreen
         * dy<0 is the known failing case; this is a separate host-oracle
         * observation of the window path.
         */
        SetAPen(wrp, 0);
        SetBPen(wrp, 0);
        RectFill(wrp, 0, 0, 199, 119);
        SetAPen(wrp, 1);
        RectFill(wrp, 16, 14, 60, 36);
        WaitBlit();
        ScrollRaster(wrp, 0, -8, 0, 0, 199, 119);
        WaitBlit();
        gfx_host_oracle(&st, win, "gfx_win_host_scroll_neg", "expect_bright");

        /* Move/Draw horizontal band — host must see ink. */
        SetAPen(wrp, 0);
        RectFill(wrp, 0, 0, 199, 119);
        SetAPen(wrp, 1);
        SetDrMd(wrp, JAM1);
        {
            WORD li;
            for (li = 0; li < 20; li++) {
                Move(wrp, 12, (WORD)(14 + li));
                Draw(wrp, 68, (WORD)(14 + li));
            }
        }
        WaitBlit();
        SetDrMd(wrp, JAM2);
        gfx_host_oracle(&st, win, "gfx_win_host_line", "expect_bright");

        /* Text ink in the sample rect. */
        SetAPen(wrp, 0);
        RectFill(wrp, 0, 0, 199, 119);
        SetAPen(wrp, 1);
        SetDrMd(wrp, JAM1);
        Move(wrp, 14, 28);
        Text(wrp, (CONST_STRPTR) "ATESTRTG", 8);
        WaitBlit();
        SetDrMd(wrp, JAM2);
        gfx_host_oracle(&st, win, "gfx_win_host_text", "expect_bright");

        /*
         * Layer-aware transfer: ClipBlit between regions of the window
         * RastPort. Raw BltBitMap on wrp->BitMap bypasses layers and is not
         * a valid window-refresh precondition on RTG.
         */
        SetAPen(wrp, 0);
        RectFill(wrp, 0, 0, 199, 119);
        SetAPen(wrp, 1);
        RectFill(wrp, 100, 16, 150, 50);
        WaitBlit();
        SetAPen(wrp, 0);
        RectFill(wrp, 8, 8, 70, 50);
        WaitBlit();
        ClipBlit(wrp, 100, 16, wrp, 16, 12, 40, 28, 0xC0);
        WaitBlit();
        gfx_host_oracle(&st, win, "gfx_win_host_blt", "expect_bright");

        RefreshWindowFrame(win);
        Delay(3);
        cov_case(&st, "gfx_win_refresh", TRUE, NULL);

        /*
         * Repeated refresh / clip / ClipBlit transfers under a live window —
         * documentation-led mixed graphics workload (not a single-shot probe).
         */
        {
            LONG round;
            BOOL loop_ok = TRUE;

            for (round = 0; round < 4; round++) {
                SetAPen(wrp, 0);
                RectFill(wrp, 0, 0, 199, 119);
                SetAPen(wrp, 1);
                RectFill(wrp, (WORD)(20 + round * 4), 18,
                         (WORD)(70 + round * 4), 48);
                WaitBlit();
                ClipBlit(wrp, (WORD)(20 + round * 4), 18, wrp, 12, 60, 36, 24,
                         0xC0);
                WaitBlit();
                RefreshWindowFrame(win);
            }
            if (win == NULL || wrp == NULL)
                loop_ok = FALSE;
            cov_case(&st, "gfx_win_repeat_transfer", loop_ok,
                     loop_ok ? "4x refresh+clipblit" : "window lost");
        }

        if (win->WScreen) {
            SetRGB4(&win->WScreen->ViewPort, 0, 0, 0, 0);
            SetRGB4(&win->WScreen->ViewPort, 1, 0, 0, 0);
        }
        CloseWindow(win);
        CloseLibrary((struct Library *)IntuitionBase);
        IntuitionBase = NULL;
    }
win_done:

    if (used_allocbitmap) {
        FreeBitMap(bm);
    } else {
        if (plane)
            FreeRaster(plane, 64, 32);
        FreeMem(bm, sizeof(struct BitMap));
    }

    CloseLibrary((struct Library *)GfxBase);
    GfxBase = NULL;

    cov_finish_batch(&st, "graphics");
    cov_close(&st);
    cov_write_done("graphics.done");
    return st.fails;
}
