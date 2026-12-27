// rotate: turns the screen between the two landscape directions, like the phone is held. Portrait and lying flat change nothing.
// Runs inside phoc. The position comes from iio-sensor-proxy, the screen is turned with wlr-output-management, as Phosh does it.
// SPDX-License-Identifier: GPL-3.0-or-later
#include <errno.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <wayland-client.h>
#include <systemd/sd-bus.h>
#include "output-management.h"

#define NAME "net.hadess.SensorProxy"
#define PATH "/net/hadess/SensorProxy"
#define SETTLE 600   // ms that a position has to last
#define RETRY 5000   // ms between attempts to get the sensor (it goes away for sleep)

struct head { struct zwlr_output_head_v1 *h; int enabled, transform; struct head *next; };
static struct head *heads;
static struct zwlr_output_manager_v1 *manager;
static uint32_t serial;
static int ready, busy, wanted = -1, claimed;
static int64_t since, retry;

static int64_t ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000LL + t.tv_nsec / 1000000; }

// screen
static void h_name(void *d, struct zwlr_output_head_v1 *h, const char *s) {}
static void h_size(void *d, struct zwlr_output_head_v1 *h, int32_t a, int32_t b) {}
static void h_mode(void *d, struct zwlr_output_head_v1 *h, struct zwlr_output_mode_v1 *m) {}
static void h_enabled(void *d, struct zwlr_output_head_v1 *h, int32_t e) { ((struct head *)d)->enabled = e; }
static void h_transform(void *d, struct zwlr_output_head_v1 *h, int32_t t) { ((struct head *)d)->transform = t; }
static void h_scale(void *d, struct zwlr_output_head_v1 *h, wl_fixed_t s) {}
static void h_finished(void *d, struct zwlr_output_head_v1 *h) {
    for (struct head **p = &heads; *p; p = &(*p)->next) if (*p == d) { *p = (*p)->next; break; }
    zwlr_output_head_v1_destroy(h); free(d); }
static void h_adaptive(void *d, struct zwlr_output_head_v1 *h, uint32_t s) {}
static const struct zwlr_output_head_v1_listener head_l = { h_name, h_name, h_size, h_mode, h_enabled, h_mode, h_size, h_transform, h_scale,
    h_finished, h_name, h_name, h_name, h_adaptive };
static void m_head(void *d, struct zwlr_output_manager_v1 *m, struct zwlr_output_head_v1 *h) {
    struct head *n = calloc(1, sizeof *n); if (!n) exit(1);
    n->h = h; n->next = heads; heads = n; zwlr_output_head_v1_add_listener(h, &head_l, n); }
static void m_done(void *d, struct zwlr_output_manager_v1 *m, uint32_t s) { serial = s; ready = 1; }
static void m_finished(void *d, struct zwlr_output_manager_v1 *m) { exit(0); }
static const struct zwlr_output_manager_v1_listener manager_l = { m_head, m_done, m_finished };
static void c_ok(void *d, struct zwlr_output_configuration_v1 *c) { busy = 0; zwlr_output_configuration_v1_destroy(c); }
static void c_no(void *d, struct zwlr_output_configuration_v1 *c) { fprintf(stderr, "rotate: not accepted, trying again\n"); since = ms() + 1000; ready = 1; c_ok(d, c); }
static const struct zwlr_output_configuration_v1_listener config_l = { c_ok, c_no, c_no };
static void global(void *d, struct wl_registry *r, uint32_t id, const char *i, uint32_t v) {
    if (!strcmp(i, zwlr_output_manager_v1_interface.name)) {
        manager = wl_registry_bind(r, id, &zwlr_output_manager_v1_interface, v < 4 ? v : 4);
        zwlr_output_manager_v1_add_listener(manager, &manager_l, NULL); } }
static void gone(void *d, struct wl_registry *r, uint32_t id) {}
static const struct wl_registry_listener registry_l = { global, gone };

static void turn(void) {
    int differs = 0;
    for (struct head *h = heads; h; h = h->next) differs |= h->enabled && h->transform != wanted;
    if (!differs) return;
    struct zwlr_output_configuration_v1 *c = zwlr_output_manager_v1_create_configuration(manager, serial);
    zwlr_output_configuration_v1_add_listener(c, &config_l, NULL);
    for (struct head *h = heads; h; h = h->next)
        if (h->enabled) {
            struct zwlr_output_configuration_head_v1 *k = zwlr_output_configuration_v1_enable_head(c, h->h);
            zwlr_output_configuration_head_v1_set_transform(k, wanted);
            zwlr_output_configuration_head_v1_destroy(k);
        } else zwlr_output_configuration_v1_disable_head(c, h->h);
    zwlr_output_configuration_v1_apply(c); busy = 1; ready = 0;
    printf("rotate: turning to %d degrees\n", wanted * 90); fflush(stdout); }

// sensor
static void position(const char *p) {
    int w = !strcmp(p, "left-up") ? WL_OUTPUT_TRANSFORM_90 : !strcmp(p, "right-up") ? WL_OUTPUT_TRANSFORM_270 : -1;
    if (w != wanted) { wanted = w; since = ms(); } }
static int answer(sd_bus_message *m, void *d, sd_bus_error *e) {
    const char *p;
    if (sd_bus_message_is_method_error(m, NULL)) claimed = 0;
    else if (sd_bus_message_enter_container(m, 'v', "s") > 0 && sd_bus_message_read(m, "s", &p) > 0) position(p);
    return 0; }
static void ask(sd_bus *b) { sd_bus_call_method_async(b, NULL, NAME, PATH, "org.freedesktop.DBus.Properties", "Get", answer, NULL, "ss", NAME, "AccelerometerOrientation"); }
static int got(sd_bus_message *m, void *d, sd_bus_error *e) {
    const sd_bus_error *x = sd_bus_message_get_error(m); static int told;
    claimed = !x;
    if (x && !told++) { printf("rotate: no sensor yet (%s)\n", x->message ? x->message : x->name); fflush(stdout); }
    if (!x) ask(sd_bus_message_get_bus(m));
    return 0; }
static int changed(sd_bus_message *m, void *d, sd_bus_error *e) { if (claimed) ask(sd_bus_message_get_bus(m)); return 0; }
static int owner(sd_bus_message *m, void *d, sd_bus_error *e) { claimed = 0; retry = ms() + 500; return 0; }   // restarted: claim again

int main(void) {
    struct wl_display *w = wl_display_connect(NULL); sd_bus *b = NULL;
    if (!w) { fprintf(stderr, "rotate: no Wayland display\n"); return 1; }
    wl_registry_add_listener(wl_display_get_registry(w), &registry_l, NULL); wl_display_roundtrip(w); wl_display_roundtrip(w);
    if (!manager) { fprintf(stderr, "rotate: the compositor can't turn the screen\n"); return 1; }
    if (sd_bus_open_system(&b) < 0) { fprintf(stderr, "rotate: no system bus\n"); return 1; }
    sd_bus_match_signal(b, NULL, NAME, PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged", changed, NULL);
    sd_bus_add_match(b, NULL, "type='signal',sender='org.freedesktop.DBus',member='NameOwnerChanged',arg0='" NAME "'", owner, NULL);
    for (;;) {
        // Take in all news first, because the waiting time below depends on it
        int r; while ((r = sd_bus_process(b, NULL)) > 0);
        if (r < 0) { fprintf(stderr, "rotate: system bus lost\n"); return 1; }
        sd_bus_flush(b);
        int64_t now = ms(), wait = RETRY;
        if (!claimed && now >= retry) { retry = now + RETRY;
            sd_bus_call_method_async(b, NULL, NAME, PATH, NAME, "ClaimAccelerometer", got, NULL, ""); }
        if (!claimed && retry - now < wait) wait = retry - now;
        if (wanted >= 0 && ready && !busy) {
            if (now - since >= SETTLE) turn();
            else if (SETTLE - (now - since) < wait) wait = SETTLE - (now - since);
        }
        sd_bus_flush(b);
        while (wl_display_prepare_read(w) != 0) if (wl_display_dispatch_pending(w) < 0) return 0;
        if (wl_display_flush(w) < 0 && errno != EAGAIN) { wl_display_cancel_read(w); return 0; }
        struct pollfd f[2] = { { wl_display_get_fd(w), POLLIN, 0 }, { sd_bus_get_fd(b), sd_bus_get_events(b), 0 } };
        poll(f, 2, wait < 1 ? 1 : wait);
        if (f[0].revents) { if (wl_display_read_events(w) < 0) return 0; } else wl_display_cancel_read(w);
        if (wl_display_dispatch_pending(w) < 0) return 0;   // the session ended
    }
}
