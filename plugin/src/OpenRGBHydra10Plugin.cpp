// SPDX-License-Identifier: GPL-2.0-or-later

#include "OpenRGBHydra10Plugin.h"

#include "Hydra10Controller.h"
#include "Hydra10Device.h"
#include "Hydra10Layout.h"
#include "Hydra10PluginWidget.h"
#include "Hydra10VirtualDevice.h"
#include "RGBControllerInterface.h"

#include <hidapi/hidapi.h>

#include <QAction>
#include <QMenu>
#include <QString>

#include <cstddef>
#include <iomanip>
#include <sstream>
#include <string>

namespace {

std::string hex_prefix(const hydra10::Frame& frame, std::size_t count)
{
    std::ostringstream output;
    for (std::size_t index = 0; index < count; ++index)
    {
        if (index != 0)
        {
            output << ' ';
        }
        output << std::hex << std::setw(2) << std::setfill('0')
               << static_cast<int>(frame[index]);
    }
    return output.str();
}

} // namespace

OpenRGBHydra10Plugin::OpenRGBHydra10Plugin() = default;
OpenRGBHydra10Plugin::~OpenRGBHydra10Plugin() = default;

OpenRGBPluginInfo OpenRGBHydra10Plugin::GetPluginInfo()
{
    OpenRGBPluginInfo info;
    info.Name = "Portronics Hydra 10";
    info.Description = "Per-key RGB control for the Portronics Hydra 10 over wired USB.";
    info.Version = "0.1.0";
    info.Commit = "dev";
    info.URL = "";
    info.Location = OPENRGB_PLUGIN_LOCATION_TOP;
    info.Label = "Hydra 10";
    info.ProtocolVersion = OPENRGB_PLUGIN_API_VERSION;
    return info;
}

unsigned int OpenRGBHydra10Plugin::GetPluginAPIVersion()
{
    return OPENRGB_PLUGIN_API_VERSION;
}

void OpenRGBHydra10Plugin::Load(OpenRGBPluginAPIInterface* plugin_api_ptr)
{
    plugin_api = plugin_api_ptr;

    scan_timer = new QTimer(this);
    scan_timer->setInterval(2000);
    connect(scan_timer, &QTimer::timeout, this, &OpenRGBHydra10Plugin::ScanForDevice);
    scan_timer->start();

    ScanForDevice();
}

QWidget* OpenRGBHydra10Plugin::GetWidget()
{
    if (!widget)
    {
        widget = new Hydra10PluginWidget();
        widget->SetRescanCallback([this]() { ScanForDevice(); });
    }
    return widget;
}

QMenu* OpenRGBHydra10Plugin::GetTrayMenu()
{
    auto* menu = new QMenu("Hydra 10");
    auto* rescan = menu->addAction("Rescan");
    connect(rescan, &QAction::triggered, this, [this]() { ScanForDevice(); });
    return menu;
}

void OpenRGBHydra10Plugin::Unload()
{
    if (scan_timer)
    {
        scan_timer->stop();
        delete scan_timer;
        scan_timer = nullptr;
    }

    UnregisterController();

    widget = nullptr;
    plugin_api = nullptr;
}

void OpenRGBHydra10Plugin::ScanForDevice()
{
    if (!plugin_api)
    {
        return;
    }

    const auto device = find_hydra10();
    if (!device)
    {
        if (widget)
        {
            widget->SetStatus(
                "Hydra 10 not connected",
                "Switch the keyboard to Wired mode and connect the USB-C cable.");
        }
        return;
    }

    if (!virtual_device)
    {
        RegisterController(device->path);
        return;
    }

    if (virtual_device->path() != device->path || !virtual_device->is_connected())
    {
        virtual_device->reconnect(device->path);
    }

    if (widget)
    {
        if (virtual_device->is_connected())
        {
            widget->SetStatus(
                "Hydra 10 connected · 68 LEDs",
                QString::fromStdString(device->path));
        }
        else
        {
            widget->SetStatus(
                "Hydra 10 reconnect failed",
                "Check the cable and the hidraw permissions. Run the udev installer if needed.");
        }
    }
}

void OpenRGBHydra10Plugin::RegisterController(const std::string& path)
{
    hid_device* device = hid_open_path(path.c_str());
    if (!device)
    {
        if (widget)
        {
            widget->SetStatus(
                "Hydra 10 found, open failed",
                "Check hidraw permissions. Run: sudo scripts/install_udev.sh");
        }
        return;
    }

    auto* hid_controller = new Hydra10Controller(device, path);

    hydra10::Frame info{};
    std::string detail = path + "\n68 LEDs · Modes: Direct, Off";
    if (hid_controller->query_info(info))
    {
        detail += "\nInfo: " + hex_prefix(info, 32);
    }

    auto* new_virtual_device = new Hydra10VirtualDevice(hid_controller);

    RGBController_Setup setup;
    setup.name = "Portronics Hydra 10";
    setup.vendor = "Portronics";
    setup.description = "68-key tri-mode mechanical keyboard";
    setup.location = "HID: " + path;
    setup.serial = "";
    setup.version = "0.1.0";
    setup.type = DEVICE_TYPE_KEYBOARD;
    setup.flags = CONTROLLER_FLAG_VIRTUAL;
    setup.active_mode = 1;
    setup.object_ptr = new_virtual_device;

    mode off_mode;
    off_mode.name = "Off";
    off_mode.value = 0;
    off_mode.flags = 0;
    off_mode.color_mode = MODE_COLORS_NONE;
    setup.modes.push_back(off_mode);

    mode direct_mode;
    direct_mode.name = "Direct";
    direct_mode.value = 1;
    direct_mode.flags = MODE_FLAG_HAS_PER_LED_COLOR;
    direct_mode.color_mode = MODE_COLORS_PER_LED;
    setup.modes.push_back(direct_mode);

    zone keyboard_zone;
    keyboard_zone.name = ZONE_EN_KEYBOARD;
    keyboard_zone.type = ZONE_TYPE_MATRIX;
    keyboard_zone.leds_count = hydra10::KEY_COUNT;
    keyboard_zone.leds_min = hydra10::KEY_COUNT;
    keyboard_zone.leds_max = hydra10::KEY_COUNT;
    keyboard_zone.start_idx = 0;
    keyboard_zone.active_mode = -1;
    keyboard_zone.flags = 0;
    keyboard_zone.matrix_map.height = hydra10::MATRIX_HEIGHT;
    keyboard_zone.matrix_map.width = hydra10::MATRIX_WIDTH;
    keyboard_zone.matrix_map.map.assign(hydra10::MATRIX.begin(), hydra10::MATRIX.end());
    setup.zones.push_back(keyboard_zone);

    setup.leds.resize(hydra10::KEY_COUNT);
    for (std::size_t index = 0; index < hydra10::KEY_COUNT; ++index)
    {
        setup.leds[index].name = hydra10::KEYS[index].name;
        setup.leds[index].value = 0;
    }

    setup.DeviceConfigureZone = &Hydra10VirtualDevice::ConfigureZone;
    setup.DeviceUpdateLEDs = &Hydra10VirtualDevice::UpdateLEDs;
    setup.DeviceUpdateZoneLEDs = &Hydra10VirtualDevice::UpdateZoneLEDs;
    setup.DeviceUpdateSingleLED = &Hydra10VirtualDevice::UpdateSingleLED;
    setup.DeviceUpdateMode = &Hydra10VirtualDevice::UpdateMode;
    setup.DeviceSaveMode = &Hydra10VirtualDevice::SaveMode;
    setup.DeviceUpdateZoneMode = &Hydra10VirtualDevice::UpdateZoneMode;
    setup.DeviceUpdateDeviceSpecificConfiguration = nullptr;
    setup.DeviceUpdateDeviceSpecificZoneConfiguration = nullptr;

    controller = plugin_api->CreateVirtualRGBController(&setup);
    if (!controller)
    {
        delete new_virtual_device;
        if (widget)
        {
            widget->SetStatus(
                "Hydra 10 controller creation failed",
                "OpenRGB could not create the virtual controller. Check the OpenRGB log.");
        }
        return;
    }

    virtual_device = new_virtual_device;
    virtual_device->set_interface(controller);
    plugin_api->RegisterVirtualRGBControllerInThread(controller);
    virtual_device->start_keepalive();

    if (widget)
    {
        widget->SetStatus("Hydra 10 connected · 68 LEDs", QString::fromStdString(detail));
    }
}

void OpenRGBHydra10Plugin::UnregisterController()
{
    if (virtual_device)
    {
        virtual_device->stop_keepalive();
    }

    if (controller)
    {
        if (plugin_api)
        {
            plugin_api->UnregisterVirtualRGBController(controller);
            plugin_api->DeleteVirtualRGBController(controller);
        }
        controller = nullptr;
    }

    delete virtual_device;
    virtual_device = nullptr;
}

void OpenRGBHydra10Plugin::OnProfileAboutToLoad() {}

void OpenRGBHydra10Plugin::OnProfileLoad(nlohmann::json) {}

nlohmann::json OpenRGBHydra10Plugin::OnProfileSave()
{
    return nlohmann::json::object();
}

unsigned char* OpenRGBHydra10Plugin::OnSDKCommand(unsigned int, unsigned char*,
                                                  unsigned int* pkt_size)
{
    if (pkt_size)
    {
        *pkt_size = 0;
    }
    return nullptr;
}

void OpenRGBHydra10Plugin::ProfileManagerUpdated(unsigned int) {}
void OpenRGBHydra10Plugin::ResourceManagerUpdated(unsigned int) {}
void OpenRGBHydra10Plugin::SettingsManagerUpdated(unsigned int) {}
