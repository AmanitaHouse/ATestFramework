/*
 * Minimal ScrollRaster behavioural reproducer.
 *
 * Oracle (graphics.library Autodocs):
 *   Positive dx scrolls content left  (pixel at x moves to x-dx).
 *   Positive dy scrolls content up    (pixel at y moves to y-dy).
 *   Vacated area is filled with BPen.
 *   Pixels outside the scroll rectangle are unchanged.
 *
 * Explicitly initialises BitMap/RastPort, APen/BPen, DrMd, WriteMask.
 * WaitBlit before every inspection. Checks ReadPixel and planar bits
 * (depth-1 offscreen). Window path reports ReadPixel (and planar when
 * BitMap->Depth==1 and Planes[0] is readable).
 */
#include <graphics/gfx.h>
#include <graphics/gfxbase.h>
#include <graphics/rastport.h>
#include <intuition/intuition.h>
#include <proto/dos.h>
#include <proto/exec.h>
#include <proto/graphics.h>
#include <proto/intuition.h>
#include <stdio.h>
#include <string.h>

#define W 64
#define H 32
#define SX 20
#define SY 16
/* Scroll rectangle contains the marker; exterior sentinel is outside it. */
#define RX0 0
#define RY0 0
#define RX1 39
#define RY1 23
#define EX 50
#define EY 28
#define OUT_PATH "RAM:atest-scroll/report.txt"

struct GfxBase *GfxBase;
struct IntuitionBase *IntuitionBase;

struct CovOut {
    BPTR fh;
    LONG fails;
    LONG cases;
};

static void out_line(struct CovOut *o, const char *s)
{
    if (o->fh)
        FPrintf(o->fh, (CONST_STRPTR) "%s\n", (LONG)s);
}

static int plane_bit(PLANEPTR plane, WORD bpr, WORD x, WORD y)
{
    UBYTE *row;

    if (!plane || x < 0 || y < 0 || x >= W || y >= H)
        return -1;
    row = (UBYTE *)plane + (ULONG)y * (ULONG)bpr;
    return (row[x >> 3] & (UBYTE)(0x80 >> (x & 7))) ? 1 : 0;
}

static void setup_rp(struct RastPort *rp, struct BitMap *bm)
{
    InitRastPort(rp);
    rp->BitMap = bm;
    SetAPen(rp, 1);
    SetBPen(rp, 0);
    SetDrMd(rp, JAM2);
    SetWriteMask(rp, 0xFF);
    SetOutlinePen(rp, 1);
}

static BOOL make_offscreen(struct BitMap **out_bm, PLANEPTR *out_plane,
                           BOOL *used_alloc)
{
    struct BitMap *bm;
    PLANEPTR plane;

    *used_alloc = FALSE;
    *out_plane = NULL;
    bm = AllocBitMap(W, H, 1, BMF_CLEAR, NULL);
    if (bm) {
        *used_alloc = TRUE;
        *out_bm = bm;
        *out_plane = bm->Planes[0];
        return TRUE;
    }
    bm = (struct BitMap *)AllocMem(sizeof(struct BitMap), MEMF_CLEAR);
    if (!bm)
        return FALSE;
    InitBitMap(bm, 1, W, H);
    plane = AllocRaster(W, H);
    if (!plane) {
        FreeMem(bm, sizeof(struct BitMap));
        return FALSE;
    }
    bm->Planes[0] = plane;
    BltClear((APTR)plane, RASSIZE(W, H), 1);
    WaitBlit();
    *out_bm = bm;
    *out_plane = plane;
    return TRUE;
}

static void free_offscreen(struct BitMap *bm, PLANEPTR plane, BOOL used_alloc)
{
    if (!bm)
        return;
    if (used_alloc) {
        FreeBitMap(bm);
    } else {
        if (plane)
            FreeRaster(plane, W, H);
        FreeMem(bm, sizeof(struct BitMap));
    }
}

/*
 * Place ink at (SX,SY) inside scroll rect and at (EX,EY) outside it,
 * scroll (dx,dy), then verify displace / vacate / exterior.
 */
static void run_scroll_case(struct CovOut *o, const char *label,
                            struct RastPort *rp, PLANEPTR plane, WORD bpr,
                            WORD dx, WORD dy, BOOL check_plane)
{
    WORD dst_x = (WORD)(SX - dx);
    WORD dst_y = (WORD)(SY - dy);
    LONG pre_src_rp, post_src_rp, post_dst_rp, post_ext_rp;
    int pre_src_pl = -1, post_src_pl = -1, post_dst_pl = -1, post_ext_pl = -1;
    BOOL displace_ok, vacate_ok, exterior_ok, ok;
    BOOL dest_in_rect;
    char line[180];

    SetAPen(rp, 0);
    SetBPen(rp, 0);
    SetDrMd(rp, JAM2);
    SetWriteMask(rp, 0xFF);
    RectFill(rp, 0, 0, W - 1, H - 1);
    WaitBlit();
    SetAPen(rp, 1);
    WritePixel(rp, SX, SY);
    WritePixel(rp, EX, EY);
    WaitBlit();

    pre_src_rp = ReadPixel(rp, SX, SY);
    if (check_plane && plane)
        pre_src_pl = plane_bit(plane, bpr, SX, SY);

    ScrollRaster(rp, dx, dy, RX0, RY0, RX1, RY1);
    WaitBlit();

    post_src_rp = ReadPixel(rp, SX, SY);
    post_dst_rp = ReadPixel(rp, dst_x, dst_y);
    post_ext_rp = ReadPixel(rp, EX, EY);
    if (check_plane && plane) {
        post_src_pl = plane_bit(plane, bpr, SX, SY);
        post_dst_pl = plane_bit(plane, bpr, dst_x, dst_y);
        post_ext_pl = plane_bit(plane, bpr, EX, EY);
    }

    dest_in_rect = (dst_x >= RX0 && dst_x <= RX1 && dst_y >= RY0 && dst_y <= RY1);
    displace_ok = dest_in_rect && (post_dst_rp == 1);
    vacate_ok = (post_src_rp == 0);
    exterior_ok = (post_ext_rp == 1);
    if (check_plane && plane) {
        displace_ok = displace_ok && (post_dst_pl == 1);
        vacate_ok = vacate_ok && (post_src_pl == 0);
        exterior_ok = exterior_ok && (post_ext_pl == 1);
    }
    ok = (pre_src_rp == 1) && displace_ok && vacate_ok && exterior_ok;
    if (check_plane && plane)
        ok = ok && (pre_src_pl == 1);

    o->cases++;
    if (!ok)
        o->fails++;

    sprintf(line, "CASE %s dx=%d dy=%d dest=(%d,%d)", label, (int)dx, (int)dy,
            (int)dst_x, (int)dst_y);
    out_line(o, line);
    sprintf(line, "  pre_src_rp=%ld pre_src_pl=%d", (long)pre_src_rp, pre_src_pl);
    out_line(o, line);
    sprintf(line,
            "  post_src_rp=%ld post_dst_rp=%ld post_ext_rp=%ld",
            (long)post_src_rp, (long)post_dst_rp, (long)post_ext_rp);
    out_line(o, line);
    sprintf(line,
            "  post_src_pl=%d post_dst_pl=%d post_ext_pl=%d",
            post_src_pl, post_dst_pl, post_ext_pl);
    out_line(o, line);
    sprintf(line, "  displace=%d vacate=%d exterior=%d",
            (int)displace_ok, (int)vacate_ok, (int)exterior_ok);
    out_line(o, line);
    sprintf(line, "  VERDICT=%s", ok ? "PASS" : "FAIL");
    out_line(o, line);
}

static void run_offscreen(struct CovOut *o)
{
    struct BitMap *bm = NULL;
    PLANEPTR plane = NULL;
    BOOL used_alloc = FALSE;
    struct RastPort rp;
    WORD bpr;
    char info[80];

    out_line(o, "GROUP offscreen");
    if (!make_offscreen(&bm, &plane, &used_alloc)) {
        out_line(o, "CASE offscreen SETUP FAIL");
        o->cases++;
        o->fails++;
        return;
    }
    setup_rp(&rp, bm);
    bpr = bm->BytesPerRow;
    sprintf(info, "  bitmap bpr=%d depth=%d allocbitmap=%d",
            (int)bpr, (int)bm->Depth, (int)used_alloc);
    out_line(o, info);

    run_scroll_case(o, "offscreen", &rp, plane, bpr, 5, 0, TRUE);
    run_scroll_case(o, "offscreen", &rp, plane, bpr, -5, 0, TRUE);
    run_scroll_case(o, "offscreen", &rp, plane, bpr, 0, 3, TRUE);
    run_scroll_case(o, "offscreen", &rp, plane, bpr, 0, -3, TRUE);
    run_scroll_case(o, "offscreen", &rp, plane, bpr, -5, -3, TRUE);
    run_scroll_case(o, "offscreen", &rp, plane, bpr, 5, 3, TRUE);

    free_offscreen(bm, plane, used_alloc);
}

static void run_window(struct CovOut *o)
{
    struct Window *win;
    struct RastPort *rp;
    PLANEPTR plane = NULL;
    WORD bpr = 0;
    BOOL check_plane = FALSE;
    char info[96];

    out_line(o, "GROUP window");
    IntuitionBase = (struct IntuitionBase *)OpenLibrary(
        (CONST_STRPTR) "intuition.library", 37);
    if (!IntuitionBase) {
        out_line(o, "CASE window SETUP FAIL OpenLibrary");
        o->cases++;
        o->fails++;
        return;
    }
    win = OpenWindowTags(
        NULL,
        WA_Left, 40,
        WA_Top, 40,
        WA_Width, W + 16,
        WA_Height, H + 16,
        WA_Title, (ULONG) "ATEST Scroll",
        WA_Flags,
        WFLG_BORDERLESS | WFLG_ACTIVATE | WFLG_SIMPLE_REFRESH |
            WFLG_NOCAREREFRESH,
        WA_IDCMP, 0,
        TAG_DONE);
    if (!win || !win->RPort) {
        out_line(o, "CASE window SETUP FAIL OpenWindowTags");
        o->cases++;
        o->fails++;
        CloseLibrary((struct Library *)IntuitionBase);
        IntuitionBase = NULL;
        return;
    }
    rp = win->RPort;
    SetAPen(rp, 1);
    SetBPen(rp, 0);
    SetDrMd(rp, JAM2);
    SetWriteMask(rp, 0xFF);

    if (rp->BitMap && rp->BitMap->Depth == 1 && rp->BitMap->Planes[0]) {
        plane = rp->BitMap->Planes[0];
        bpr = rp->BitMap->BytesPerRow;
        check_plane = TRUE;
    }
    sprintf(info, "  window bm_depth=%d plane_check=%d bpr=%d",
            rp->BitMap ? (int)rp->BitMap->Depth : -1, (int)check_plane,
            (int)bpr);
    out_line(o, info);
    out_line(o,
             "  note: window ReadPixel may be RTG-unreliable; plane_check "
             "only if Depth==1");

    run_scroll_case(o, "window", rp, plane, bpr, 5, 0, check_plane);
    run_scroll_case(o, "window", rp, plane, bpr, -5, 0, check_plane);
    run_scroll_case(o, "window", rp, plane, bpr, 0, 3, check_plane);
    run_scroll_case(o, "window", rp, plane, bpr, 0, -3, check_plane);
    run_scroll_case(o, "window", rp, plane, bpr, -5, -3, check_plane);
    run_scroll_case(o, "window", rp, plane, bpr, 5, 3, check_plane);

    CloseWindow(win);
    CloseLibrary((struct Library *)IntuitionBase);
    IntuitionBase = NULL;
}

int main(void)
{
    struct CovOut o;
    BPTR lock;
    char summary[80];

    memset(&o, 0, sizeof(o));
    GfxBase = (struct GfxBase *)OpenLibrary((CONST_STRPTR) "graphics.library", 37);
    if (!GfxBase)
        return RETURN_FAIL;

    lock = Lock((CONST_STRPTR) "RAM:atest-scroll", SHARED_LOCK);
    if (lock) {
        UnLock(lock);
    } else {
        lock = CreateDir((CONST_STRPTR) "RAM:atest-scroll");
        if (lock)
            UnLock(lock);
    }
    DeleteFile((CONST_STRPTR)OUT_PATH);
    o.fh = Open((CONST_STRPTR)OUT_PATH, MODE_NEWFILE);
    if (!o.fh) {
        CloseLibrary((struct Library *)GfxBase);
        return RETURN_FAIL;
    }

    out_line(&o, "SCROLL_REPRO v1");
    out_line(&o, "oracle=Autodocs ScrollRaster; +dx left +dy up; vacate=BPen");
    out_line(&o, "marker=(20,16) exterior=(50,28) rect=0,0,39,23");

    run_offscreen(&o);
    run_window(&o);

    sprintf(summary, "SUMMARY cases=%ld fails=%ld %s", (long)o.cases,
            (long)o.fails, o.fails ? "ATEST_SCROLL_FAIL" : "ATEST_SCROLL_PASS");
    out_line(&o, summary);
    Close(o.fh);

    CloseLibrary((struct Library *)GfxBase);
    GfxBase = NULL;
    return o.fails ? RETURN_ERROR : RETURN_OK;
}
