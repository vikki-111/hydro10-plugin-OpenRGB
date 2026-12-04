#include "OpenRGBHydra10Plugin.h"

#include "Hydra10Controller.h"
#include "Hydra10Device.h"
#include "Hydra10PluginWidget.h"
#include "RGBController_Hydra10.h"

#include <hidapi/hidapi.h>

#include <QAction>
#include <QMenu>
#include <QString>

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

    if (!controller)
    {
        RegisterController(device->path);
        return;
    }

    if (controller->path() != device->path || !controller->is_connected())
    {
        controller->reconnect(device->path);
    }

    if (widget)
    {
        if (controller->is_connected())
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

    controller = new RGBController_Hydra10(hid_controller);
    plugin_api->RegisterVirtualRGBControllerInThread(controller);

    if (widget)
    {
        widget->SetStatus("Hydra 10 connected · 68 LEDs", QString::fromStdString(detail));
    }
}

void OpenRGBHydra10Plugin::UnregisterController()
{
    if (controller)
    {
        if (plugin_api)
        {
            plugin_api->UnregisterVirtualRGBController(controller);
        }
        delete controller;
        controller = nullptr;
    }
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
