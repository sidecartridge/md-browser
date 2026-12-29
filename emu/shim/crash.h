/* fatfs-sdk's crash.h: its hard fault handler keeps a crash in RAM across a
 * reset. A crash here stops Hatari instead, so no earlier run left one. */
#pragma once
#include <stdbool.h>
#include <stddef.h>

typedef struct {
  int unused;
} crash_info_t;

static inline void crash_handler_init(void) {}
static inline const crash_info_t *crash_handler_get_info(void) { return NULL; }
static inline int dump_crash_info(const crash_info_t *info, int next, char *buf,
                                  size_t size) {
  (void)info;
  (void)next;
  (void)buf;
  (void)size;
  return 0;
}
