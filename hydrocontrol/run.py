#!/usr/bin/env python3
"""
Лаунчер для HydroControl.
Запускает программу, автоматически добавляя текущую директорию в sys.path,
чтобы избежать ошибок импорта модуля 'hydrocontrol'.
"""

import os
import sys

# Добавляем директорию со скриптом в системный путь поиска модулей
script_dir = os.path.dirname(os.path.abspath(__file__))
if script_dir not in sys.path:
    sys.path.insert(0, script_dir)

# Теперь импортируем и запускаем основное приложение
from hydrocontrol.src.gui import MainApplication

if __name__ == "__main__":
    app = MainApplication()
    app.run()
