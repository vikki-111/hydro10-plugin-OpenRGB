#include "Hydra10Protocol.h"

#include <cassert>
#include <chrono>
#include <iostream>

int main()
{
    using namespace hydra10;

    static_assert(REPORT_SIZE == 520);
    static_assert(KEY_COUNT == 68);
    static_assert(LED_SLOTS == 126);

    Colors colors{};
    LedIndices leds{};
    leds[0] = 1;
    colors[0] = {0x12, 0x34, 0x56};
    leds[1] = 95;
    colors[1] = {0xAA, 0xBB, 0xCC};

    Frame frame = build_direct_frame(colors, leds);
    assert(frame.size() == 520);
    assert(frame[0] == 0x06);
    assert(frame[1] == 0x08);
    assert(frame[2] == 0x00);
    assert(frame[3] == 0x00);
    assert(frame[4] == 0x01);
    assert(frame[5] == 0x00);
    assert(frame[6] == 0x7A);
    assert(frame[7] == 0x01);
    assert(frame[8 + 1 * 3] == 0x12);
    assert(frame[8 + 1 * 3 + 1] == 0x34);
    assert(frame[8 + 1 * 3 + 2] == 0x56);
    assert(frame[8 + 95 * 3] == 0xAA);
    assert(frame[8 + 95 * 3 + 1] == 0xBB);
    assert(frame[8 + 95 * 3 + 2] == 0xCC);
    assert(frame[8] == 0x00);
    assert(frame[519] == 0x00);
    assert(is_direct_frame(frame));
    assert(!is_zero_frame(frame));

    Frame zero = build_zero_frame();
    assert(is_zero_frame(zero));

    Frame query = build_info_query();
    assert(query.size() == 520);
    assert(query[0] == 0x06);
    assert(query[1] == 0x82);
    assert(query[2] == 0x01);
    assert(query[3] == 0x00);
    assert(query[4] == 0x01);
    assert(query[5] == 0x00);
    assert(query[6] == 0x06);

    assert(should_send_keepalive(true, std::chrono::milliseconds(1001)));
    assert(!should_send_keepalive(true, std::chrono::milliseconds(999)));
    assert(!should_send_keepalive(false, std::chrono::milliseconds(5000)));

    std::cout << "protocol tests passed\n";
    return 0;
}
