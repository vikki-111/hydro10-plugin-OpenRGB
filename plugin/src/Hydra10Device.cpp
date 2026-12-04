// SPDX-License-Identifier: GPL-2.0-or-later

#include "Hydra10Device.h"

#include <hidapi/hidapi.h>

#include <cctype>
#include <cstdlib>
#include <cwchar>
#include <string>

namespace {

std::string wchar_to_utf8(const wchar_t* text)
{
    if (!text)
    {
        return {};
    }

    std::mbstate_t state{};
    const wchar_t* source = text;
    const std::size_t length = std::wcsrtombs(nullptr, &source, 0, &state);
    if (length == static_cast<std::size_t>(-1))
    {
        return {};
    }

    std::string result(length, '\0');
    std::wcsrtombs(result.data(), &source, length, &state);
    return result;
}

bool product_is_hydra10(std::string product)
{
    if (product.empty())
    {
        return true;
    }

    for (char& character : product)
    {
        character = static_cast<char>(std::tolower(static_cast<unsigned char>(character)));
    }
    return product.find("hydra 10") != std::string::npos;
}

} // namespace

bool matches_hydra10(int vid, int pid, int interface_number,
                     unsigned short usage_page, unsigned short usage,
                     const std::string& product)
{
    if (vid != 0x258A || pid != 0x010C)
    {
        return false;
    }
    if (interface_number != 1)
    {
        return false;
    }
    if (!product_is_hydra10(product))
    {
        return false;
    }
    if (usage_page != 0 && usage_page != 0xFF00)
    {
        return false;
    }
    if (usage_page == 0xFF00 && usage != 0x0001)
    {
        return false;
    }
    return true;
}

std::optional<Hydra10DeviceInfo> find_hydra10()
{
    hid_device_info* devices = hid_enumerate(0x258A, 0x010C);
    std::optional<Hydra10DeviceInfo> result;

    for (hid_device_info* device = devices; device != nullptr; device = device->next)
    {
        Hydra10DeviceInfo info;
        info.path = device->path ? device->path : "";
        info.product = wchar_to_utf8(device->product_string);
        info.interface_number = device->interface_number;
        info.usage_page = device->usage_page;
        info.usage = device->usage;

        if (matches_hydra10(device->vendor_id, device->product_id,
                            info.interface_number, info.usage_page, info.usage,
                            info.product))
        {
            result = info;
            break;
        }
    }

    if (devices)
    {
        hid_free_enumeration(devices);
    }
    return result;
}
