/* Execute the real boot shim with inert dependencies: preparation must never enter normal boot. */
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#define PLXNATIVE_APP_H
#define PMS_HOST "unused"
#define PMS_PORT 0
static unsigned slept;
static unsigned preparation_sleep(unsigned seconds) { slept += seconds; return 0; }
#define sleep preparation_sleep
#define main plx_boot_main
#include "../src/main.c"
#undef main
#undef sleep

int plx_sentry_spool_external(const char *path) { (void)path; return 0; }
int plx_audio_preparation_requested(const char *params) {
    assert(strcmp(params, "preparation-fixture") == 0);
    return 1;
}
int plx_runtime_path(const char *name, char *out, size_t cap) {
    (void)name; (void)out; (void)cap;
    abort(); /* Opening/truncating an app log is already too late. */
}
void plx_crash_write_image_marker(int fd) { (void)fd; abort(); }
void plx_crash_install(int event_fd, int crash_fd) { (void)event_fd; (void)crash_fd; abort(); }
void plx_launch_args(const char *json) { (void)json; abort(); }
int plex_run(const char *host, int port) { (void)host; (void)port; abort(); }
int main(void) {
    char *argv[] = {"fixture", "preparation-fixture", NULL};
    assert(plx_boot_main(2, argv) == 0);
    assert(slept == 120); /* Bounded orphan lifetime, without waiting in the test. */
    assert(elogf == NULL);
    return 0;
}
