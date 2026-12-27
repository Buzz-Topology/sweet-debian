// Stands in for Steam and a game: does the game lose the focus when Steam's menu opens? Run it as Steam in a hidden session:
// SWEET_GAMING_TEST=1 AUTOROTATE=no OUTPUT=HEADLESS-1 WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 STEAM_COMMAND=/path/to/focus session
// Build: gcc -o focus focus.c -lX11   The result is in the log of the session.
#include <X11/Xlib.h>
#include <X11/Xatom.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>
static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec+t.tv_nsec/1e9;}
static void prop(Display*d,Window w,const char*n,long*v,int c){XChangeProperty(d,w,XInternAtom(d,n,0),XA_CARDINAL,32,PropModeReplace,(unsigned char*)v,c);XFlush(d);}
static Window win(Display*d,const char*n,long app){Window w=XCreateSimpleWindow(d,DefaultRootWindow(d),0,0,1200,540,0,0,0x336699);XStoreName(d,w,n);prop(d,w,"STEAM_GAME",&app,1);XSelectInput(d,w,FocusChangeMask|StructureNotifyMask);XMapWindow(d,w);XFlush(d);return w;}
int main(void){char*g=getenv("STEAM_GAME_DISPLAY_0"),*s=getenv("DISPLAY");printf("FAKE steam on %s, game on %s\n",s,g);Display*a=XOpenDisplay(s),*b=XOpenDisplay(g?g:s);if(!a||!b)return puts("FAKE no display"),1;
 long one=1,menu[]={769},play[]={413091,35140,769};Window W=win(a,"menu",769);prop(a,W,"STEAM_BIGPICTURE",&one,1);prop(a,DefaultRootWindow(a),"GAMESCOPECTRL_BASELAYER_APPID",menu,1);sleep(2);Window G=win(b,"game",35140);
 double t0=now();int step=0;while(now()-t0<11){double t=now()-t0;
  if(step==0&&t>1){step=1;printf("FAKE %.1f game in front\n",t);prop(a,DefaultRootWindow(a),"GAMESCOPECTRL_BASELAYER_APPID",play,3);}
  if(step==1&&t>4){step=2;printf("FAKE %.1f menu opens\n",t);prop(a,DefaultRootWindow(a),"GAMESCOPECTRL_BASELAYER_APPID",menu,1);}
  if(step==2&&t>7){step=3;printf("FAKE %.1f back to the game\n",t);prop(a,DefaultRootWindow(a),"GAMESCOPECTRL_BASELAYER_APPID",play,3);}
  XEvent e;while(XPending(a))XNextEvent(a,&e);while(XPending(b)){XNextEvent(b,&e);if(e.xany.window==G&&(e.type==FocusIn||e.type==FocusOut))printf("FAKE %.1f    game %s the focus\n",now()-t0,e.type==FocusIn?"gets":"LOSES");}
  XClearWindow(a,W);XFillRectangle(a,W,DefaultGC(a,0),(int)(t*50),50,99,99);XClearWindow(b,G);XFillRectangle(b,G,DefaultGC(b,0),(int)(t*50),250,99,99);XFlush(a);XFlush(b);fflush(stdout);usleep(30000);}
 puts("FAKE end");return 0;}
