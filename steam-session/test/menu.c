// Stands in for Steam and a game: does Steam's menu get the controls when it opens over a game? Steam decides by GAMESCOPE_FOCUSED_APP
// whether the controller works in the menu (769) or in the game. Run it like focus.c.
// Build: gcc -o menu menu.c -lX11   The result is in the log of the session.
#include <X11/Xlib.h>
#include <X11/Xatom.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
static Display *a, *b; static Window W;
static void prop(Display *d, Window w, const char *n, long *v, int c) { XChangeProperty(d, w, XInternAtom(d, n, 0), XA_CARDINAL, 32, PropModeReplace, (unsigned char *)v, c); XFlush(d); }
static void set(const char *n, long v) { prop(a, W, n, &v, 1); }
static long root(const char *n) { Atom t; int f; unsigned long c, r; unsigned char *p = 0; long v = -1; XSync(a, 0); if (!XGetWindowProperty(a, DefaultRootWindow(a), XInternAtom(a, n, 0), 0, 1, 0, XA_CARDINAL, &t, &f, &c, &r, &p) && p) { if (c) v = *(long *)p; XFree(p); } return v; }
static Window win(Display *d, const char *n, long app) { XWindowAttributes r; XGetWindowAttributes(d, DefaultRootWindow(d), &r); Window w = XCreateSimpleWindow(d, DefaultRootWindow(d), 0, 0, r.width, r.height, 0, 0, 0x336699); XStoreName(d, w, n); prop(d, w, "STEAM_GAME", &app, 1); XMapWindow(d, w); XFlush(d); printf("MENU %s window %dx%d\n", n, r.width, r.height); return w; }
static int check(const char *what, long want, Window G) { // draw for 1.5 s, then look
    for (int i = 0; i < 50; i++) { XClearWindow(a, W); XFillRectangle(a, W, DefaultGC(a, 0), i * 9, 50, 99, 99); XClearWindow(b, G); XFillRectangle(b, G, DefaultGC(b, 0), i * 9, 250, 99, 99); XFlush(a); XFlush(b); usleep(30000); }
    long app = root("GAMESCOPE_FOCUSED_APP"), gfx = root("GAMESCOPE_FOCUSED_APP_GFX");
    printf("MENU %-22s controls: %ld  picture: %ld  %s\n", what, app, gfx, app == want && gfx == 35140 ? "ok" : "WRONG"); fflush(stdout); return app != want; }
int main(void) {
    char *g = getenv("STEAM_GAME_DISPLAY_0"), *s = getenv("DISPLAY"); a = XOpenDisplay(s); b = XOpenDisplay(g ? g : s); if (!a || !b) return puts("MENU no display"), 1;
    long one = 1, play[] = {413091, 35140, 769}; W = win(a, "Steam", 769); prop(a, W, "STEAM_BIGPICTURE", &one, 1); sleep(1);
    Window G = win(b, "game", 35140); prop(a, DefaultRootWindow(a), "GAMESCOPECTRL_BASELAYER_APPID", play, 3);
    int bad = check("game", 35140, G);
    for (int i = 0; i < 3; i++) { set("STEAM_OVERLAY", 1); set("STEAM_INPUT_FOCUS", 1); bad += check("menu open", 769, G); set("STEAM_INPUT_FOCUS", 0); set("STEAM_OVERLAY", 0); bad += check("menu closed", 35140, G); }
    set("STEAM_NOTIFICATION", 1); bad += check("notification", 35140, G);
    printf("MENU %s\n", bad ? "FAILED" : "all ok"); return 0; }
