#!/usr/bin/env python3
import cv2
import mediapipe as mp
import numpy as np
import subprocess
import sys
import time
import json
import os
import glob

CONFIG_PATH = os.environ.get("BLURCAM_CONFIG", "./config.json")


config = {
    "source_label": "WebCamera",
    "virtual_device": "/dev/video49",
    "frame_width": 640,
    "frame_height": 480,
    "fps": 20,
    "blur_enabled": True,
    "mask_threshold": 0.3,
    "edge_blur": 0,
    "blur_kernel": 31,
}

def log(msg):
    print(msg, file=sys.stderr, flush=True)


def load_config():
    try:
        with open(CONFIG_PATH, "r") as f:
            cfg = json.load(f)
    except FileNotFoundError:
        log(f"Файл конфига {CONFIG_PATH} не найден, используем значения по умолчанию")
        return
    except Exception as e:
        log(f"Не удалось прочитать {CONFIG_PATH}: {e}, используем значения по умолчанию")
        return

    for k in config.keys():
        if k in cfg:
            config[k] = cfg[k]

    log(f"Загружен конфиг: {config}")


def get_v4l2_label(dev):
    """Считываем ID_V4L_PRODUCT/ID_MODEL через udevadm info."""
    try:
        out = subprocess.check_output(
            ["udevadm", "info", "-q", "property", "-n", dev],
            text=True,
        )
    except Exception:
        return None

    product = None
    model = None
    for line in out.splitlines():
        if line.startswith("ID_V4L_PRODUCT="):
            product = line.split("=", 1)[1].strip()
        if line.startswith("ID_MODEL="):
            model = line.split("=", 1)[1].strip()

    return product or model


def find_device_by_label(label_substr):
    """Ищет /dev/videoX, где label_substr входит в ID_V4L_PRODUCT/ID_MODEL."""
    label_substr_low = label_substr.lower()
    for dev in sorted(glob.glob("/dev/video*")):
        lbl = get_v4l2_label(dev)
        if not lbl:
            continue
        if label_substr_low in lbl.lower():
            log(f"Поиск камеры: лейбл '{lbl}' подходит под '{label_substr}' → {dev}")
            return dev
    return None


mp_selfie_segmentation = mp.solutions.selfie_segmentation
segmentation = mp_selfie_segmentation.SelfieSegmentation(model_selection=1)


def main():
    load_config()

    source_label = config["source_label"]
    virt_dev = config["virtual_device"]
    w = int(config["frame_width"])
    h = int(config["frame_height"])
    fps = int(config["fps"])

    # Ищем физическую камеру по лейблу
    src_dev = find_device_by_label(source_label)
    if not src_dev:
        log(f"Не удалось найти физическую камеру по метке '{source_label}'")
        sys.exit(1)

    log(f"Физическая камера: {src_dev}")
    log(f"Виртуальная камера: {virt_dev}")
    log(f"Старт: {src_dev} -> {virt_dev} ({w}x{h}@{fps})")

    cap = cv2.VideoCapture(src_dev)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
    cap.set(cv2.CAP_PROP_FPS, fps)

    if not cap.isOpened():
        log(f"Не могу открыть камеру {src_dev}")
        sys.exit(1)

    ffmpeg_cmd = [
        "ffmpeg",
        "-loglevel", "error",
        "-f", "rawvideo",
        "-pix_fmt", "bgr24",
        "-s", f"{w}x{h}",
        "-r", str(fps),
        "-i", "pipe:0",
        "-f", "v4l2",
        "-pix_fmt", "yuv420p",
        virt_dev,
    ]

    try:
        proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
    except FileNotFoundError:
        log("ffmpeg не найден. Установи ffmpeg.")
        sys.exit(1)

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                log("Камера перестала отдавать кадры")
                break

            frame = cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA)

            if config["blur_enabled"]:
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                res = segmentation.process(rgb)
                mask = res.segmentation_mask  # [H,W], float32 ~ [0..1]

                mask_thr = float(config["mask_threshold"])
                if mask_thr < 0.0:
                    mask_thr = 0.0
                if mask_thr > 0.9:
                    mask_thr = 0.9

                # Нормализация маски относительно порога
                mask = (mask - mask_thr) / (1.0 - mask_thr)
                mask = np.clip(mask, 0.0, 1.0)

                # Опциональное сглаживание края
                edge_k = int(config["edge_blur"])
                if edge_k > 1:
                    if edge_k % 2 == 0:
                        edge_k += 1
                    mask = cv2.GaussianBlur(mask, (edge_k, edge_k), 0)

                mask_3c = np.repeat(mask[:, :, np.newaxis], 3, axis=2)

                blur_k = int(config["blur_kernel"]) | 1  # сделать нечётным
                blurred = cv2.GaussianBlur(frame, (blur_k, blur_k), 0)

                output = (mask_3c * frame + (1.0 - mask_3c) * blurred).astype(np.uint8)
            else:
                output = frame

            try:
                proc.stdin.write(output.tobytes())
            except BrokenPipeError:
                log("ffmpeg умер")
                break

    except KeyboardInterrupt:
        log("Остановлено пользователем")

    finally:
      cap.release()
      if proc.stdin:
          proc.stdin.close()
      proc.terminate()
      try:
          proc.wait(timeout=2)
      except Exception:
          proc.kill()


if __name__ == "__main__":
    main()
