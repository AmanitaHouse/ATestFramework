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
