/* CX Rakuten -> Plx: read-only observation of LG's existing packet ring.
 * No input grabs, memory writes, injected libraries or firmware edits.
 * This executable is deliberately pinned to one verified lginput2 build.
 */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <assert.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#ifdef __linux__
#include <sys/prctl.h>
#endif

#define HEAD_OFFSET 0x93818u
#define RING_OFFSET 0x93878u
#define SLOT_COUNT 250u
#define SLOT_SIZE 650u
#define RAKUTEN_CODE 0x8049
#define MAX_LAUNCH_CLIENTS 12
static const unsigned char build_id[20] = {
    0xe6,0x47,0x95,0x4f,0x9c,0x67,0x84,0x8e,0xf4,0x63,
    0x7b,0x7b,0x8c,0x49,0x43,0x44,0x37,0x0e,0x08,0x55
};
static volatile sig_atomic_t stopping;
static void stop_handler(int sig) { (void)sig; stopping = 1; }
static double now_seconds(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts)) { perror("clock_gettime"); exit(1); }
    return ts.tv_sec + ts.tv_nsec / 1e9;
}
static uint32_t le32(const unsigned char *p) {
    return p[0] | ((uint32_t)p[1]<<8) | ((uint32_t)p[2]<<16) | ((uint32_t)p[3]<<24);
}
static int read_at(int fd, uint64_t offset, void *out, size_t size) {
    ssize_t n;
    do { n = pread(fd, out, size, (off_t)offset); } while (n < 0 && errno == EINTR && !stopping);
    return n == (ssize_t)size ? 0 : -1;
}
static int packet_code(const unsigned char *p) {
    if (p[0] != 0xfd) return -1;
    int code = ((int)p[17]<<8) | p[18];
    return code == 0x803e || code == 0x803f ? -1 : code;
}
struct key_state { int previous; double last_launch; };
static int should_launch(struct key_state *state, int code, double now) {
    if (code < 0) return 0;
    int edge = code == RAKUTEN_CODE && state->previous != RAKUTEN_CODE;
    state->previous = code;
    if (!edge || now - state->last_launch < 1.0) return 0;
    state->last_launch = now;
    return 1;
}

static int find_input_pid(void) {
    DIR *proc = opendir("/proc");
    if (!proc) return -1;
    int found = -1;
    struct dirent *entry;
    while ((entry = readdir(proc))) {
        char *end;
        long pid = strtol(entry->d_name, &end, 10);
        if (!*entry->d_name || *end || pid <= 0) continue;
        char path[128], name[64];
        snprintf(path, sizeof(path), "/proc/%ld/comm", pid);
        FILE *f = fopen(path, "r");
        if (!f) continue;
        int matches = fgets(name, sizeof(name), f) && !strcmp(name, "lginput2\n");
        fclose(f);
        if (matches) {
            if (found != -1) { found = -1; break; }
            found = (int)pid;
        }
    }
    closedir(proc);
    return found;
}
static int open_input(int pid, uint64_t *base) {
    char path[128], target[256], line[1024];
    snprintf(path, sizeof(path), "/proc/%d/exe", pid);
    ssize_t n = readlink(path, target, sizeof(target)-1);
    if (n < 0) return -1;
    target[n] = 0;
    if (strcmp(target, "/usr/sbin/lginput2")) return -1;
    int exe = open(path, O_RDONLY|O_CLOEXEC);
    unsigned char header[0x1ac];
    if (exe < 0) return -1;
    int valid = !read_at(exe, 0, header, sizeof(header)) &&
        !memcmp(header, "\177ELF\1\1", 6) && header[18] == 40 && header[19] == 0 &&
        le32(header+0x188) == 4 && le32(header+0x18c) == 20 &&
        le32(header+0x190) == 3 && !memcmp(header+0x194, "GNU\0", 4) &&
        !memcmp(header+0x198, build_id, 20);
    close(exe);
    if (!valid) { fprintf(stderr, "Unsupported input-service build; no action taken.\n"); return -2; }
    snprintf(path, sizeof(path), "/proc/%d/maps", pid);
    FILE *maps = fopen(path, "r");
    if (!maps) return -1;
    *base = 0;
    while (fgets(line, sizeof(line), maps)) {
        unsigned long long start, end, offset;
        char permissions[8];
        if (sscanf(line, "%llx-%llx %7s %llx", &start, &end, permissions, &offset) == 4 &&
            !offset && strstr(line, "/usr/sbin/lginput2") && !strcmp(permissions,"r-xp")) {
            *base = start; break;
        }
    }
    fclose(maps);
    if (!*base) return -1;
    snprintf(path, sizeof(path), "/proc/%d/mem", pid);
    return open(path, O_RDONLY|O_CLOEXEC);
}

/* luna-send needs a controlling TTY on this TV. Give only the launch client a
 * private PTY, and keep its subscription alive for eight seconds, matching the
 * established Plx launch procedure. The watcher continues reading meanwhile. */
struct launch { pid_t pid; int pty; double started; };
static int start_launch(struct launch *launch, double now) {
    pid_t parent=getpid();
    int master = posix_openpt(O_RDWR|O_NOCTTY|O_NONBLOCK|O_CLOEXEC);
    if (master < 0) return -1;
    if (grantpt(master) || unlockpt(master)) { close(master); return -1; }
    char slave_name[128];
    char *name = ptsname(master);
    if (!name || strlen(name) >= sizeof(slave_name)) { close(master); return -1; }
    strcpy(slave_name, name);
    pid_t pid = fork();
    if (pid == -1) { close(master); return -1; }
    if (pid == 0) {
#ifdef __linux__
        if (prctl(PR_SET_PDEATHSIG,SIGKILL) || getppid()!=parent) _exit(126);
#else
        (void)parent;
#endif
        signal(SIGTERM, SIG_DFL); signal(SIGINT, SIG_DFL); signal(SIGHUP, SIG_DFL);
        if (setsid() < 0) _exit(126);
        int slave = open(slave_name, O_RDWR);
        if (slave < 0 || ioctl(slave, TIOCSCTTY, 0) < 0) _exit(126);
        for (int fd=0; fd<3; fd++) if (dup2(slave,fd) < 0) _exit(126);
        if (slave > 2) close(slave);
        close(master);
        execl("/usr/bin/luna-send", "luna-send", "-i", "-f",
              "luna://com.webos.applicationManager/launch",
              "{\"id\":\"com.beb.plxnative\"}", (char *)NULL);
        _exit(127);
    }
    launch->pid=pid; launch->pty=master; launch->started=now;
    printf("RAKUTEN launch requested; client=%ld\n",(long)pid);
    return 0;
}
static void reap_launch(struct launch *launch, double now) {
    if (launch->pid <= 0) return;
    char buffer[2048];
    ssize_t n = read(launch->pty, buffer, sizeof(buffer));
    if (n > 0) fwrite(buffer,1,(size_t)n,stdout);
    if (now-launch->started >= 9) kill(launch->pid,SIGKILL);
    else if (now-launch->started >= 8) kill(launch->pid,SIGTERM);
    int status;
    pid_t done=waitpid(launch->pid,&status,WNOHANG);
    if (done==launch->pid || (done < 0 && errno==ECHILD)) {
        printf("Launch client finished\n"); close(launch->pty); launch->pid=0;
    }
}
static void end_launch(struct launch *launch) {
    if (launch->pid <= 0) return;
    kill(launch->pid,SIGKILL);
    while (waitpid(launch->pid,NULL,0) < 0 && errno==EINTR) {}
    close(launch->pty); launch->pid=0;
}
static int self_test(void) {
    unsigned char p[19]={0xfd};
    p[17]=0x80; p[18]=0x49; assert(packet_code(p)==RAKUTEN_CODE);
    p[18]=0x3e; assert(packet_code(p)==-1);
    p[18]=0x3f; assert(packet_code(p)==-1);
    p[17]=p[18]=0; assert(packet_code(p)==0);
    p[0]=0; assert(packet_code(p)==-1);
    struct key_state s={RAKUTEN_CODE,-100};
    assert(!should_launch(&s,RAKUTEN_CODE,1)); /* held at startup */
    assert(!should_launch(&s,0,1.1));
    assert(should_launch(&s,RAKUTEN_CODE,1.2));
    assert(!should_launch(&s,RAKUTEN_CODE,2.3)); /* repeats never relaunch */
    assert(!should_launch(&s,-1,2.4)); /* motion doesn't release */
    assert(!should_launch(&s,RAKUTEN_CODE,2.5));
    assert(!should_launch(&s,0x8056,2.6));
    assert(should_launch(&s,RAKUTEN_CODE,2.7));
    assert(!should_launch(&s,0,2.8));
    assert(!should_launch(&s,RAKUTEN_CODE,2.9)); /* bounce */
    puts("packet and press/repeat/release self-tests passed");
    return 0;
}
#include "service.h"
int main(int argc, char **argv) {
    if (argc==2 && !strcmp(argv[1],"--serve")) return serve_remote();
    if (argc==2 && !strcmp(argv[1],"--service-self-test")) return service_self_test();
    if (argc==2 && !strcmp(argv[1],"--self-test")) return self_test();
    int continuous=argc==2 && !strcmp(argv[1],"--run");
    int launch_enabled=continuous;
    long duration=0;
    if (!continuous) {
        if (argc!=3 || (strcmp(argv[1],"--observe") && strcmp(argv[1],"--trial"))) {
            fprintf(stderr,"Usage: %s --run | --observe|--trial SECONDS (1..600)\n",argv[0]); return 2;
        }
        launch_enabled=!strcmp(argv[1],"--trial");
        char *end; duration=strtol(argv[2],&end,10);
        if (!*argv[2] || *end || duration<1 || duration>600) return 2;
    }
    setvbuf(stdout,NULL,_IOLBF,0);
    signal(SIGTERM,stop_handler); signal(SIGINT,stop_handler); signal(SIGHUP,stop_handler);
    int lock=open("/tmp/lg-cx-rakuten.lock",O_RDWR|O_CREAT|O_CLOEXEC|O_NOFOLLOW,0600);
    if (lock<0 || flock(lock,LOCK_EX|LOCK_NB)) { perror("single instance lock"); return 1; }
    int pid=find_input_pid(); uint64_t base;
    int mem=pid>0 ? open_input(pid,&base) : -1;
    if (mem<0) { fprintf(stderr,"Cannot attach read-only input observer\n"); close(lock); return mem == -2 ? 78 : 75; }
    unsigned char word[4], packet[19];
    if (read_at(mem,base+HEAD_OFFSET,word,4)) { close(mem);close(lock);return 1; }
    uint32_t previous=le32(word);
    struct key_state key={RAKUTEN_CODE,-100}; /* require release/another key first */
    for (uint32_t age=0; age<previous && age<SLOT_COUNT; age++) {
        if (read_at(mem,base+RING_OFFSET+((previous-1-age)%SLOT_COUNT)*SLOT_SIZE,packet,19)) break;
        int code=packet_code(packet);
        if (code>=0) { key.previous=code; break; }
    }
    struct launch launches[MAX_LAUNCH_CLIENTS]={{0}};
    double started=now_seconds(); int result=0;
    printf("READY pid=%ld input_pid=%d mode=%s duration=%ld; no input or memory writes\n",
           (long)getpid(),pid,continuous?"run":launch_enabled?"trial":"observe",duration);
    while (!stopping && (continuous || now_seconds()-started<duration)) {
        double now=now_seconds();
        for (int i=0;i<MAX_LAUNCH_CLIENTS;i++) reap_launch(&launches[i],now);
        if (read_at(mem,base+HEAD_OFFSET,word,4)) { fprintf(stderr,"Input process unavailable\n"); result=1;break; }
        uint32_t current=le32(word);
        if (current<previous || current-previous>=SLOT_COUNT) {
            fprintf(stderr,"Input ring reset/overrun; stopping\n");result=1;break;
        }
        for (uint32_t counter=previous; counter<current; counter++) {
            if (read_at(mem,base+RING_OFFSET+(counter%SLOT_COUNT)*SLOT_SIZE,packet,19)) {
                stopping=1;result=1;break;
            }
            int code=packet_code(packet);
            if (!continuous && code>=0 && code!=key.previous) printf("KEY raw=0x%04x elapsed=%.3f\n",code,now-started);
            if (should_launch(&key,code,now) && launch_enabled) {
                int slot=0;
                while (slot<MAX_LAUNCH_CLIENTS && launches[slot].pid) slot++;
                if (slot==MAX_LAUNCH_CLIENTS) fprintf(stderr,"Launch client limit reached\n");
                else if (start_launch(&launches[slot],now)) perror("launch client");
            }
        }
        previous=current;
        struct timespec delay={0,50000000}; nanosleep(&delay,NULL);
    }
    for (int i=0;i<MAX_LAUNCH_CLIENTS;i++) end_launch(&launches[i]);
    close(mem); close(lock);
    printf("STOPPED; no mappings or hooks remain\n"); return result;
}
