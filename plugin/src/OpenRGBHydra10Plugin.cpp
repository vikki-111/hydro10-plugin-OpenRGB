#include "OpenRGBHydra10Plugin.h"

#include "Hydra10PluginWidget.h"

#include <QAction>
#include <QMenu>
#include <QString>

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
    widget = nullptr;
    plugin_api = nullptr;
}

void OpenRGBHydra10Plugin::ScanForDevice()
{
    if (!widget)
    {
        return;
    }

    widget->SetStatus(
        "Hydra 10 not connected",
        "Switch the keyboard to Wired mode and connect the USB-C cable.");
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
