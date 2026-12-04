// SPDX-License-Identifier: GPL-2.0-or-later

#include "Hydra10VirtualDevice.h"

#include "Hydra10Layout.h"
#include "RGBControllerInterface.h"

namespace {
constexpr int HYDRA10_MODE_OFF_INDEX = 0;
}

Hydra10VirtualDevice::Hydra10VirtualDevice(Hydra10Controller* controller_ptr)
    : controller(controller_ptr)
{
    last_update_time = std::chrono::steady_clock::now();
}

Hydra10VirtualDevice::~Hydra10VirtualDevice()
{
    stop_keepalive();
    delete controller;
    controller = nullptr;
}

void Hydra10VirtualDevice::set_interface(RGBControllerInterface* new_interface)
{
    interface = new_interface;
    last_update_time = std::chrono::steady_clock::now();
}

bool Hydra10VirtualDevice::is_connected() const
{
    return controller && controller->is_open();
}

std::string Hydra10VirtualDevice::path() const
{
    return controller ? controller->path() : std::string();
}

bool Hydra10VirtualDevice::reconnect(const std::string& new_path)
{
    if (!controller || !controller->open(new_path))
    {
        return false;
    }

    last_update_time = std::chrono::steady_clock::now();
    if (direct_mode_active())
    {
        send_current_colors();
    }
    return true;
}

void Hydra10VirtualDevice::start_keepalive()
{
    if (keepalive_thread)
    {
        return;
    }

    keepalive_run = true;
    keepalive_thread = new std::thread(&Hydra10VirtualDevice::keepalive_loop, this);
}

void Hydra10VirtualDevice::stop_keepalive()
{
    keepalive_run = false;
    if (keepalive_thread)
    {
        keepalive_thread->join();
        delete keepalive_thread;
        keepalive_thread = nullptr;
    }
}

bool Hydra10VirtualDevice::direct_mode_active() const
{
    if (!interface)
    {
        return true;
    }
    return interface->GetActiveMode() != HYDRA10_MODE_OFF_INDEX;
}

void Hydra10VirtualDevice::send_current_colors()
{
    if (!controller || !interface)
    {
        return;
    }

    RGBColor* source = interface->GetColorsPointer();
    if (!source)
    {
        return;
    }

    hydra10::Colors frame_colors{};
    for (std::size_t index = 0; index < hydra10::KEY_COUNT; ++index)
    {
        frame_colors[index].r = RGBGetRValue(source[index]);
        frame_colors[index].g = RGBGetGValue(source[index]);
        frame_colors[index].b = RGBGetBValue(source[index]);
    }

    controller->send_colors(frame_colors, hydra10::LED_INDICES);
    last_update_time = std::chrono::steady_clock::now();
}

void Hydra10VirtualDevice::send_off_frame()
{
    if (!controller)
    {
        return;
    }

    controller->send_zero(hydra10::LED_INDICES);
    last_update_time = std::chrono::steady_clock::now();
}

void Hydra10VirtualDevice::keepalive_loop()
{
    while (keepalive_run.load())
    {
        const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::steady_clock::now() - last_update_time);

        if (direct_mode_active() && elapsed > std::chrono::seconds(1))
        {
            send_current_colors();
        }

        std::this_thread::sleep_for(std::chrono::milliseconds(500));
    }
}

void Hydra10VirtualDevice::UpdateLEDs(void* object)
{
    static_cast<Hydra10VirtualDevice*>(object)->send_current_colors();
}

void Hydra10VirtualDevice::UpdateZoneLEDs(void* object, int zone)
{
    (void)zone;
    static_cast<Hydra10VirtualDevice*>(object)->send_current_colors();
}

void Hydra10VirtualDevice::UpdateSingleLED(void* object, int led)
{
    (void)led;
    static_cast<Hydra10VirtualDevice*>(object)->send_current_colors();
}

void Hydra10VirtualDevice::UpdateMode(void* object)
{
    auto* device = static_cast<Hydra10VirtualDevice*>(object);
    if (device->direct_mode_active())
    {
        device->send_current_colors();
    }
    else
    {
        device->send_off_frame();
    }
}

void Hydra10VirtualDevice::SaveMode(void* object)
{
    (void)object;
}

void Hydra10VirtualDevice::UpdateZoneMode(void* object, int zone)
{
    (void)zone;
    UpdateMode(object);
}

void Hydra10VirtualDevice::ConfigureZone(void* object, int zone)
{
    (void)object;
    (void)zone;
}
