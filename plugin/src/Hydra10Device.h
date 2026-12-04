// SPDX-License-Identifier: GPL-2.0-or-later

#pragma once

#include <optional>
#include <string>

struct Hydra10DeviceInfo
{
    std::string path;
    std::string product;
    int interface_number = -1;
    unsigned short usage_page = 0;
    unsigned short usage = 0;
};

bool matches_hydra10(int vid, int pid, int interface_number,
                     unsigned short usage_page, unsigned short usage,
                     const std::string& product);

std::optional<Hydra10DeviceInfo> find_hydra10();
