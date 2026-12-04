// SPDX-License-Identifier: GPL-2.0-or-later

#pragma once

#include <array>
#include <chrono>
#include <cstddef>
#include <cstdint>

namespace hydra10 {

constexpr std::size_t REPORT_SIZE = 520;
constexpr std::size_t LED_SLOTS = 126;
constexpr std::size_t KEY_COUNT = 68;
constexpr std::uint8_t REPORT_ID = 0x06;
constexpr std::uint8_t CMD_DIRECT = 0x08;
constexpr std::uint8_t CMD_INFO = 0x82;

struct Rgb
{
    std::uint8_t r = 0;
    std::uint8_t g = 0;
    std::uint8_t b = 0;
};

using Frame = std::array<std::uint8_t, REPORT_SIZE>;
using Colors = std::array<Rgb, KEY_COUNT>;
using LedIndices = std::array<std::uint8_t, KEY_COUNT>;

Frame build_direct_frame(const Colors& colors, const LedIndices& led_indices);
Frame build_zero_frame();
Frame build_info_query();
bool is_direct_frame(const Frame& frame);
bool is_zero_frame(const Frame& frame);
bool should_send_keepalive(bool direct_mode, std::chrono::milliseconds since_last_update);

} // namespace hydra10
