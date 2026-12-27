// Prints what the Flipper Zero firmware would send for "protocol address command sends" lines on standard input.
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "infrared.h"
#include "infrared_i.h"
int main(void) {
    char name[32]; unsigned a, c; int sends;
    while(scanf("%31s %x %x %d", name, &a, &c, &sends) == 4) {
        InfraredMessage m = {.protocol = infrared_get_protocol_by_name(name), .address = a, .command = c};
        if(!infrared_is_protocol_valid(m.protocol)) { puts("unknown"); continue; }
        InfraredEncoderHandler* h = infrared_alloc_encoder();
        infrared_reset_encoder(h, &m);
        int least = infrared_get_protocol_min_repeat_count(m.protocol), left = sends > least ? sends : least;
        bool last = false; unsigned long sum = 0;
        printf("%u", (unsigned)infrared_get_protocol_frequency(m.protocol));
        while(left > 0) {
            uint32_t us; bool level; InfraredStatus s = infrared_encode(h, &us, &level);
            if(s == InfraredStatusError) break;
            if(s == InfraredStatusDone) left--;
            if(level != last) { if(last || sum) { if(last) printf(" %lu", sum); else if(sum && ftell(stdout) >= -1) printf(" -%lu", sum); } sum = 0; last = level; }
            sum += us;
        }
        if(last) printf(" %lu", sum);
        puts("");
        infrared_free_encoder(h);
    }
}
