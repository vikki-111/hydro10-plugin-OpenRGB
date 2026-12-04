QT += core gui widgets

TEMPLATE = lib
CONFIG += plugin c++17
TARGET = hydra10plugin
DESTDIR = $$PWD/build

OPENRGB_SRC = $$(OPENRGB_SRC)
isEmpty(OPENRGB_SRC) {
    error("Set OPENRGB_SRC to an OpenRGB 1.1 source tree")
}

INCLUDEPATH += \
    $$PWD/src \
    $$OPENRGB_SRC \
    $$OPENRGB_SRC/RGBController \
    $$OPENRGB_SRC/dependencies/json

LIBS += -lhidapi-hidraw

HEADERS += \
    src/OpenRGBHydra10Plugin.h \
    src/Hydra10PluginWidget.h

SOURCES += \
    src/OpenRGBHydra10Plugin.cpp \
    src/Hydra10PluginWidget.cpp

HEADERS += \
    src/Hydra10Controller.h \
    src/Hydra10Device.h \
    src/Hydra10Protocol.h

SOURCES += \
    src/Hydra10Controller.cpp \
    src/Hydra10Device.cpp \
    src/Hydra10Protocol.cpp

HEADERS += \
    src/RGBController_Hydra10.h

SOURCES += \
    src/RGBController_Hydra10.cpp
