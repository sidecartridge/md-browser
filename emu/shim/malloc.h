/* newlib's malloc.h: mallinfo() feeds the heap figures of debug builds. They
 * are zeros here: free memory is only measured on the device. */
#pragma once
#include <stdlib.h>

struct mallinfo {
  int arena, ordblks, smblks, hblks, hblkhd, usmblks, fsmblks, uordblks,
      fordblks, keepcost;
};
static inline struct mallinfo mallinfo(void) {
  struct mallinfo info = {0};
  return info;
}
