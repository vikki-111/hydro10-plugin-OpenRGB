# Hydra 10 wired protocol

This document records the reverse-engineered behavior used by the plugin. It is
based on the community SignalRGB plugin and the OpenRGB Sinowealth 10C driver.

## Identity

- Wired USB: `258a:010c`, product `Hydra 10`
- Vendor interface: interface 1, Usage Page `0xFF00`, Report ID 6
- Feature report: 520 bytes including the report ID
- Direct-LED command: `0x08` (volatile; no persistent config)
- Info query: `0x82` (read-only)

## Direct frame

```text
06 08 00 00 01 00 7A 01  <RGB data>  <zero padding to 520 bytes>
```

- `06` report ID
- `08` direct LED command
- `00 00 01 00` target bytes (main config region)
- `7A 01` little-endian length: 378 bytes = 126 RGB slots
- RGB starts at byte 8: `8 + vendor_led_index * 3`
- 68 keys use sparse vendor indices up to 95; unused slots stay zero
- A keepalive frame every second keeps the keyboard in direct mode

## Safety

The plugin never sends `0x04` (config write) or `0x0A` (color-table write).
It never flashes firmware. Control is volatile and returns to the onboard
effect when OpenRGB stops sending frames.

## Credits

- MRtojisan, `portronics-hydra-10-SignalRGB-Plugin`
- OpenRGB, `SinowealthKeyboard10cController`
- The keyd project for the remapping layer (used by the companion, not this plugin)
