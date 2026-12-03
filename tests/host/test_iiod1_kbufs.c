/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Compile the actual prepared ops.c legacy SET BUFFERS_COUNT helpers and
 * check them with real loopback TCP connections. libiio 0.x clients send
 * SET on their context socket and OPEN on a separate device socket. */
#include <arpa/inet.h>
#include <assert.h>
#include <errno.h>
#include <netinet/in.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/queue.h>
#include <sys/socket.h>
#include <unistd.h>

struct iio_device { int id; };

#define E200_KBUFS_SLOTS 4
struct parser_pdata {
    int fd_in;
    bool fd_in_is_socket;
    struct {
        const struct iio_device *dev;
        unsigned int count;
        unsigned long seq;
    } e200_kbufs[E200_KBUFS_SLOTS];
    SLIST_ENTRY(parser_pdata) e200_kbufs_entry;
    bool e200_kbufs_listed;
    bool e200_peer_valid;
    unsigned char e200_peer[16];
};

#include "actual-kbufs.inc"

static int listener(struct sockaddr_in *addr)
{
    socklen_t len = sizeof(*addr);
    int fd = socket(AF_INET, SOCK_STREAM, 0);

    assert(fd >= 0);
    memset(addr, 0, sizeof(*addr));
    addr->sin_family = AF_INET;
    addr->sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    assert(!bind(fd, (struct sockaddr *)addr, sizeof(*addr)));
    assert(!listen(fd, 8));
    assert(!getsockname(fd, (struct sockaddr *)addr, &len));
    return fd;
}

/* One accepted iiod connection; the client end is left open. */
static void connection(int lfd, const struct sockaddr_in *addr, struct parser_pdata *pdata)
{
    int client = socket(AF_INET, SOCK_STREAM, 0);

    assert(client >= 0);
    assert(!connect(client, (const struct sockaddr *)addr, sizeof(*addr)));
    memset(pdata, 0, sizeof(*pdata));
    pdata->fd_in = accept(lfd, NULL, NULL);
    assert(pdata->fd_in >= 0);
    pdata->fd_in_is_socket = true;
}

static int set(struct parser_pdata *pdata, const struct iio_device *dev, unsigned int count)
{
    e200_peer_init(pdata);
    return e200_kbufs_set(pdata, dev, count);
}

static unsigned int get(struct parser_pdata *pdata, const struct iio_device *dev)
{
    e200_peer_init(pdata);
    return e200_kbufs_get(pdata, dev);
}

/* What ascii_interpreter does when the connection ends. */
static void closed(struct parser_pdata *pdata)
{
    if (pdata->e200_kbufs_listed) {
        SLIST_REMOVE(&e200_kbufs_owners, pdata, parser_pdata, e200_kbufs_entry);
        pdata->e200_kbufs_listed = false;
    }
}

int main(void)
{
    static const unsigned char mapped[16] = {
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0xff, 0xff, 127, 0, 0, 1 };
    struct iio_device tx = { 1 }, rx = { 2 }, extra[3] = { { 3 }, { 4 }, { 5 } };
    struct parser_pdata ctl, devsock, other, ctl2, later, serial;
    struct sockaddr_in addr;
    int lfd = listener(&addr);

    connection(lfd, &addr, &ctl);
    connection(lfd, &addr, &devsock);

    /* Fresh: the default count. */
    assert(get(&devsock, &tx) == E200_DEFAULT_KBUFS);
    assert(devsock.e200_peer_valid && !memcmp(devsock.e200_peer, mapped, 16));

    /* SET on the context socket reaches OPEN on the device socket. */
    assert(set(&ctl, &tx, 32) == 0);
    assert(get(&ctl, &tx) == 32);
    assert(get(&devsock, &tx) == 32);
    assert(get(&devsock, &rx) == E200_DEFAULT_KBUFS);

    /* Another host does not see it. */
    connection(lfd, &addr, &other);
    e200_peer_init(&other);
    other.e200_peer[15] ^= 1;
    assert(get(&other, &tx) == E200_DEFAULT_KBUFS);

    /* A connection without a peer address keeps only its own value. */
    memset(&serial, 0, sizeof(serial));
    serial.fd_in = -1;
    assert(get(&serial, &tx) == E200_DEFAULT_KBUFS);
    assert(set(&serial, &rx, 8) == 0);
    assert(get(&serial, &rx) == 8);
    assert(get(&devsock, &rx) == E200_DEFAULT_KBUFS);
    closed(&serial);

    /* A SET on the opening connection wins; otherwise the newest SET. */
    connection(lfd, &addr, &ctl2);
    assert(set(&ctl2, &tx, 16) == 0);
    assert(get(&devsock, &tx) == 16);
    assert(set(&ctl, &tx, 64) == 0);
    assert(get(&devsock, &tx) == 64);
    assert(get(&ctl2, &tx) == 16);

    /* Values end with the connection that set them. */
    closed(&ctl);
    assert(get(&devsock, &tx) == 16);
    closed(&ctl2);
    assert(get(&devsock, &tx) == E200_DEFAULT_KBUFS);
    connection(lfd, &addr, &later);
    assert(get(&later, &tx) == E200_DEFAULT_KBUFS);

    /* Slots are per connection and limited. */
    assert(set(&later, &tx, 2) == 0);
    assert(set(&later, &tx, 3) == 0);
    assert(set(&later, &extra[0], 2) == 0);
    assert(set(&later, &extra[1], 2) == 0);
    assert(set(&later, &extra[2], 2) == 0);
    assert(set(&later, &rx, 2) == -ENOSPC);
    assert(get(&later, &tx) == 3);
    closed(&later);
    assert(SLIST_EMPTY(&e200_kbufs_owners));

    puts("legacy SET BUFFERS_COUNT helpers: ok");
    return 0;
}
