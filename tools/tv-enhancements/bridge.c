/* Fixed LS2 -> local coordinator bridge. No activation, paths or shell execution.
 * CX libluna-service2.so.3.21.2 sha256 e083e504c50d47f6cd0e45d27d8c77e16dd5c80c79f666547d7b053dc25fc365:
 * exported functions checked; LSMethod stride 12 (+0 name, +4 callback, +8 flags)
 * in LSRegisterCategoryAppend; LSErrorInit writes 7 words ending at +24.
 * The root daemon verifies this executable against its protected reference and
 * holds its inode open for authentication across replaceable app paths.
 */
#define _GNU_SOURCE
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#define APP "nz.jhm.tvenhancements"
#define PLX_CLIENT "com.beb.plxnative.enhancements"
#define SERVICE APP ".service"
#define BASE "/tmp/plx-tv-enhancements"
#define SOCKET_PATH BASE "/control.sock"
#define MAX_REQUEST 4096
#define MAX_REPLY 32768

static bool allowed_app(const char *id) {
    if (!id || strncmp(id, APP, sizeof(APP)-1)) return false;
    const char *rest=id+sizeof(APP)-1;
    if (!*rest) return true;
    if (*rest++!=' ' || !*rest) return false;
    for (;*rest;rest++) if (*rest<'0' || *rest>'9') return false;
    return true;
}

/* CX LSMessageGetSenderServiceName at 0x13e70 reads transport sender metadata,
 * not JSON. Public ABI in lunaservice.h; exported by the pinned library above.
 * The guarded installer grants this exact name to Plx's regular executable role. */
static bool allowed_sender(const char *app, const char *service) {
    return allowed_app(app) || ((!app || !*app) && service && !strcmp(service,PLX_CLIENT));
}

#ifdef BRIDGE_SELFTEST
#include <assert.h>
int main(void) {
    assert(allowed_app(APP)); assert(allowed_app(APP " 1234"));
    assert(!allowed_app(NULL)); assert(!allowed_app(""));
    assert(!allowed_app(APP ".evil")); assert(!allowed_app(APP " "));
    assert(!allowed_app(APP " 123 evil"));
    assert(!allowed_app("com.beb.plxnative.debug"));
    assert(!allowed_app("com.beb.plxnative"));
    assert(allowed_sender(APP " 1234",NULL));
    assert(allowed_sender(NULL,PLX_CLIENT)); assert(allowed_sender("",PLX_CLIENT));
    assert(!allowed_sender(NULL,NULL)); assert(!allowed_sender(NULL,""));
    assert(!allowed_sender(NULL,PLX_CLIENT ".evil"));
    assert(!allowed_sender("other.app",PLX_CLIENT));
    assert(!allowed_sender("com.beb.plxnative.debug",NULL));
    return 0;
}
#else
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <glib.h>
#include <luna-service2/lunaservice.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/un.h>
#include <unistd.h>
_Static_assert(sizeof(LSMethod)==12, "CX LSMethod ABI");
_Static_assert(offsetof(LSMethod,function)==4 && offsetof(LSMethod,flags)==8, "CX method fields");
_Static_assert(sizeof(LSError)==28, "CX LSError ABI");

static bool transfer(int fd, void *buffer, size_t size, bool writing) {
    char *cursor=buffer;
    while(size) {
        ssize_t count=writing ? send(fd,cursor,size,MSG_NOSIGNAL) : recv(fd,cursor,size,0);
        if(count<0 && errno==EINTR) continue;
        if(count<=0) return false;
        cursor+=count; size-=(size_t)count;
    }
    return true;
}
static bool trusted_socket(void) {
    struct stat st;
    if(lstat(BASE,&st) || !S_ISDIR(st.st_mode) || st.st_uid || (st.st_mode&0022)) return false;
    return !lstat(SOCKET_PATH,&st) && S_ISSOCK(st.st_mode) && st.st_uid==0;
}
static bool request(LSHandle *bus, LSMessage *message, void *unused) {
    (void)unused;
    const char *response="{\"returnValue\":false,\"code\":\"service_unavailable\"}";
    char reply[MAX_REPLY+1];
    int fd=-1;
    const char *payload=LSMessageGetPayload(message);
    if(!allowed_sender(LSMessageGetApplicationID(message),LSMessageGetSenderServiceName(message))) {
        response="{\"returnValue\":false,\"code\":\"unauthorized\"}";
        goto answer;
    }
    if(!payload || strnlen(payload,MAX_REQUEST+1)>MAX_REQUEST) {
        response="{\"returnValue\":false,\"code\":\"invalid_request\"}";
        goto answer;
    }
    if(!trusted_socket()) goto answer;
    fd=socket(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC,0);
    if(fd<0) goto answer;
    struct timeval timeout={0,500000};
    if(setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof(timeout)) ||
       setsockopt(fd,SOL_SOCKET,SO_SNDTIMEO,&timeout,sizeof(timeout))) goto answer;
    struct sockaddr_un address={.sun_family=AF_UNIX};
    memcpy(address.sun_path,SOCKET_PATH,sizeof(SOCKET_PATH));
    if(connect(fd,(struct sockaddr *)&address,sizeof(address))) goto answer;
    struct ucred peer; socklen_t peer_size=sizeof(peer);
    if(getsockopt(fd,SOL_SOCKET,SO_PEERCRED,&peer,&peer_size) || peer_size!=sizeof(peer) || peer.uid!=0) goto answer;
    uint32_t size=htonl((uint32_t)strlen(payload));
    if(!transfer(fd,&size,sizeof(size),true) || !transfer(fd,(void *)payload,strlen(payload),true)) goto answer;
    if(!transfer(fd,&size,sizeof(size),false)) goto answer;
    size=ntohl(size);
    if(!size || size>MAX_REPLY || !transfer(fd,reply,size,false) || memchr(reply,0,size)) goto answer;
    reply[size]=0;
    response=reply;
answer:
    if(fd>=0) close(fd);
    LSError error; LSErrorInit(&error);
    if(!LSMessageReply(bus,message,response,&error)) fprintf(stderr,"enhancements: reply failed\n");
    LSErrorFree(&error);
    return true;
}
int main(void) {
    signal(SIGPIPE,SIG_IGN);
    LSHandle *bus=NULL;
    LSError error; LSErrorInit(&error);
    GMainLoop *loop=g_main_loop_new(NULL,FALSE);
    LSMethod methods[]={{"rpc",request,LUNA_METHOD_FLAGS_NONE},{NULL,NULL,0}};
    bool ready=loop && LSRegister(SERVICE,&bus,&error) &&
        LSRegisterCategory(bus,"/",methods,NULL,NULL,&error) && LSGmainAttach(bus,loop,&error);
    if(ready) g_main_loop_run(loop);
    else fprintf(stderr,"enhancements: service registration failed\n");
    LSErrorFree(&error);
    if(bus) { LSErrorInit(&error); LSUnregister(bus,&error); LSErrorFree(&error); }
    if(loop) g_main_loop_unref(loop);
    return ready ? 0 : 1;
}
#endif
