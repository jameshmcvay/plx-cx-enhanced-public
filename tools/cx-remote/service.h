/* Private CX supervisor. Fixed local commands; never accepts paths, app IDs or shell.
 * The observer remains a separate read-only, firmware-checked process. Reconnecting
 * starts a fresh observer at the current ring head, never replaying missed presses.
 */
struct remote_state { int enabled, autostart; };
enum remote_command { STATUS, ENABLE, DISABLE, AUTO_ON, AUTO_OFF, INVALID };
static enum remote_command remote_command(const char *s) {
    static const char *words[]={"status\n","enable\n","disable\n","auto-on\n","auto-off\n"};
    for (int i=0;i<5;i++) if (!strcmp(s,words[i])) return (enum remote_command)i;
    return INVALID;
}
static struct remote_state proposed_state(struct remote_state s, enum remote_command c) {
    if (c==ENABLE || c==AUTO_ON) s.enabled=1;
    if (c==DISABLE) s.enabled=s.autostart=0;
    if (c==AUTO_ON) s.autostart=1;
    if (c==AUTO_OFF) s.autostart=0;
    return s;
}
static int service_self_test(void) {
    struct remote_state s={0,0};
    assert(remote_command("enable\n")==ENABLE);
    assert(remote_command("enable\nstatus\n")==INVALID);
    assert(remote_command("enable")==INVALID);
    s=proposed_state(s,ENABLE); assert(s.enabled && !s.autostart);
    s=proposed_state(s,AUTO_ON); assert(s.enabled && s.autostart);
    s=proposed_state(s,AUTO_OFF); assert(s.enabled && !s.autostart);
    s=proposed_state(s,AUTO_ON); s=proposed_state(s,DISABLE);
    assert(!s.enabled && !s.autostart);
    puts("remote command and persistence policy tests passed"); return 0;
}
#ifdef __linux__
#include <poll.h>
#include <sys/socket.h>
#include <sys/un.h>
#define REMOTE_BASE "/var/lib/plx-remote"
#define REMOTE_RUNTIME "/tmp/plx-remote"
#define REMOTE_SOCKET REMOTE_RUNTIME "/control.sock"
#define REMOTE_APP "/var/palm/jail/com.beb.plxnative/media/developer/apps/usr/palm/applications/com.beb.plxnative/plxnative"

static int safe_directory(const char *path) {
    struct stat st;
    return !lstat(path,&st) && S_ISDIR(st.st_mode) && st.st_uid==0 && !(st.st_mode&0022);
}
static int load_auto(void) {
    int fd=open(REMOTE_BASE "/autostart",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    if (fd<0) return errno==ENOENT ? 0 : -1;
    struct stat st; char buf[3];
    int valid=!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_uid==0 && !(st.st_mode&0022);
    ssize_t n=valid ? read(fd,buf,sizeof(buf)) : -1;
    close(fd);
    return n==2 && buf[1]=='\n' && (buf[0]=='0'||buf[0]=='1') ? buf[0]-'0' : -1;
}
static int save_auto(int enabled) {
    /* Exclusive temp creation inside the root-owned directory; durable replacement. */
    const char *tmp=REMOTE_BASE "/autostart.new";
    int fd=open(tmp,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
    if (fd<0) return -1;
    const char *text=enabled ? "1\n" : "0\n";
    int ok=write(fd,text,2)==2 && !fsync(fd);
    if (close(fd)) ok=0;
    if (ok) ok=!rename(tmp,REMOTE_BASE "/autostart");
    if (!ok) { unlink(tmp); return -1; }
    fd=open(REMOTE_BASE,O_RDONLY|O_DIRECTORY|O_CLOEXEC);
    if (fd<0) return -1;
    ok=!fsync(fd); close(fd); return ok ? 0 : -1;
}
static int allowed_client(int fd) {
    struct ucred cred; socklen_t size=sizeof(cred);
    if (getsockopt(fd,SOL_SOCKET,SO_PEERCRED,&cred,&size) || size!=sizeof(cred)) return 0;
    if (cred.uid==0) return 1;
    if (cred.uid<5000) return 0;
    char path[64], exe[512];
    snprintf(path,sizeof(path),"/proc/%ld/exe",(long)cred.pid);
    ssize_t n=readlink(path,exe,sizeof(exe)-1);
    if (n<0) return 0;
    exe[n]=0;
    return !strcmp(exe,REMOTE_APP);
}
struct worker { pid_t pid; int out, ready, unsupported; double retry, started; unsigned backoff; char line[512]; size_t used; };
static void stop_worker(struct worker *w) {
    if (w->pid>0) {
        kill(w->pid,SIGTERM);
        double end=now_seconds()+1.5;
        while (waitpid(w->pid,NULL,WNOHANG)==0 && now_seconds()<end) {
            struct timespec delay={0,20000000}; nanosleep(&delay,NULL);
        }
        /* An unreaped child retains its PID, so it cannot target a reused PID. */
        if (waitpid(w->pid,NULL,WNOHANG)==0) {
            kill(w->pid,SIGKILL);
            while (waitpid(w->pid,NULL,0)<0 && errno==EINTR) {}
        }
        close(w->out);
    }
    w->pid=0; w->ready=0; w->used=0;
}
static void tick_worker(struct worker *w, int enabled) {
    double now=now_seconds();
    if (w->pid>0) {
        char buf[512]; ssize_t n;
        /* Bounded drain; the worker is the only writer and logs no ordinary keys. */
        for (int batch=0;batch<8 && (n=read(w->out,buf,sizeof(buf)))>0;batch++) {
            for (ssize_t i=0;i<n;i++) {
                if (buf[i]=='\n') {
                    w->line[w->used]=0;
                    if (!strncmp(w->line,"READY ",6)) w->ready=1;
                    w->used=0;
                } else if (w->used<sizeof(w->line)-1) w->line[w->used++]=buf[i];
            }
        }
        int status;
        pid_t result=waitpid(w->pid,&status,WNOHANG);
        if (result==w->pid || (result<0 && errno==ECHILD)) {
            w->unsupported=result>0 && WIFEXITED(status) && WEXITSTATUS(status)==78;
            close(w->out); w->pid=0; w->ready=0; w->used=0;
            if (now-w->started>30) w->backoff=1;
            w->retry=now+w->backoff;
            if (w->backoff<16) w->backoff*=2;
            printf("Observer stopped; %s\n",w->unsupported ? "unsupported firmware" : "waiting to reconnect");
        }
    }
    if (!enabled || w->pid>0 || w->unsupported || now<w->retry) return;
    int pipefd[2];
    if (pipe2(pipefd,O_CLOEXEC|O_NONBLOCK)) { w->retry=now+5; return; }
    pid_t pid=fork();
    if (pid==0) {
        signal(SIGTERM,SIG_DFL); signal(SIGINT,SIG_DFL); signal(SIGHUP,SIG_DFL);
        /* Do not leave an observer behind if the supervisor unexpectedly dies. */
        if (prctl(PR_SET_PDEATHSIG,SIGTERM) || getppid()==1) _exit(126);
        close(pipefd[0]);
        if (dup2(pipefd[1],1)<0 || dup2(pipefd[1],2)<0) _exit(126);
        close(pipefd[1]);
        execl(REMOTE_BASE "/watch","watch","--run",(char *)NULL);
        _exit(127);
    }
    close(pipefd[1]);
    if (pid<0) { close(pipefd[0]); w->retry=now+5; return; }
    w->pid=pid; w->out=pipefd[0]; w->started=now;
}
static void answer_client(int fd, struct remote_state *state, struct worker *w) {
    struct timeval timeout={1,0};
    setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof(timeout));
    setsockopt(fd,SOL_SOCKET,SO_SNDTIMEO,&timeout,sizeof(timeout));
    enum remote_command cmd=INVALID;
    if (allowed_client(fd)) {
        char buf[32]={0}; size_t used=0;
        while (used<sizeof(buf)-1 && !strchr(buf,'\n')) {
            ssize_t n=read(fd,buf+used,sizeof(buf)-1-used);
            if (n<=0) break;
            if (memchr(buf+used,0,(size_t)n)) { buf[0]=0; break; }
            used+=(size_t)n;
        }
        cmd=remote_command(buf);
    }
    int ok=cmd!=INVALID;
    struct remote_state next=proposed_state(*state,cmd);
    if (ok && next.autostart!=state->autostart && save_auto(next.autostart)) ok=0;
    if (ok) {
        *state=next;
        if (!state->enabled) stop_worker(w);
        if (cmd==ENABLE || cmd==AUTO_ON) { w->unsupported=0; w->retry=0; w->backoff=1; }
        tick_worker(w,state->enabled);
    }
    const char *mode=!state->enabled ? "disabled" : w->unsupported ? "unsupported" : w->ready ? "active" : "waiting";
    char response[256];
    int len=snprintf(response,sizeof(response),"{\"version\":1,\"returnValue\":%s,\"state\":\"%s\",\"enabled\":%s,\"autostart\":%s}\n",
        ok?"true":"false",mode,state->enabled?"true":"false",state->autostart?"true":"false");
    (void)send(fd,response,(size_t)len,MSG_NOSIGNAL);
}
static int serve_remote(void) {
    if (getuid()!=0 || !safe_directory(REMOTE_BASE)) return 1;
    if (mkdir(REMOTE_RUNTIME,0755) && errno!=EEXIST) return 1;
    if (!safe_directory(REMOTE_RUNTIME)) return 1;
    int lock=open(REMOTE_RUNTIME "/lock",O_RDWR|O_CREAT|O_NOFOLLOW|O_CLOEXEC,0600);
    if (lock<0 || flock(lock,LOCK_EX|LOCK_NB)) return 1;
    unlink(REMOTE_BASE "/autostart.new"); /* recover an interrupted atomic save */
    int automatic=load_auto();
    if (automatic<0) { close(lock); return 1; }
    struct remote_state state={automatic,automatic};
    struct worker worker={.out=-1,.backoff=1};
    int listener=socket(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC,0);
    if (listener<0) { close(lock); return 1; }
    /* Only our root-owned directory, under the singleton lock. */
    unlink(REMOTE_SOCKET);
    struct sockaddr_un address={.sun_family=AF_UNIX};
    strcpy(address.sun_path,REMOTE_SOCKET);
    if (bind(listener,(struct sockaddr *)&address,sizeof(address)) || chown(REMOTE_SOCKET,0,5000) ||
        chmod(REMOTE_SOCKET,0660) || listen(listener,4)) { close(listener); close(lock); return 1; }
    signal(SIGTERM,stop_handler); signal(SIGINT,stop_handler); signal(SIGHUP,stop_handler);
    signal(SIGPIPE,SIG_IGN); setvbuf(stdout,NULL,_IOLBF,0);
    puts("Remote shortcut controller ready");
    while (!stopping) {
        tick_worker(&worker,state.enabled);
        struct pollfd p={listener,POLLIN,0};
        if (poll(&p,1,250)>0 && (p.revents&POLLIN)) {
            int fd=accept4(listener,NULL,NULL,SOCK_CLOEXEC);
            if (fd>=0) { answer_client(fd,&state,&worker); close(fd); }
        }
    }
    stop_worker(&worker); unlink(REMOTE_SOCKET); close(listener); close(lock); return 0;
}
#else
static int serve_remote(void) { fputs("TV-only helper\n",stderr); return 1; }
#endif
