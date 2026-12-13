# Repository overview

This repo contains two main parts of the same system:
- MicroPython firmware for an XBee module in `flash/` (device-side control).
- A Home Assistant custom component in `custom_components/xbee_humidifier/`.

Use the scoped docs for each part:
- `flash/AGENTS.md`
- `custom_components/xbee_humidifier/AGENTS.md`

## Top-level layout
- `flash/`: MicroPython firmware, bundling logic, and hardware control code.
- `custom_components/xbee_humidifier/`: Home Assistant integration.
- `tests/`, `tests_ha/`: test suites for firmware/helpers and HA integration.
- `setup.py`, `setup.cfg`: packaging for the Python portions.
- `hacs.json`: HACS metadata.

## Project intent
The firmware implements local control logic for a humidifier (pump, valves, fan)
and exposes a JSON command interface over Zigbee. The HA integration uses ZHA to
send commands, pull periodic state, and subscribe to push updates.

## What to read first
- `flash/AGENTS.md`
- `custom_components/xbee_humidifier/AGENTS.md`
- `README.md` for background and hardware context.

## XBee deployment procedure
- Using XCTU or XBee manager, upload `flash/*.py` files to a *local* XBee filesystem.
  Include `bundle.py` or `bundle.mpy` with every upload, it us needed to compile and
  bundle the code. Without it, there would not be enough memory to execute the code.
- Let it boot and run Micropython. `bundle.py` will compile `*.mpy` files on device
  That is enough for testing on the local unit. The following steps are to update a
  remote unit.
- Download back the compiled `*.mpy` files from the device. We use compilation on the
  device because host mpy compiler is not 100% compatible.
- Build `bundle.mpy` using host mpy compiler. This file is verified to be compatible.
  We don't use the device-compiled `bundle.mpy` because it deletes itself.
- Format the filesystem on the local XBee and upload only the `*.mpy` files. We do
  this to minimize the OTA filesystem image, because XBee filesystem is copy-on-write
  and doesn't reclaim space for deleted files until formatted.
- Download the encrypted filesystem image using locally-stored private key
- Upload the filesystem using OTA to the production XBee unit
