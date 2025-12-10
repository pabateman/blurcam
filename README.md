# Blur Cam

## Why?

Blur your webcam image on the desktop level

## Prerequisites

### System packages

- ffmpeg
- v4l2loopback-dkms
- v4l2-utils

### Create virtual camera manually

```bash
modprobe -r v4l2loopback
modprobe v4l2loopback exclusive_caps=1 card_label="Blured Virtual Camera" video_nr=49
```

## Installation

### Discover webcamera label and devices

```bash
v4l2-ctl --list-devices
```

### Config example

```json
{
  "source_label": "WebCamera",
  "virtual_device": "/dev/video49",
  "frame_width": 640,
  "frame_height": 480,
  "fps": 20,
  "blur_enabled": true,
  "mask_threshold": 0.9,
  "edge_blur": 0,
  "blur_kernel": 71
}
```

### Run

```
$ python3 -m venv ./venv
$ ./venv/bin/pip install -r requirements.txt
$ BLURCAM_CONFIG=./config.json ./venv/bin/python3 blurcam.py
```

### Known issue

You must recreate virtual camera on every script restart.
