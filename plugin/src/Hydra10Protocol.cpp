// SPDX-License-Identifier: GPL-2.0-or-later

#include "Hydra10Protocol.h"

namespace hydra10 {

namespace {

Frame make_header(std::uint8_t command, std::uint16_t length)
{
    Frame frame{};
    frame[0] = REPORT_ID;
    frame[1] = command;
    frame[2] = 0x00;
    frame[3] = 0x00;
    frame[4] = 0x01;
    frame[5] = 0x00;
    frame[6] = static_cast<std::uint8_t>(length & 0xFF);
    frame[7] = static_cast<std::uint8_t>((length >> 8) & 0xFF);
    return frame;
}

} // namespace

Frame build_direct_frame(const Colors& colors, const LedIndices& led_indices)
{
    Frame frame = make_header(CMD_DIRECT, 0x017A);

    for (std::size_t index = 0; index < KEY_COUNT; ++index)
    {
        const std::size_t offset = 8 + static_cast<std::size_t>(led_indices[index]) * 3;
        if (offset + 2 >= frame.size())
        {
            continue;
        }

        frame[offset]     = colors[index].r;
        frame[offset + 1] = colors[index].g;
        frame[offset + 2] = colors[index].b;
    }

    return frame;
}

Frame build_zero_frame()
{
    return build_direct_frame(Colors{}, LedIndices{});
}

Frame build_info_query()
{
    Frame frame{};
    frame[0] = REPORT_ID;
    frame[1] = CMD_INFO;
    frame[2] = 0x01;
    frame[3] = 0x00;
    frame[4] = 0x01;
    frame[5] = 0x00;
    frame[6] = 0x06;
    return frame;
}

bool is_direct_frame(const Frame& frame)
{
    return frame[0] == REPORT_ID && frame[1] == CMD_DIRECT;
}

bool is_zero_frame(const Frame& frame)
{
    if (!is_direct_frame(frame))
    {
        return false;
    }

    for (std::size_t index = 8; index < frame.size(); ++index)
    {
        if (frame[index] != 0)
        {
            return false;
        }
    }

    return true;
}

bool should_send_keepalive(bool direct_mode, std::chrono::milliseconds since_last_update)
{
    return direct_mode && since_last_update > std::chrono::seconds(1);
}

} // namespace hydra10
