// SPDX-License-Identifier: GPL-2.0-or-later

#include "Hydra10Controller.h"

#include <utility>

Hydra10Controller::Hydra10Controller(hid_device* device, std::string path)
    : dev(device), device_path(std::move(path))
{
}

Hydra10Controller::~Hydra10Controller()
{
    close();
}

bool Hydra10Controller::is_open() const
{
    std::lock_guard<std::mutex> lock(io_mutex);
    return dev != nullptr;
}

std::string Hydra10Controller::path() const
{
    std::lock_guard<std::mutex> lock(io_mutex);
    return device_path;
}

std::string Hydra10Controller::name()
{
    return "Portronics Hydra 10";
}

bool Hydra10Controller::open(const std::string& new_path)
{
    std::lock_guard<std::mutex> lock(io_mutex);

    if (dev)
    {
        hid_close(dev);
        dev = nullptr;
    }

    dev = hid_open_path(new_path.c_str());
    if (dev)
    {
        device_path = new_path;
    }
    return dev != nullptr;
}

void Hydra10Controller::close()
{
    std::lock_guard<std::mutex> lock(io_mutex);
    if (dev)
    {
        hid_close(dev);
        dev = nullptr;
    }
}

bool Hydra10Controller::send_frame(const hydra10::Frame& frame)
{
    std::lock_guard<std::mutex> lock(io_mutex);
    if (!dev)
    {
        return false;
    }

    const int result = hid_send_feature_report(dev, frame.data(), frame.size());
    if (result < 0)
    {
        hid_close(dev);
        dev = nullptr;
        return false;
    }
    return true;
}

bool Hydra10Controller::send_colors(const hydra10::Colors& colors,
                                    const hydra10::LedIndices& led_indices)
{
    return send_frame(hydra10::build_direct_frame(colors, led_indices));
}

bool Hydra10Controller::send_zero(const hydra10::LedIndices& led_indices)
{
    (void)led_indices;
    return send_frame(hydra10::build_zero_frame());
}

bool Hydra10Controller::query_info(hydra10::Frame& response)
{
    std::lock_guard<std::mutex> lock(io_mutex);
    if (!dev)
    {
        return false;
    }

    hydra10::Frame query = hydra10::build_info_query();
    if (hid_send_feature_report(dev, query.data(), query.size()) < 0)
    {
        hid_close(dev);
        dev = nullptr;
        return false;
    }

    response.fill(0);
    response[0] = hydra10::REPORT_ID;
    const int result = hid_get_feature_report(dev, response.data(), response.size());
    if (result < 0)
    {
        hid_close(dev);
        dev = nullptr;
        return false;
    }
    return true;
}
