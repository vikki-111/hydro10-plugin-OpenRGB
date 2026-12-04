// SPDX-License-Identifier: GPL-2.0-or-later

#include "Hydra10PluginWidget.h"

#include <QHBoxLayout>
#include <QLabel>
#include <QPushButton>
#include <QVBoxLayout>

Hydra10PluginWidget::Hydra10PluginWidget(QWidget* parent)
    : QWidget(parent)
{
    auto* layout = new QVBoxLayout(this);

    status_label = new QLabel("Hydra 10 not connected", this);
    detail_label = new QLabel(
        "Switch the keyboard to Wired mode and connect the USB-C cable.", this);
    detail_label->setWordWrap(true);

    rescan_button = new QPushButton("Rescan", this);
    connect(rescan_button, &QPushButton::clicked, this, [this]() {
        if (rescan_callback)
        {
            rescan_callback();
        }
    });

    auto* button_row = new QHBoxLayout();
    button_row->addWidget(rescan_button);
    button_row->addStretch();

    layout->addWidget(status_label);
    layout->addWidget(detail_label);
    layout->addLayout(button_row);
    layout->addStretch();
}

void Hydra10PluginWidget::SetStatus(const QString& status, const QString& detail)
{
    status_label->setText(status);
    detail_label->setText(detail);
}

void Hydra10PluginWidget::SetRescanCallback(std::function<void()> callback)
{
    rescan_callback = std::move(callback);
}
