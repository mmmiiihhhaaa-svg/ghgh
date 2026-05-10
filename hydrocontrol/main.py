#!/usr/bin/env python3
"""
Точка входа приложения HydroControl.
Запускает главный GUI интерфейс.
"""

import sys
from pathlib import Path

# Добавляем путь к модулю
sys.path.insert(0, str(Path(__file__).parent))

from hydrocontrol.src.gui import MainApplication


def main():
    """Основная функция запуска приложения."""
    app = MainApplication()
    app.mainloop()


if __name__ == "__main__":
    main()
