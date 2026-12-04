#pragma once

#include <QObject>
#include <QTimer>
#include <QWidget>

#include <string>

#include "OpenRGBPluginInterface.h"

class Hydra10PluginWidget;
class RGBController_Hydra10;

class OpenRGBHydra10Plugin : public QObject, public OpenRGBPluginInterface
{
    Q_OBJECT
    Q_PLUGIN_METADATA(IID OpenRGBPluginInterface_IID)
    Q_INTERFACES(OpenRGBPluginInterface)

public:
    OpenRGBHydra10Plugin();
    ~OpenRGBHydra10Plugin() override;

    OpenRGBPluginInfo GetPluginInfo() override;
    unsigned int GetPluginAPIVersion() override;
    void Load(OpenRGBPluginAPIInterface* plugin_api_ptr) override;
    QWidget* GetWidget() override;
    QMenu* GetTrayMenu() override;
    void Unload() override;
    void OnProfileAboutToLoad() override;
    void OnProfileLoad(nlohmann::json profile_data) override;
    nlohmann::json OnProfileSave() override;
    unsigned char* OnSDKCommand(unsigned int pkt_id, unsigned char* pkt_data,
                                unsigned int* pkt_size) override;
    void ProfileManagerUpdated(unsigned int update_reason) override;
    void ResourceManagerUpdated(unsigned int update_reason) override;
    void SettingsManagerUpdated(unsigned int update_reason) override;

private:
    void ScanForDevice();
    void RegisterController(const std::string& path);
    void UnregisterController();

    OpenRGBPluginAPIInterface* plugin_api = nullptr;
    QTimer* scan_timer = nullptr;
    Hydra10PluginWidget* widget = nullptr;
    RGBController_Hydra10* controller = nullptr;
};
