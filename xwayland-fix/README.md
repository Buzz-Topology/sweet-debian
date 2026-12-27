# Steam gets slow after a game in Phosh

After a game that uses explicit sync, everything that Xwayland draws lags and smears until Xwayland restarts.

- phoc 0.46 (wlroots 0.18) has no explicit sync, so the pictures of Xwayland rely on implicit sync.
- Xwayland 24.1.6 still offers explicit sync to X programs. When a game uses it, Xwayland waits for its fence.
- Mesa 25.0.7's freedreno driver then sets `ctx->no_implicit_sync = true` (`fd_pipe_fence_server_sync`) and never clears it. From then on phoc
  shows pictures before they are finished.

`no-syncobj.c` makes Xwayland believe that the kernel can't do explicit sync, so it isn't offered. Nothing else changes.

    gcc -shared -fPIC -O2 -o no-syncobj.so no-syncobj.c

`Xwayland` starts Debian's Xwayland with it. `phoshdebug` goes to `~/.phoshdebug`, which phosh-session reads at login. Change the paths in
it to this folder. `caps.py` tells whether it worked.
