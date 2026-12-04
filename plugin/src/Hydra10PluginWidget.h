// SPDX-License-Identifier: GPL-2.0-or-later

#pragma once

#include <QString>
#include <QWidget>

#include <functional>

class QLabel;
class QPushButton;

class Hydra10PluginWidget : public QWidget
{
    Q_OBJECT

public:
    explicit Hydra10PluginWidget(QWidget* parent = nullptr);

    void SetStatus(const QString& status, const QString& detail);
    void SetRescanCallback(std::function<void()> callback);

private:
    QLabel* status_label = nullptr;
    QLabel* detail_label = nullptr;
    QPushButton* rescan_button = nullptr;
    std::function<void()> rescan_callback;
};
