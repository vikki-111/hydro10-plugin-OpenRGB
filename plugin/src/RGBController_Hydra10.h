#pragma once

#include <atomic>
#include <chrono>
#include <string>
#include <thread>

#include "Hydra10Controller.h"
#include "Hydra10Layout.h"
#include "RGBController.h"

class RGBController_Hydra10 : public RGBController
{
public:
    explicit RGBController_Hydra10(Hydra10Controller* controller_ptr);
    ~RGBController_Hydra10() override;

    void SetupZones();

    void DeviceUpdateLEDs() override;
    void DeviceUpdateZoneLEDs(int zone) override;
    void DeviceUpdateSingleLED(int led) override;
    void DeviceUpdateMode() override;

    bool reconnect(const std::string& path);
    bool is_connected() const;
    std::string path() const;

private:
    void KeepaliveThreadFunction();

    Hydra10Controller* controller = nullptr;
    std::atomic<bool> keepalive_thread_run{false};
    std::thread* keepalive_thread = nullptr;
    std::chrono::steady_clock::time_point last_update_time;
};
