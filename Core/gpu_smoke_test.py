# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sys


def main() -> int:
    failed = False
    russian = os.environ.get("WX_LANG") == "ru"
    print("=== Проверка GPU ===" if russian else "=== GPU smoke test ===")
    print(f"Python: {sys.version.split()[0]}")
    print(("Исполняемый файл: " if russian else "Executable: ") + sys.executable)

    try:
        import ctranslate2  # type: ignore
        ct_ver = getattr(ctranslate2, "__version__", "unknown")
        fn = getattr(ctranslate2, "get_cuda_device_count", None)
        ct_devices = fn() if callable(fn) else "n/a"
        print(f"CTranslate2: {ct_ver} | устройств CUDA: {ct_devices}" if russian else f"CTranslate2: {ct_ver} | CUDA devices: {ct_devices}")
    except Exception as e:
        failed = True
        print(f"CTranslate2: ошибка импорта ({e})" if russian else f"CTranslate2: import failed -> {e}")

    try:
        import torch  # type: ignore
        print(f"Torch: {getattr(torch, '__version__', 'unknown')}")
        print(f"torch.version.cuda: {getattr(getattr(torch, 'version', None), 'cuda', None) or 'cpu'}")
        print(f"torch.cuda.is_available(): {torch.cuda.is_available()}")
        print(f"torch.cuda.device_count(): {torch.cuda.device_count()}")
        try:
            print(f"torch.cuda.get_arch_list(): {torch.cuda.get_arch_list()}")
        except Exception as e:
            print(f"torch.cuda.get_arch_list(): failed -> {e}")

        if torch.cuda.is_available() and torch.cuda.device_count() > 0:
            try:
                print(f"GPU[0]: {torch.cuda.get_device_name(0)}")
                cap = torch.cuda.get_device_capability(0)
                print(("Архитектура: " if russian else "Capability: ") + f"sm_{cap[0]}{cap[1]}")
                x = torch.randn((4,), device="cuda")
                y = (x + 1).sum().item()
                print(f"Проверка тензоров CUDA: успех ({y})" if russian else f"CUDA tensor smoke test: OK ({y})")
            except Exception as e:
                failed = True
                print(f"Проверка тензоров CUDA: ошибка ({e})" if russian else f"CUDA tensor smoke test: FAILED -> {e}")
        else:
            print("Проверка тензоров CUDA пропущена" if russian else "CUDA tensor smoke test: skipped")
    except Exception as e:
        failed = True
        print(f"Torch: ошибка импорта ({e})" if russian else f"Torch: import failed -> {e}")

    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
