// SPDX-License-Identifier: GPL-3.0-or-later
#ifndef PORTAL_LAB_ENGINE_H
#define PORTAL_LAB_ENGINE_H
#include <stdint.h>
#include <stddef.h>

enum { NSLOTS=16, TAGLEN=1024, WIDTH=32, NREPLIES=128 };
struct figure {
    uint32_t writes;
    uint8_t bytes[TAGLEN];
    uint8_t state, countdown, read_announced;
};
struct portal {
    struct figure slots[NSLOTS];
    uint8_t replies[NREPLIES][WIDTH];
    unsigned front, count;
    uint8_t tick, activated, speaker, version;
};
typedef void (*notice_fn)(const char*, ...);
void portal_init(struct portal*,uint8_t);
int put_tag(struct portal*,unsigned,const uint8_t*,notice_fn);
int take_tag(struct portal*,unsigned,notice_fn);
int portal_request(struct portal*,const uint8_t*,size_t,int,notice_fn);
int portal_next(struct portal*,uint8_t*,notice_fn);
void portal_advance(struct portal*,uint8_t*,notice_fn);
void portal_status(const struct portal*,uint8_t*);
#endif
