// Stands in for Steam and asks gamescope for sizes of the X servers, as Steam does. Run it like focus.c.
// Build: gcc -o size size.c -lX11
#include <X11/Xlib.h>
#include <X11/Xatom.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
static void size(const char *when) {   // a new connection each time, the old one keeps the old size
    const char *n[] = { getenv("DISPLAY"), getenv("STEAM_GAME_DISPLAY_0") };
    printf("SIZE %-28s", when);
    for (int i = 0; i < 2; i++) { Display *d = XOpenDisplay(n[i]); printf("  %s %dx%d", i ? "games" : "Steam", DisplayWidth(d, 0), DisplayHeight(d, 0)); XCloseDisplay(d); }
}
int main(void) {
    Display *d = XOpenDisplay(NULL); Window r = DefaultRootWindow(d); long app = 769, one = 1;
    Window w = XCreateSimpleWindow(d, r, 0, 0, 1200, 540, 0, 0, 0x336699);
    XChangeProperty(d, w, XInternAtom(d, "STEAM_GAME", 0), XA_CARDINAL, 32, PropModeReplace, (unsigned char *)&app, 1);
    XChangeProperty(d, w, XInternAtom(d, "STEAM_BIGPICTURE", 0), XA_CARDINAL, 32, PropModeReplace, (unsigned char *)&one, 1);
    XMapWindow(d, w); XFlush(d); sleep(2); size("at the start"); puts("");
    long ask[][4] = { { 1, 2400, 1080, 0 }, { 1, 800, 360, 0 }, { 1, 1280, 720, 0 }, { 0, 2400, 1080, 0 }, { 1, 4800, 2160, 1 } };
    Atom a = XInternAtom(d, "GAMESCOPE_XWAYLAND_MODE_CONTROL", 0);
    for (int i = 0; i < 5; i++) {
        XChangeProperty(d, r, a, XA_CARDINAL, 32, PropModeReplace, (unsigned char *)ask[i], 4); XFlush(d); usleep(900000);
        char t[60]; snprintf(t, sizeof t, "%s asked for %ldx%ld", ask[i][0] ? "games" : "Steam", ask[i][1], ask[i][2]); size(t);
        Atom ty; int f; unsigned long n, b; unsigned char *p = NULL;   // gamescope removes the request when it is done, Steam waits for that
        XGetWindowProperty(d, r, a, 0, 4, 0, AnyPropertyType, &ty, &f, &n, &b, &p); printf("  request %s\n", ty == None ? "done" : "STILL OPEN"); if (p) XFree(p);
    }
    return 0;
}
