/* fingers DEVICE MS x1 y1 x2 y2 X1 Y1 X2 Y2: two fingers on a simulated phone go from (x1, y1), (x2, y2) to (X1, Y1), (X2, Y2) in MS ms.
   fingers DEVICE 0 x y: a double tap. In points of a 720 x 1480 screen. DEVICE: getevent -lp calls it virtio_input_multi_touch_1. */
#include <fcntl.h>
#include <linux/input.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static int fd;
static void ev(int type, int code, int value) {
    struct input_event e; memset(&e, 0, sizeof e); e.type = type; e.code = code; e.value = value; write(fd, &e, sizeof e);
}
static void at(int slot, double x, double y) {
    ev(EV_ABS, ABS_MT_SLOT, slot); ev(EV_ABS, ABS_MT_POSITION_X, x * 32767 / 720); ev(EV_ABS, ABS_MT_POSITION_Y, y * 32767 / 1480);
}
static void down(int slot, double x, double y) {
    ev(EV_ABS, ABS_MT_SLOT, slot); ev(EV_ABS, ABS_MT_TRACKING_ID, 100 + slot); ev(EV_ABS, ABS_MT_PRESSURE, 512); ev(EV_ABS, ABS_MT_TOUCH_MAJOR, 500);
    at(slot, x, y); ev(EV_SYN, SYN_REPORT, 0);
}
static void up(int slot) {
    ev(EV_ABS, ABS_MT_SLOT, slot); ev(EV_ABS, ABS_MT_PRESSURE, 0); ev(EV_ABS, ABS_MT_TRACKING_ID, -1); ev(EV_SYN, SYN_REPORT, 0);
}
int main(int n, char **v) {
    double a[8]; int ms = atoi(v[2]), i, k;
    fd = open(v[1], O_WRONLY);
    if (fd < 0) return 1;
    if (!ms) {
        for (i = 0; i < 2; i++) { down(0, atof(v[3]), atof(v[4])); usleep(60000); up(0); usleep(90000); }
        return 0;
    }
    for (i = 0; i < 8; i++) a[i] = atof(v[3 + i]);
    down(0, a[0], a[1]); usleep(30000); down(1, a[2], a[3]); usleep(30000);
    for (i = 1; i <= 20; i++) {
        for (k = 0; k < 2; k++) at(k, a[2 * k] + (a[4 + 2 * k] - a[2 * k]) * i / 20, a[2 * k + 1] + (a[5 + 2 * k] - a[2 * k + 1]) * i / 20);
        ev(EV_SYN, SYN_REPORT, 0); usleep(ms * 50);
    }
    up(1); up(0);
    return 0;
}
