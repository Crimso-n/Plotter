/* board PORT: the plotter's board on the pretend USB socket of a simulated phone (FunctionFS on /dev/usb-ffs/plotter, see plug.sh).
   To the phone it is what the real one is: a serial port (CDC) with packets of 64 bytes, or 512 where the pretend socket only runs
   at high speed. What it gets goes to 10.0.2.2:PORT, which is pc.py on the PC, and back. */
#include <arpa/inet.h>
#include <endian.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/usb/functionfs.h>
#include <poll.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

struct descs {
    struct usb_interface_descriptor settings;
    struct usb_endpoint_descriptor_no_audio note;
    struct usb_interface_descriptor data;
    struct usb_endpoint_descriptor_no_audio out, in;
} __attribute__((packed));
#define PART(n, ends, kind, sub, proto) { sizeof(struct usb_interface_descriptor), USB_DT_INTERFACE, n, 0, ends, kind, sub, proto, 1 }
#define END(address, kind, size, every) { sizeof(struct usb_endpoint_descriptor_no_audio), USB_DT_ENDPOINT, address, kind, size, every }
#define DESCS(size) { PART(0, 1, 2, 2, 1), END(1 | USB_DIR_IN, USB_ENDPOINT_XFER_INT, 8, 16), PART(1, 2, 10, 0, 0), \
                END(2 | USB_DIR_OUT, USB_ENDPOINT_XFER_BULK, size, 0), END(3 | USB_DIR_IN, USB_ENDPOINT_XFER_BULK, size, 0) }
static struct {
    struct usb_functionfs_descs_head_v2 head;
    __le32 fs_count, hs_count;
    struct descs fs, hs;
} __attribute__((packed)) descriptors = { { FUNCTIONFS_DESCRIPTORS_MAGIC_V2, sizeof descriptors, FUNCTIONFS_HAS_FS_DESC | FUNCTIONFS_HAS_HS_DESC },
    5, 5, DESCS(64), DESCS(512) };
#define NAME "Marlin USB Device"
static struct {
    struct usb_functionfs_strings_head head;
    __le16 language;
    char name[sizeof NAME];
} __attribute__((packed)) strings = { { FUNCTIONFS_STRINGS_MAGIC, sizeof strings, 1, 1 }, 0x409, NAME };

static int ep0, note, out, in, pc;
static volatile int listening;

static void *to_pc(void *_)
{
    char b[512];
    for (;;) {
        ssize_t n = read(out, b, sizeof b);
        if (n > 0)
            send(pc, b, n, 0);
        else
            usleep(20000);
    }
}

static void *to_phone(void *_)
{
    char b[4096];
    for (;;) {
        ssize_t n = recv(pc, b, sizeof b, 0);
        if (n <= 0) {
            printf("the PC has gone\n");
            exit(0);
        }
        if (listening && write(in, b, n) != n)
            printf("lost %zd bytes: %s\n", n, strerror(errno));
    }
}

int main(int argc, char **argv)
{
    setvbuf(stdout, NULL, _IOLBF, 0);
    struct sockaddr_in where = { AF_INET, htons(atoi(argv[1])), { inet_addr("10.0.2.2") } };
    pc = socket(AF_INET, SOCK_STREAM, 0);
    if (connect(pc, (void *)&where, sizeof where))
        return perror("the PC"), 1;
    chdir("/dev/usb-ffs/plotter");
    ep0 = open("ep0", O_RDWR);
    if (ep0 < 0 || write(ep0, &descriptors, sizeof descriptors) < 0 || write(ep0, &strings, sizeof strings) < 0)
        return perror("ep0"), 1;
    note = open("ep1", O_RDWR), out = open("ep2", O_RDWR), in = open("ep3", O_RDWR);
    printf("ready %d %d %d\n", note, out, in);
    pthread_t t;
    pthread_create(&t, NULL, to_pc, NULL);
    pthread_create(&t, NULL, to_phone, NULL);
    unsigned char coding[7] = { 0 };
    /* wait with poll(): a read() that waits keeps newer kernels (Android 15) from pulling the cable out */
    struct pollfd news = { ep0, POLLIN };
    for (struct usb_functionfs_event e; poll(&news, 1, -1) > 0 && read(ep0, &e, sizeof e) == sizeof e; ) {
        const char *names[] = { "bind", "unbind", "enable", "disable", "setup", "suspend", "resume" };
        if (e.type != FUNCTIONFS_SETUP) {
            printf("%s\n", names[e.type]);
            if (e.type == FUNCTIONFS_DISABLE)
                listening = 0;
            continue;
        }
        struct usb_ctrlrequest r = e.u.setup;
        printf("request %02x %02x value %d index %d length %d\n", r.bRequestType, r.bRequest, r.wValue, r.wIndex, r.wLength);
        if (r.bRequest == 0x20 && r.wLength == 7) {     /* the speed */
            read(ep0, coding, 7);
            printf("  %u baud, %d %d %d\n", *(unsigned *)coding, coding[4], coding[5], coding[6]);
        } else if (r.bRequest == 0x22) {                /* somebody listens, or not any more */
            listening = r.wValue & 1;
            read(ep0, NULL, 0);
        } else if (r.bRequest == 0x21)
            write(ep0, coding, 7);
        else if (r.bRequestType & USB_DIR_IN)
            read(ep0, NULL, 0);                 /* refuse */
        else
            write(ep0, NULL, 0);
    }
    return perror("ep0"), 1;
}
