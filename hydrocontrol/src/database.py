"""
Модель данных для HydroControl.
Использует SQLite для хранения всех данных приложения.
"""

import sqlite3
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any


class Database:
    """Класс для работы с базой данных SQLite."""
    
    def __init__(self, db_path: str = "data/hydrocontrol.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self._init_tables()
    
    def _init_tables(self):
        """Инициализация таблиц базы данных."""
        cursor = self.conn.cursor()
        
        # Таблица настроек приложения
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Глобальный каталог удобрений
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS item_catalog (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                brand TEXT,
                series TEXT,
                npk_n REAL,
                npk_p REAL,
                npk_k REAL,
                is_base BOOLEAN DEFAULT 0,
                is_cleaner BOOLEAN DEFAULT 0,
                is_ripen BOOLEAN DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Профили таблиц удобрений
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS fertilizer_tables (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                brand TEXT,
                is_locked BOOLEAN DEFAULT 0,
                ripen_days INTEGER DEFAULT 14,
                flash_clean_hours INTEGER DEFAULT 24,
                ec_targets_json TEXT,
                ph_schedule_json TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Компоненты таблиц удобрений
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS fertilizer_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                table_id INTEGER NOT NULL,
                catalog_id INTEGER,
                display_order INTEGER DEFAULT 0,
                doses_json TEXT,
                stimulator_settings_json TEXT,
                is_cleaner_toggle BOOLEAN DEFAULT 0,
                FOREIGN KEY (table_id) REFERENCES fertilizer_tables(id),
                FOREIGN KEY (catalog_id) REFERENCES item_catalog(id)
            )
        """)
        
        # Активные проекты (растения)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                variety TEXT,
                volume_ml REAL NOT NULL,
                base_ec REAL NOT NULL,
                base_ph REAL,
                table_id INTEGER,
                current_cycle INTEGER DEFAULT 0,
                is_default BOOLEAN DEFAULT 0,
                is_archived BOOLEAN DEFAULT 0,
                yield_grams REAL,
                last_action_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (table_id) REFERENCES fertilizer_tables(id)
            )
        """)
        
        # Журнал операций (история)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS history_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                cycle INTEGER,
                added_water_ml REAL,
                measured_ec REAL,
                ph REAL,
                applied_doses_json TEXT,
                postponed_stimulators_json TEXT,
                is_full_change BOOLEAN DEFAULT 0,
                notes TEXT,
                FOREIGN KEY (project_id) REFERENCES projects(id)
            )
        """)
        
        # Фотографии проектов
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS project_images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                file_path TEXT NOT NULL,
                history_log_id INTEGER,
                caption TEXT,
                taken_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id),
                FOREIGN KEY (history_log_id) REFERENCES history_logs(id)
            )
        """)
        
        # Создаем индексы для быстрых выборок
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_history_project ON history_logs(project_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_projects_archived ON projects(is_archived)")
        
        self.conn.commit()
        
        # Инициализация базовой таблицы GHE
        self._init_ghe_table()
    
    def _init_ghe_table(self):
        """Инициализация базовой таблицы GHE Flora Series."""
        cursor = self.conn.cursor()
        
        # Проверяем, существует ли уже таблица GHE
        cursor.execute("SELECT id FROM fertilizer_tables WHERE name = 'GHE Flora Series'")
        if cursor.fetchone():
            return
        
        # Создаем базовую таблицу GHE
        ec_targets = {
            "week1": 0.8, "week2": 1.0, "week3": 1.2, "week4": 1.4,
            "week5": 1.6, "week6": 1.8, "week7": 1.8, "week8": 1.6
        }
        ph_schedule = [5.6, 5.7, 5.8, 5.9, 6.0, 5.9]
        
        cursor.execute("""
            INSERT INTO fertilizer_tables (name, brand, is_locked, ec_targets_json, ph_schedule_json)
            VALUES (?, ?, ?, ?, ?)
        """, ("GHE Flora Series", "GHE", 1, json.dumps(ec_targets), json.dumps(ph_schedule)))
        
        table_id = cursor.lastrowid
        
        # Добавляем базовые удобрения GHE (исключая Root Booster, Fulvic, Seaweed, Bloom Booster)
        base_fertilizers = [
            ("FloraGro", "GHE", "Flora Series", 2, 1, 6),
            ("FloraMicro", "GHE", "Flora Series", 5, 0, 1),
            ("FloraBloom", "GHE", "Flora Series", 0, 5, 4),
        ]
        
        for name, brand, series, n, p, k in base_fertilizers:
            cursor.execute("""
                INSERT INTO item_catalog (name, brand, series, npk_n, npk_p, npk_k, is_base)
                VALUES (?, ?, ?, ?, ?, ?, 1)
            """, (name, brand, series, n, p, k))
            
            catalog_id = cursor.lastrowid
            
            # Дозировки по неделям (мл/л)
            doses = {
                "week1": 1.0, "week2": 1.5, "week3": 2.0, "week4": 2.5,
                "week5": 3.0, "week6": 3.5, "week7": 2.0, "week8": 0
            }
            
            cursor.execute("""
                INSERT INTO fertilizer_items (table_id, catalog_id, display_order, doses_json)
                VALUES (?, ?, ?, ?)
            """, (table_id, catalog_id, len(base_fertilizers), json.dumps(doses)))
        
        self.conn.commit()
    
    def close(self):
        """Закрытие соединения с базой данных."""
        self.conn.close()
    
    def backup(self, backup_path: str):
        """Создание резервной копии базы данных."""
        backup_db = sqlite3.connect(backup_path)
        self.conn.backup(backup_db)
        backup_db.close()
