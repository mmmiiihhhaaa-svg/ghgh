"""
Модели данных и бизнес-логика для HydroControl.
"""

import json
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Tuple
from dataclasses import dataclass, field, asdict

from .database import Database


@dataclass
class FertilizerItem:
    """Компонент удобрения."""
    id: Optional[int] = None
    name: str = ""
    brand: str = ""
    series: str = ""
    npk_n: float = 0.0
    npk_p: float = 0.0
    npk_k: float = 0.0
    is_base: bool = False
    is_cleaner: bool = False
    is_ripen: bool = False
    doses: Dict[str, float] = field(default_factory=dict)
    stimulator_settings: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Project:
    """Проект (растение/ёмкость)."""
    id: Optional[int] = None
    name: str = ""
    variety: str = ""
    volume_ml: float = 0.0
    base_ec: float = 0.0
    base_ph: float = 0.0
    table_id: Optional[int] = None
    current_cycle: int = 0
    is_default: bool = False
    is_archived: bool = False
    yield_grams: Optional[float] = None
    last_action_at: Optional[datetime] = None
    
    def get_status_color(self) -> str:
        """Возвращает цвет индикатора по времени с последнего вмешательства."""
        if self.last_action_at is None:
            return "red"
        
        delta = datetime.now() - self.last_action_at
        
        if delta < timedelta(hours=24):
            return "green"  # 🟢
        elif delta < timedelta(hours=48):
            return "yellow"  # 🟡
        else:
            return "red"  # 🔴


@dataclass
class HistoryLog:
    """Запись истории операций."""
    id: Optional[int] = None
    project_id: int = 0
    timestamp: datetime = field(default_factory=datetime.now)
    cycle: int = 0
    added_water_ml: float = 0.0
    measured_ec: float = 0.0
    ph: float = 0.0
    applied_doses: Dict[str, float] = field(default_factory=dict)
    postponed_stimulators: List[str] = field(default_factory=list)
    is_full_change: bool = False
    notes: str = ""


class Calculator:
    """Калькулятор дозировок и расчётов."""
    
    @staticmethod
    def calculate_dose(dose_per_liter: float, volume_ml: float, water_added_ml: float) -> float:
        """
        Расчёт дозировки удобрения.
        
        Args:
            dose_per_liter: Дозировка из таблицы (мл/л)
            volume_ml: Объём тары (мл)
            water_added_ml: Количество добавленной воды (мл)
        
        Returns:
            Необходимое количество удобрения (мл)
        """
        # Рассчитываем дозу только на добавленную воду
        volume_liters = water_added_ml / 1000.0
        return round(dose_per_liter * volume_liters, 2)
    
    @staticmethod
    def calculate_ec_correction(current_ec: float, target_ec: float, 
                                 volume_ml: float, adjustment: float) -> float:
        """
        Расчёт корректировки EC.
        
        Args:
            current_ec: Текущий EC раствора
            target_ec: Целевой EC
            volume_ml: Объём раствора
            adjustment: Ручная корректировка (± мСм/см)
        
        Returns:
            Скорректированный целевой EC
        """
        corrected_target = target_ec + adjustment
        return round(corrected_target, 2)
    
    @staticmethod
    def calculate_consumption(ec_expected: float, ec_measured: float, 
                               ec_base: float, volume_tank: float, 
                               volume_added: float) -> float:
        """
        Расчёт реального потребления удобрений растением.
        
        Args:
            ec_expected: Ожидаемый EC после внесения
            ec_measured: Измеренный EC
            ec_base: Базовый EC воды
            volume_tank: Объём бака (л)
            volume_added: Добавлено воды (л)
        
        Returns:
            Потребление (условные единицы)
        """
        # Компенсация разбавления
        if volume_added > 0:
            ec_corrected = ec_measured * (volume_tank + volume_added) / volume_tank
        else:
            ec_corrected = ec_measured
        
        # Потребление растением
        consumption = max(0, ec_expected - (ec_corrected - ec_base))
        return round(consumption, 3)


class Model:
    """Бизнес-логика приложения."""
    
    def __init__(self, db: Database):
        self.db = db
        self.calculator = Calculator()
        self.current_project_id: Optional[int] = None
    
    def create_project(self, name: str, variety: str, volume_l: float, 
                       base_ec: float, base_ph: float, 
                       table_id: Optional[int] = None) -> int:
        """Создание нового проекта."""
        cursor = self.db.conn.cursor()
        
        volume_ml = volume_l * 1000
        
        # Если это первый проект, делаем его default
        cursor.execute("SELECT COUNT(*) FROM projects WHERE is_default = 1")
        is_default = 1 if cursor.fetchone()[0] == 0 else 0
        
        cursor.execute("""
            INSERT INTO projects (name, variety, volume_ml, base_ec, base_ph, 
                                  table_id, is_default, last_action_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (name, variety, volume_ml, base_ec, base_ph, table_id, 
              is_default, datetime.now()))
        
        project_id = cursor.lastrowid
        self.db.conn.commit()
        
        return project_id
    
    def get_projects(self, include_archived: bool = False) -> List[Project]:
        """Получение списка проектов."""
        cursor = self.db.conn.cursor()
        
        query = "SELECT * FROM projects"
        if not include_archived:
            query += " WHERE is_archived = 0"
        query += " ORDER BY id"
        
        cursor.execute(query)
        rows = cursor.fetchall()
        
        projects = []
        for row in rows:
            project = Project(
                id=row['id'],
                name=row['name'],
                variety=row['variety'] or "",
                volume_ml=row['volume_ml'],
                base_ec=row['base_ec'],
                base_ph=row['base_ph'] or 0.0,
                table_id=row['table_id'],
                current_cycle=row['current_cycle'],
                is_default=bool(row['is_default']),
                is_archived=bool(row['is_archived']),
                yield_grams=row['yield_grams'],
                last_action_at=datetime.fromisoformat(row['last_action_at']) if row['last_action_at'] else None
            )
            projects.append(project)
        
        return projects
    
    def get_fertilizer_table(self, table_id: int) -> Dict[str, Any]:
        """Получение таблицы удобрений."""
        cursor = self.db.conn.cursor()
        
        cursor.execute("SELECT * FROM fertilizer_tables WHERE id = ?", (table_id,))
        table_row = cursor.fetchone()
        
        if not table_row:
            return {}
        
        table_data = dict(table_row)
        table_data['ec_targets'] = json.loads(table_row['ec_targets_json']) if table_row['ec_targets_json'] else {}
        table_data['ph_schedule'] = json.loads(table_row['ph_schedule_json']) if table_row['ph_schedule_json'] else []
        
        # Получаем компоненты таблицы
        cursor.execute("""
            SELECT fi.*, ic.name, ic.brand, ic.series, ic.npk_n, ic.npk_p, ic.npk_k,
                   ic.is_base, ic.is_cleaner, ic.is_ripen
            FROM fertilizer_items fi
            LEFT JOIN item_catalog ic ON fi.catalog_id = ic.id
            WHERE fi.table_id = ?
            ORDER BY fi.display_order
        """, (table_id,))
        
        items = []
        for row in cursor.fetchall():
            item = {
                'id': row['id'],
                'catalog_id': row['catalog_id'],
                'name': row['name'] or '',
                'brand': row['brand'] or '',
                'series': row['series'] or '',
                'npk_n': row['npk_n'] or 0,
                'npk_p': row['npk_p'] or 0,
                'npk_k': row['npk_k'] or 0,
                'is_base': bool(row['is_base']),
                'is_cleaner': bool(row['is_cleaner']),
                'is_ripen': bool(row['is_ripen']),
                'doses': json.loads(row['doses_json']) if row['doses_json'] else {},
                'stimulator_settings': json.loads(row['stimulator_settings_json']) if row['stimulator_settings_json'] else {}
            }
            items.append(item)
        
        table_data['items'] = items
        
        return table_data
    
    def apply_dosing(self, project_id: int, current_ec: float, 
                     water_added_ml: float, ph: float,
                     applied_doses: Dict[str, float],
                     postponed: List[str],
                     skip_stimulators: bool = False,
                     is_full_change: bool = False,
                     notes: str = "") -> bool:
        """
        Применение внесения удобрений.
        
        Args:
            project_id: ID проекта
            current_ec: Текущий измеренный EC
            water_added_ml: Добавлено воды (мл)
            ph: Текущий pH
            applied_doses: Применённые дозировки
            postponed: Отложенные стимуляторы
            skip_stimulators: Пропустить стимуляторы
            is_full_change: Полная смена раствора
            notes: Заметки
        
        Returns:
            True если успешно
        """
        cursor = self.db.conn.cursor()
        
        # Получаем данные проекта
        cursor.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
        project = dict(cursor.fetchone())
        
        # Запись в историю
        cursor.execute("""
            INSERT INTO history_logs (project_id, cycle, added_water_ml, measured_ec, 
                                      ph, applied_doses_json, postponed_stimulators_json,
                                      is_full_change, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (project_id, project['current_cycle'], water_added_ml, current_ec,
              ph, json.dumps(applied_doses), json.dumps(postponed),
              is_full_change, notes))
        
        # Обновляем время последнего действия
        cursor.execute("""
            UPDATE projects SET last_action_at = ? WHERE id = ?
        """, (datetime.now(), project_id))
        
        self.db.conn.commit()
        return True
    
    def get_history(self, project_id: int) -> List[HistoryLog]:
        """Получение истории проекта."""
        cursor = self.db.conn.cursor()
        
        cursor.execute("""
            SELECT * FROM history_logs 
            WHERE project_id = ? 
            ORDER BY timestamp DESC
        """, (project_id,))
        
        logs = []
        for row in cursor.fetchall():
            log = HistoryLog(
                id=row['id'],
                project_id=row['project_id'],
                timestamp=datetime.fromisoformat(row['timestamp']),
                cycle=row['cycle'],
                added_water_ml=row['added_water_ml'],
                measured_ec=row['measured_ec'],
                ph=row['ph'],
                applied_doses=json.loads(row['applied_doses_json']) if row['applied_doses_json'] else {},
                postponed_stimulators=json.loads(row['postponed_stimulators_json']) if row['postponed_stimulators_json'] else [],
                is_full_change=bool(row['is_full_change']),
                notes=row['notes'] or ""
            )
            logs.append(log)
        
        return logs
    
    def archive_project(self, project_id: int, yield_grams: Optional[float] = None) -> bool:
        """Архивация проекта (харвест)."""
        cursor = self.db.conn.cursor()
        
        cursor.execute("""
            UPDATE projects 
            SET is_archived = 1, yield_grams = ?, last_action_at = ?
            WHERE id = ?
        """, (yield_grams, datetime.now(), project_id))
        
        self.db.conn.commit()
        return cursor.rowcount > 0
    
    def get_consumption_stats(self, project_id: int) -> List[Dict[str, Any]]:
        """
        Расчёт статистики потребления для графика.
        Компенсирует разбавления и смены раствора.
        """
        cursor = self.db.conn.cursor()
        
        # Получаем проект
        cursor.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
        project = dict(cursor.fetchone())
        
        volume_tank = project['volume_ml'] / 1000.0  # литры
        base_ec = project['base_ec']
        
        # Получаем историю
        cursor.execute("""
            SELECT * FROM history_logs 
            WHERE project_id = ? 
            ORDER BY timestamp ASC
        """, (project_id,))
        
        stats = []
        cumulative_consumption = 0.0
        prev_ec = base_ec
        
        for row in cursor.fetchall():
            added_water_l = row['added_water_ml'] / 1000.0
            measured_ec = row['measured_ec']
            
            if row['is_full_change']:
                # Полная смена - сброс накопленного
                cumulative_consumption = 0.0
                prev_ec = base_ec
            else:
                # Расчёт потребления с компенсацией разбавления
                if added_water_l > 0:
                    ec_corrected = measured_ec * (volume_tank + added_water_l) / volume_tank
                else:
                    ec_corrected = measured_ec
                
                # Ожидаемый EC (упрощённо)
                ec_expected = prev_ec
                
                consumption = max(0, ec_expected - (ec_corrected - base_ec))
                cumulative_consumption += consumption
            
            stats.append({
                'timestamp': row['timestamp'],
                'cycle': row['cycle'],
                'cumulative_consumption': round(cumulative_consumption, 3),
                'measured_ec': measured_ec,
                'added_water_l': added_water_l
            })
            
            prev_ec = measured_ec
        
        return stats
