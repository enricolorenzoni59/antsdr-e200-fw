// SPDX-License-Identifier: GPL-3.0-or-later
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <inttypes.h>
#include <iio/iio.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define MONITOR_ID 0x45325201u
#define REG_ID 0x80003000u
#define REG_SNAPSHOT 0x80003004u
#define REG_SEQUENCE 0x80003008u
#define REG_COUNTER0 0x80003010u

static const char *const counter_names[] = {
    "rx1_pairs", "rx2_pairs", "rx1_i_rail", "rx1_q_rail",
    "rx2_i_rail", "rx2_q_rail", "dma_accepted", "dma_rejected",
    "dma_active_rejected",
};

#define COUNTERS (sizeof(counter_names) / sizeof(counter_names[0]))

static int read_snapshot(struct iio_device *device)
{
    uint32_t before, sequence, after, busy, values[COUNTERS];
    int err = iio_device_reg_read(device, REG_SEQUENCE, &before);
    if (err)
        return err;
    err = iio_device_reg_write(device, REG_SNAPSHOT, 1);
    if (err)
        return err;

    for (unsigned int retry = 0; retry < 20; retry++) {
        err = iio_device_reg_read(device, REG_SNAPSHOT, &busy);
        if (err)
            return err;
        err = iio_device_reg_read(device, REG_SEQUENCE, &sequence);
        if (err)
            return err;
        if (!busy && sequence != before)
            break;
        const struct timespec delay = { .tv_nsec = 10000000 };
        nanosleep(&delay, NULL);
    }
    if (busy || sequence == before)
        return -ETIMEDOUT;
    if (sequence != before + 1u)
        return -EAGAIN;

    for (size_t i = 0; i < COUNTERS; i++) {
        err = iio_device_reg_read(device, REG_COUNTER0 + 4u * (uint32_t)i, &values[i]);
        if (err)
            return err;
    }
    err = iio_device_reg_read(device, REG_SEQUENCE, &after);
    if (err)
        return err;
    if (sequence != after)
        return -EAGAIN;

    printf("{\"sequence\":%" PRIu32, sequence);
    for (size_t i = 0; i < COUNTERS; i++)
        printf(",\"%s\":%" PRIu32, counter_names[i], values[i]);
    puts("}");
    return fflush(stdout) == EOF ? -EIO : 0;
}

int main(int argc, char *argv[])
{
    if (argc < 2 || argc > 3) {
        fprintf(stderr, "Usage: %s URI [INTERVAL_SECONDS]\n", argv[0]);
        return EXIT_FAILURE;
    }

    long interval = 0;
    if (argc == 3) {
        char *end;
        errno = 0;
        interval = strtol(argv[2], &end, 10);
        if (errno || end == argv[2] || *end || interval < 1 || interval > 30) {
            fputs("INTERVAL_SECONDS must be between 1 and 30\n", stderr);
            return EXIT_FAILURE;
        }
    }

    struct iio_context *context = iio_create_context(NULL, argv[1]);
    int err = iio_err(context);
    if (err || !context) {
        fprintf(stderr, "Open IIO context: %s\n", strerror(err ? -err : ENODEV));
        return EXIT_FAILURE;
    }

    struct iio_device *device = iio_context_find_device(context, "cf-ad9361-lpc");
    uint32_t id;
    err = device ? iio_device_reg_read(device, REG_ID, &id) : -ENODEV;
    if (!err && id != MONITOR_ID) {
        fprintf(stderr, "RX counter ABI 1 unavailable (ID 0x%08" PRIx32 ")\n", id);
        iio_context_destroy(context);
        return EXIT_FAILURE;
    }

    const struct timespec delay = { .tv_sec = interval };
    while (!err) {
        err = read_snapshot(device);
        if (err || !interval)
            break;
        nanosleep(&delay, NULL);
    }
    if (err)
        fprintf(stderr, "Read RX counters: %s\n", strerror(-err));
    iio_context_destroy(context);
    return err ? EXIT_FAILURE : EXIT_SUCCESS;
}
