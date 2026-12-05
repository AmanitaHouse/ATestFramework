/* graphics.library behavioural batch — bitmaps, clip, draw correctness. */
#include "common.h"

#include <graphics/gfx.h>
#include <graphics/gfxbase.h>
#include <graphics/rastport.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <proto/graphics.h>
#include <string.h>

struct GfxBase *GfxBase;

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

    SetAPen(&rp, 0);
    RectFill(&rp, 0, 0, 63, 31);
    SetAPen(&rp, 1);
    RectFill(&rp, 0, 0, 15, 15);
    ok = (ReadPixel(&rp, 8, 8) == 1) && (ReadPixel(&rp, 50, 20) == 0);
    cov_case(&st, "gfx_clip_region", ok, ok ? NULL : "clip fill");

    SetAPen(&rp, 0);
    RectFill(&rp, 0, 0, 63, 31);
    SetAPen(&rp, 1);
    RectFill(&rp, 2, 2, 6, 6);
    BltBitMap(bm, 2, 2, bm, 40, 10, 5, 5, 0xC0, 0xFF, NULL);
    ok = (ReadPixel(&rp, 42, 12) == 1);
    cov_case(&st, "gfx_blit_copy", ok, ok ? NULL : "BltBitMap");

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
