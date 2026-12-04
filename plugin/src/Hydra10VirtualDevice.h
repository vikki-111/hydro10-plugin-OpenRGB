// SPDX-License-Identifier: GPL-2.0-or-later

#pragma once

#include <atomic>
#include <chrono>
#include <string>
#include <thread>

#include "Hydra10Controller.h"

class RGBControllerInterface;

class Hydra10VirtualDevice
{
public:
    explicit Hydra10VirtualDevice(Hydra10Controller* controller);
    ~Hydra10VirtualDevice();

    Hydra10VirtualDevice(const Hydra10VirtualDevice&) = delete;
    Hydra10VirtualDevice& operator=(const Hydra10VirtualDevice&) = delete;

    void set_interface(RGBControllerInterface* interface);
    bool is_connected() const;
    std::string path() const;
    bool reconnect(const std::string& path);

    void start_keepalive();
    void stop_keepalive();

    static void UpdateLEDs(void* object);
    static void UpdateZoneLEDs(void* object, int zone);
    static void UpdateSingleLED(void* object, int led);
    static void UpdateMode(void* object);
    static void SaveMode(void* object);
    static void UpdateZoneMode(void* object, int zone);
    static void ConfigureZone(void* object, int zone);

private:
    void send_current_colors();
    void send_off_frame();
    void keepalive_loop();
    bool direct_mode_active() const;

    Hydra10Controller* controller = nullptr;
    RGBControllerInterface* interface = nullptr;
    std::atomic<bool> keepalive_run{false};
    std::thread* keepalive_thread = nullptr;
    std::chrono::steady_clock::time_point last_update_time;
};
