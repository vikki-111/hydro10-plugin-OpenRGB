// SPDX-License-Identifier: GPL-2.0-or-later

#pragma once

#include <hidapi/hidapi.h>

#include <mutex>
#include <string>

#include "Hydra10Protocol.h"

class Hydra10Controller
{
public:
    Hydra10Controller(hid_device* device, std::string path);
    ~Hydra10Controller();

    Hydra10Controller(const Hydra10Controller&) = delete;
    Hydra10Controller& operator=(const Hydra10Controller&) = delete;

    bool is_open() const;
    std::string path() const;
    static std::string name();

    bool open(const std::string& new_path);
    void close();

    bool send_frame(const hydra10::Frame& frame);
    bool send_colors(const hydra10::Colors& colors, const hydra10::LedIndices& led_indices);
    bool send_zero(const hydra10::LedIndices& led_indices);
    bool query_info(hydra10::Frame& response);

private:
    mutable std::mutex io_mutex;
    hid_device* dev = nullptr;
    std::string device_path;
};
