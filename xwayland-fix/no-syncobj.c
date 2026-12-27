/* Loaded into Xwayland only. Makes it believe the kernel lacks syncobj eventfd,
 * so it doesn't offer explicit sync to X programs.
 *
 * Why: phoc (wlroots 0.18) has no explicit sync, so Xwayland's pictures rely on implicit sync.
 * When an X program (a game) presents with explicit sync, Xwayland waits on its fence with
 * eglWaitSync(), and Mesa's freedreno then sets ctx->no_implicit_sync = true and never clears it
 * (fd_pipe_fence_server_sync). From then on Xwayland's drawing carries no fences and phoc shows
 * pictures before they are finished, until Xwayland restarts. */
#include <errno.h>
#include <stdint.h>
#include <stdlib.h>

int drmSyncobjEventfd(int fd, uint32_t handle, uint64_t point, int ev_fd, uint32_t flags)
{
    (void)fd; (void)handle; (void)point; (void)ev_fd; (void)flags;
    errno = ENOTTY; /* Xwayland expects ENOENT if it is supported */
    return -1;
}

__attribute__((constructor)) static void only_here(void) { unsetenv("LD_PRELOAD"); }
