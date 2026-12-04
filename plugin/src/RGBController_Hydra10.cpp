#include "RGBController_Hydra10.h"

#include <algorithm>

namespace {
constexpr unsigned int HYDRA10_MODE_OFF = 0;
constexpr unsigned int HYDRA10_MODE_DIRECT = 1;
}

RGBController_Hydra10::RGBController_Hydra10(Hydra10Controller* controller_ptr)
    : controller(controller_ptr)
{
    name = controller->name();
    type = DEVICE_TYPE_KEYBOARD;
    vendor = "Portronics";
    description = "Portronics Hydra 10";
    location = "HID: " + controller->path();
    serial = "";

    mode off;
    off.name = "Off";
    off.value = HYDRA10_MODE_OFF;
    off.flags = 0;
    off.color_mode = MODE_COLORS_NONE;
    modes.push_back(off);

    mode direct;
    direct.name = "Direct";
    direct.value = HYDRA10_MODE_DIRECT;
    direct.flags = MODE_FLAG_HAS_PER_LED_COLOR;
    direct.color_mode = MODE_COLORS_PER_LED;
    modes.push_back(direct);

    active_mode = HYDRA10_MODE_DIRECT;
    SetupZones();

    last_update_time = std::chrono::steady_clock::now();
    keepalive_thread_run = true;
    keepalive_thread = new std::thread(&RGBController_Hydra10::KeepaliveThreadFunction, this);
}

RGBController_Hydra10::~RGBController_Hydra10()
{
    keepalive_thread_run = false;
    if (keepalive_thread)
    {
        keepalive_thread->join();
        delete keepalive_thread;
        keepalive_thread = nullptr;
    }
    delete controller;
    controller = nullptr;
}

void RGBController_Hydra10::SetupZones()
{
    zone new_zone;
    new_zone.name = ZONE_EN_KEYBOARD;
    new_zone.type = ZONE_TYPE_MATRIX;
    new_zone.matrix_map.height = hydra10::MATRIX_HEIGHT;
    new_zone.matrix_map.width = hydra10::MATRIX_WIDTH;
    new_zone.matrix_map.map.assign(hydra10::MATRIX.begin(), hydra10::MATRIX.end());
    new_zone.leds_count = hydra10::KEY_COUNT;
    new_zone.leds_min = hydra10::KEY_COUNT;
    new_zone.leds_max = hydra10::KEY_COUNT;

    leds.resize(hydra10::KEY_COUNT);
    for (std::size_t index = 0; index < hydra10::KEY_COUNT; ++index)
    {
        leds[index].name = hydra10::KEYS[index].name;
        leds[index].value = 0;
    }

    zones.push_back(new_zone);
    SetupColors();
}

void RGBController_Hydra10::DeviceUpdateLEDs()
{
    hydra10::Colors frame_colors{};
    const std::size_t count = std::min<std::size_t>(colors.size(), hydra10::KEY_COUNT);

    for (std::size_t index = 0; index < count; ++index)
    {
        frame_colors[index].r = RGBGetRValue(colors[index]);
        frame_colors[index].g = RGBGetGValue(colors[index]);
        frame_colors[index].b = RGBGetBValue(colors[index]);
    }

    controller->send_colors(frame_colors, hydra10::LED_INDICES);
    last_update_time = std::chrono::steady_clock::now();
}

void RGBController_Hydra10::DeviceUpdateZoneLEDs(int)
{
    DeviceUpdateLEDs();
}

void RGBController_Hydra10::DeviceUpdateSingleLED(int)
{
    DeviceUpdateLEDs();
}

void RGBController_Hydra10::DeviceUpdateMode()
{
    const bool off_mode =
        active_mode >= 0 &&
        active_mode < static_cast<int>(modes.size()) &&
        modes[active_mode].value == HYDRA10_MODE_OFF;

    if (off_mode)
    {
        controller->send_zero(hydra10::LED_INDICES);
        last_update_time = std::chrono::steady_clock::now();
    }
    else
    {
        DeviceUpdateLEDs();
    }
}

bool RGBController_Hydra10::reconnect(const std::string& new_path)
{
    if (!controller->open(new_path))
    {
        return false;
    }

    location = "HID: " + new_path;
    return true;
}

bool RGBController_Hydra10::is_connected() const
{
    return controller->is_open();
}

std::string RGBController_Hydra10::path() const
{
    return controller->path();
}

void RGBController_Hydra10::KeepaliveThreadFunction()
{
    while (keepalive_thread_run.load())
    {
        const bool direct_mode =
            active_mode >= 0 &&
            active_mode < static_cast<int>(modes.size()) &&
            modes[active_mode].value == HYDRA10_MODE_DIRECT;

        const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::steady_clock::now() - last_update_time);

        if (hydra10::should_send_keepalive(direct_mode, elapsed))
        {
            DeviceUpdateLEDs();
        }

        std::this_thread::sleep_for(std::chrono::milliseconds(500));
    }
}
