"""
GUI приложение HydroControl на Tkinter.
Кроссплатформенный интерфейс для управления гидропонными системами.
"""

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from datetime import datetime
from typing import Optional, Dict, List, Any
import json

from .database import Database
from .models import Model, Project, Calculator


class DosingDialog(tk.Toplevel):
    """Всплывающее окно панели контроля и внесения."""
    
    def __init__(self, parent, model: Model, project: Project, 
                 fertilizer_table: Dict[str, Any], callback=None):
        super().__init__(parent)
        self.model = model
        self.project = project
        self.fertilizer_table = fertilizer_table
        self.callback = callback
        self.skip_stimulators = tk.BooleanVar(value=False)
        
        self.title(f"Внесение - {project.name}")
        self.geometry("500x600")
        self.resizable(True, True)
        
        self._create_widgets()
        self._center_window()
    
    def _center_window(self):
        """Центрирование окна."""
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        x = (self.winfo_screenwidth() // 2) - (width // 2)
        y = (self.winfo_screenheight() // 2) - (height // 2)
        self.geometry(f'{width}x{height}+{x}+{y}')
    
    def _create_widgets(self):
        """Создание виджетов."""
        main_frame = ttk.Frame(self, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Поля ввода
        ttk.Label(main_frame, text="Текущий EC (мСм/см):").pack(anchor=tk.W)
        self.ec_var = tk.StringVar()
        ec_entry = ttk.Entry(main_frame, textvariable=self.ec_var)
        ec_entry.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Label(main_frame, text="Добавлено воды (литры):").pack(anchor=tk.W)
        self.water_var = tk.StringVar()
        water_entry = ttk.Entry(main_frame, textvariable=self.water_var)
        water_entry.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Label(main_frame, text="pH:").pack(anchor=tk.W)
        self.ph_var = tk.StringVar()
        ph_entry = ttk.Entry(main_frame, textvariable=self.ph_var)
        ph_entry.pack(fill=tk.X, pady=(0, 10))
        
        # Корректировка EC
        ttk.Label(main_frame, text="Корректировка EC ± (мСм/см):").pack(anchor=tk.W)
        self.adjustment_var = tk.DoubleVar(value=0.0)
        adj_frame = ttk.Frame(main_frame)
        adj_frame.pack(fill=tk.X, pady=(0, 10))
        
        def adjust_value(delta):
            current = self.adjustment_var.get()
            new_val = round(current + delta, 2)
            if -0.5 <= new_val <= 0.5:
                self.adjustment_var.set(new_val)
                self._recalculate_doses()
        
        ttk.Button(adj_frame, text="-", command=lambda: adjust_value(-0.05)).pack(side=tk.LEFT)
        ttk.Label(adj_frame, textvariable=self.adjustment_var, width=10).pack(side=tk.LEFT, padx=5)
        ttk.Button(adj_frame, text="+", command=lambda: adjust_value(0.05)).pack(side=tk.LEFT)
        
        # Чекбокс пропуска стимуляторов
        ttk.Checkbutton(main_frame, text="⏸ Пропустить стимуляторы", 
                       variable=self.skip_stimulators,
                       command=self._recalculate_doses).pack(anchor=tk.W, pady=(0, 10))
        
        # Таблица дозировок
        ttk.Label(main_frame, text="Дозировки:").pack(anchor=tk.W)
        
        columns = ('fertilizer', 'dose')
        self.dose_tree = ttk.Treeview(main_frame, columns=columns, show='headings', height=10)
        self.dose_tree.heading('fertilizer', text='Удобрение')
        self.dose_tree.heading('dose', text='мл')
        self.dose_tree.column('fertilizer', width=200)
        self.dose_tree.column('dose', width=80)
        self.dose_tree.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        
        # Кнопки действий
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X)
        
        ttk.Button(btn_frame, text="Внести", command=self._apply_dosing).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Смена цикла", command=self._change_cycle).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Харвест", command=self._harvest).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Отмена", command=self.destroy).pack(side=tk.RIGHT, padx=5)
        
        # Привязка событий для автопересчёта
        self.ec_var.trace_add('write', lambda *args: self._recalculate_doses())
        self.water_var.trace_add('write', lambda *args: self._recalculate_doses())
        
        # Первоначальный расчёт
        self._recalculate_doses()
    
    def _recalculate_doses(self):
        """Автопересчёт дозировок при изменении EC или объёма воды."""
        # Очищаем таблицу
        for item in self.dose_tree.get_children():
            self.dose_tree.delete(item)
        
        try:
            water_added_ml = float(self.water_var.get().replace(',', '.')) * 1000
        except (ValueError, AttributeError):
            water_added_ml = 0
        
        if not self.fertilizer_table or not self.fertilizer_table.get('items'):
            return
        
        # Получаем дозировки для текущего цикла
        cycle_key = f"week{self.project.current_cycle + 1}"
        
        for item in self.fertilizer_table['items']:
            dose_per_liter = item['doses'].get(cycle_key, 0)
            
            # Если пропущены стимуляторы и это не базовое удобрение
            if self.skip_stimulators.get() and not item.get('is_base', False):
                dose_per_liter = 0
            
            dose_ml = Calculator.calculate_dose(dose_per_liter, 
                                                 self.project.volume_ml, 
                                                 water_added_ml)
            
            if dose_ml > 0 or item.get('is_base', False):
                self.dose_tree.insert('', tk.END, values=(item['name'], f"{dose_ml:.2f}"))
    
    def _apply_dosing(self):
        """Применение внесения."""
        try:
            current_ec = float(self.ec_var.get().replace(',', '.'))
            water_added_ml = float(self.water_var.get().replace(',', '.')) * 1000
            ph = float(self.ph_var.get().replace(',', '.')) if self.ph_var.get() else 0.0
        except (ValueError, AttributeError):
            messagebox.showerror("Ошибка", "Проверьте введённые значения")
            return
        
        # Собираем применённые дозировки
        applied_doses = {}
        postponed = []
        
        for child in self.dose_tree.get_children():
            values = self.dose_tree.item(child)['values']
            name = values[0]
            dose = float(values[1])
            applied_doses[name] = dose
        
        if self.skip_stimulators.get():
            # Определяем какие стимуляторы отложены
            for item in self.fertilizer_table['items']:
                if not item.get('is_base', False):
                    postponed.append(item['name'])
        
        # Запись в историю
        self.model.apply_dosing(
            project_id=self.project.id,
            current_ec=current_ec,
            water_added_ml=water_added_ml,
            ph=ph,
            applied_doses=applied_doses,
            postponed=postponed,
            skip_stimulators=self.skip_stimulators.get()
        )
        
        messagebox.showinfo("Успешно", "Внесение успешно записано")
        
        if self.callback:
            self.callback()
        
        self.destroy()
    
    def _change_cycle(self):
        """Переход на следующий цикл."""
        if messagebox.askyesno("Смена цикла", "Перейти на следующий цикл?"):
            cursor = self.model.db.conn.cursor()
            cursor.execute("""
                UPDATE projects SET current_cycle = current_cycle + 1 WHERE id = ?
            """, (self.project.id,))
            self.model.db.conn.commit()
            
            if self.callback:
                self.callback()
            
            self.destroy()
    
    def _harvest(self):
        """Харвест (завершение проекта)."""
        result = simpledialog.askfloat("Харвест", "Урожайность (граммы):", 
                                       initialvalue=0, minvalue=0)
        
        if result is not None:
            if messagebox.askyesno("Подтверждение", "Завершить проект?"):
                self.model.archive_project(self.project.id, result)
                
                if self.callback:
                    self.callback()
                
                self.destroy()


class MainApplication(tk.Tk):
    """Главное окно приложения."""
    
    def __init__(self):
        super().__init__()
        
        self.title("HydroControl")
        self.geometry("1200x800")
        
        # Инициализация базы данных и модели
        self.db = Database("hydrocontrol/data/hydrocontrol.db")
        self.model = Model(self.db)
        
        self._create_widgets()
        self._load_projects()
    
    def _create_widgets(self):
        """Создание основных виджетов."""
        # Верхняя панель с вкладками проектов
        self.tab_frame = ttk.Frame(self)
        self.tab_frame.pack(fill=tk.X, padx=10, pady=5)
        
        # Кнопка создания нового проекта
        ttk.Button(self.tab_frame, text="+", command=self._create_project,
                  width=3).pack(side=tk.LEFT, padx=5)
        
        # Контейнер для вкладок
        self.tabs_container = ttk.Frame(self.tab_frame)
        self.tabs_container.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        self.project_buttons: Dict[int, ttk.Button] = {}
        self.current_project_id: Optional[int] = None
        
        # Основная область
        main_area = ttk.PanedWindow(self, orient=tk.VERTICAL)
        main_area.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        
        # Таблица удобрений
        table_frame = ttk.LabelFrame(main_area, text="Таблица удобрений")
        main_area.add(table_frame, weight=2)
        
        self.fert_tree = ttk.Treeview(table_frame, show='headings')
        self.fert_tree.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Скроллбары
        h_scroll = ttk.Scrollbar(table_frame, orient=tk.HORIZONTAL, 
                                 command=self.fert_tree.xview)
        h_scroll.pack(side=tk.BOTTOM, fill=tk.X)
        v_scroll = ttk.Scrollbar(table_frame, orient=tk.VERTICAL,
                                 command=self.fert_tree.yview)
        v_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.fert_tree.configure(xscrollcommand=h_scroll.set, yscrollcommand=v_scroll.set)
        
        # Панель истории
        history_frame = ttk.LabelFrame(main_area, text="История операций")
        main_area.add(history_frame, weight=1)
        
        self.history_tree = ttk.Treeview(history_frame, show='headings', height=8)
        self.history_tree.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Нижняя панель с кнопкой вызова внесения
        bottom_frame = ttk.Frame(self)
        bottom_frame.pack(fill=tk.X, padx=10, pady=5)
        
        ttk.Button(bottom_frame, text="💧 Внесение", command=self._open_dosing,
                  ).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(bottom_frame, text="📊 Статистика", command=self._show_stats,
                  ).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(bottom_frame, text="📁 Экспорт PDF", command=self._export_pdf,
                  ).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(bottom_frame, text="⚙️ Настройки", command=self._show_settings,
                  ).pack(side=tk.RIGHT, padx=5)
        
        ttk.Button(bottom_frame, text="💾 Бэкап", command=self._backup_db,
                  ).pack(side=tk.RIGHT, padx=5)
    
    def _load_projects(self):
        """Загрузка проектов и обновление вкладок."""
        # Очищаем существующие кнопки
        for btn in self.project_buttons.values():
            btn.destroy()
        self.project_buttons.clear()
        
        projects = self.model.get_projects()
        
        for project in projects:
            btn = ttk.Button(self.tabs_container, text=project.name,
                            command=lambda p=project: self._select_project(p))
            btn.pack(side=tk.LEFT, padx=2)
            self.project_buttons[project.id] = btn
        
        # Выбираем проект по умолчанию или первый
        if not self.current_project_id:
            default_project = next((p for p in projects if p.is_default), None)
            if default_project:
                self._select_project(default_project)
            elif projects:
                self._select_project(projects[0])
    
    def _select_project(self, project: Project):
        """Выбор активного проекта."""
        self.current_project_id = project.id
        
        # Обновляем визуальное выделение
        for pid, btn in self.project_buttons.items():
            if pid == project.id:
                btn.configure(style='Accent.TButton')
            else:
                btn.configure(style='TButton')
        
        # Загружаем таблицу удобрений
        self._load_fertilizer_table(project)
        
        # Загружаем историю
        self._load_history(project)
    
    def _load_fertilizer_table(self, project: Project):
        """Загрузка таблицы удобрений для проекта."""
        if not project.table_id:
            return
        
        table_data = self.model.get_fertilizer_table(project.table_id)
        
        # Настраиваем колонки
        columns = ['Компонент'] + list(table_data.get('ec_targets', {}).keys())
        self.fert_tree['columns'] = columns
        
        self.fert_tree.column('Компонент', width=150)
        for col in columns[1:]:
            self.fert_tree.column(col, width=80)
        
        for col in columns:
            self.fert_tree.heading(col, text=col)
        
        # Очищаем и заполняем данными
        for item in self.fert_tree.get_children():
            self.fert_tree.delete(item)
        
        for item in table_data.get('items', []):
            row_values = [item['name']]
            for period in columns[1:]:
                dose = item['doses'].get(period, 0)
                row_values.append(f"{dose:.1f}")
            self.fert_tree.insert('', tk.END, values=row_values)
    
    def _load_history(self, project: Project):
        """Загрузка истории операций."""
        columns = ['Дата', 'Цикл', 'Вода (л)', 'EC', 'pH', 'Заметки']
        self.history_tree['columns'] = columns
        
        for col in columns:
            self.history_tree.heading(col, text=col)
            self.history_tree.column(col, width=100)
        
        self.history_tree.column('Заметки', width=200)
        
        # Очищаем
        for item in self.history_tree.get_children():
            self.history_tree.delete(item)
        
        logs = self.model.get_history(project.id)
        
        for log in logs[:50]:  # Последние 50 записей
            row = (
                log.timestamp.strftime('%Y-%m-%d %H:%M'),
                str(log.cycle),
                f"{log.added_water_ml/1000:.2f}",
                f"{log.measured_ec:.2f}",
                f"{log.ph:.1f}" if log.ph else "-",
                log.notes[:30] if log.notes else ""
            )
            self.history_tree.insert('', tk.END, values=row)
    
    def _create_project(self):
        """Создание нового проекта."""
        dialog = CreateProjectDialog(self)
        if dialog.result:
            name, variety, volume, base_ec, base_ph = dialog.result
            
            project_id = self.model.create_project(
                name=name,
                variety=variety,
                volume_l=volume,
                base_ec=base_ec,
                base_ph=base_ph,
                table_id=1  # GHE Flora Series по умолчанию
            )
            
            self._load_projects()
            
            # Выбираем новый проект
            projects = self.model.get_projects()
            new_project = next((p for p in projects if p.id == project_id), None)
            if new_project:
                self._select_project(new_project)
    
    def _open_dosing(self):
        """Открытие панели внесения."""
        if not self.current_project_id:
            messagebox.showwarning("Предупреждение", "Выберите проект")
            return
        
        projects = self.model.get_projects()
        project = next((p for p in projects if p.id == self.current_project_id), None)
        
        if not project:
            return
        
        table_data = self.model.get_fertilizer_table(project.table_id) if project.table_id else {}
        
        DosingDialog(self, self.model, project, table_data, 
                    callback=self._on_dosing_complete)
    
    def _on_dosing_complete(self):
        """Обработчик завершения внесения."""
        projects = self.model.get_projects()
        project = next((p for p in projects if p.id == self.current_project_id), None)
        
        if project:
            self._select_project(project)
            self._load_projects()  # Обновить индикаторы
    
    def _show_stats(self):
        """Показ статистики."""
        if not self.current_project_id:
            messagebox.showwarning("Предупреждение", "Выберите проект")
            return
        
        stats = self.model.get_consumption_stats(self.current_project_id)
        
        # Простое окно со статистикой
        stats_window = tk.Toplevel(self)
        stats_window.title("Статистика потребления")
        stats_window.geometry("600x400")
        
        text = tk.Text(stats_window)
        text.pack(fill=tk.BOTH, expand=True)
        
        text.insert(tk.END, "Статистика потребления удобрений\n")
        text.insert(tk.END, "=" * 50 + "\n\n")
        
        cumulative = 0
        for stat in stats:
            text.insert(tk.END, f"Дата: {stat['timestamp']}\n")
            text.insert(tk.END, f"  Цикл: {stat['cycle']}\n")
            text.insert(tk.END, f"  EC: {stat['measured_ec']:.2f}\n")
            text.insert(tk.END, f"  Добавлено воды: {stat['added_water_l']:.2f} л\n")
            text.insert(tk.END, f"  Накопленное потребление: {stat['cumulative_consumption']:.3f}\n")
            text.insert(tk.END, "-" * 30 + "\n")
        
        text.configure(state='disabled')
    
    def _export_pdf(self):
        """Экспорт в PDF (заглушка)."""
        messagebox.showinfo("Инфо", "Функция экспорта в PDF будет доступна в следующей версии")
    
    def _show_settings(self):
        """Показ настроек."""
        settings_window = tk.Toplevel(self)
        settings_window.title("Настройки")
        settings_window.geometry("400x300")
        
        ttk.Label(settings_window, text="Настройки приложения").pack(pady=10)
        
        # Тема
        theme_frame = ttk.LabelFrame(settings_window, text="Тема")
        theme_frame.pack(fill=tk.X, padx=10, pady=5)
        
        self.theme_var = tk.StringVar(value="light")
        ttk.Radiobutton(theme_frame, text="Светлая", variable=self.theme_var, 
                       value="light").pack(anchor=tk.W)
        ttk.Radiobutton(theme_frame, text="Тёмная", variable=self.theme_var, 
                       value="dark").pack(anchor=tk.W)
        ttk.Radiobutton(theme_frame, text="Зелёная", variable=self.theme_var, 
                       value="green").pack(anchor=tk.W)
        
        ttk.Button(settings_window, text="Сохранить", 
                  command=settings_window.destroy).pack(pady=10)
    
    def _backup_db(self):
        """Создание резервной копии БД."""
        filename = filedialog.asksaveasfilename(
            defaultextension=".db",
            filetypes=[("SQLite Database", "*.db")],
            initialfile=f"hydrocontrol_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        )
        
        if filename:
            self.db.backup(filename)
            messagebox.showinfo("Успешно", f"Резервная копия создана:\n{filename}")


class CreateProjectDialog(tk.Toplevel):
    """Диалог создания нового проекта."""
    
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Новый проект")
        self.geometry("400x300")
        self.result = None
        
        self._create_widgets()
        self.transient(parent)
        self.grab_set()
    
    def _create_widgets(self):
        """Создание виджетов диалога."""
        main_frame = ttk.Frame(self, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Имя
        ttk.Label(main_frame, text="Имя *:").pack(anchor=tk.W)
        self.name_var = tk.StringVar()
        ttk.Entry(main_frame, textvariable=self.name_var).pack(fill=tk.X, pady=(0, 10))
        
        # Сорт
        ttk.Label(main_frame, text="Сорт:").pack(anchor=tk.W)
        self.variety_var = tk.StringVar()
        ttk.Entry(main_frame, textvariable=self.variety_var).pack(fill=tk.X, pady=(0, 10))
        
        # Объём
        ttk.Label(main_frame, text="Объём тары (л) *:").pack(anchor=tk.W)
        self.volume_var = tk.StringVar()
        ttk.Entry(main_frame, textvariable=self.volume_var).pack(fill=tk.X, pady=(0, 10))
        
        # Базовый EC
        ttk.Label(main_frame, text="Базовый EC (мСм/см) *:").pack(anchor=tk.W)
        self.base_ec_var = tk.StringVar()
        ttk.Entry(main_frame, textvariable=self.base_ec_var).pack(fill=tk.X, pady=(0, 10))
        
        # Базовый pH
        ttk.Label(main_frame, text="Базовый pH:").pack(anchor=tk.W)
        self.base_ph_var = tk.StringVar()
        ttk.Entry(main_frame, textvariable=self.base_ph_var).pack(fill=tk.X, pady=(0, 10))
        
        # Кнопки
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=(10, 0))
        
        ttk.Button(btn_frame, text="Создать", command=self._ok).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Отмена", command=self.destroy).pack(side=tk.RIGHT, padx=5)
    
    def _ok(self):
        """Обработка нажатия ОК."""
        try:
            name = self.name_var.get().strip()
            if not name:
                messagebox.showerror("Ошибка", "Имя обязательно")
                return
            
            volume = float(self.volume_var.get().replace(',', '.'))
            base_ec = float(self.base_ec_var.get().replace(',', '.'))
            base_ph = float(self.base_ph_var.get().replace(',', '.')) if self.base_ph_var.get() else 0.0
            
            self.result = (
                name,
                self.variety_var.get().strip(),
                volume,
                base_ec,
                base_ph
            )
            self.destroy()
        except ValueError:
            messagebox.showerror("Ошибка", "Проверьте числовые значения")
