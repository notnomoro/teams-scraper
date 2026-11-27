from .base import Almacen

class MemoryAlmacen(Almacen):
    """An in-memory store. It does not open SQLite or a browser."""

    def __init__(self):
        self.tasks = {}
        self.files = {}
        self.notifications = {}
        self.runs = []

    def start_run(self, mode):
        self.runs.append({"mode": mode, "result": "en_curso"})
        return len(self.runs)

    def finish_run(self, run_id, result, processed, notes=""):
        if run_id and 1 <= run_id <= len(self.runs):
            self.runs[run_id - 1]["result"] = result
            self.runs[run_id - 1]["processed"] = processed
            self.runs[run_id - 1]["notes"] = notes

    def save_task(self, task, tab, run_id=None, clear_reread=False):
        task_id = (task.get("id_en_html") or task.get("id_tarea") or "").strip()
        if not task_id:
            from ..errors import TeamsScraperError
            from ..i18n import text

            raise TeamsScraperError("storage.missing_id", text("storage.missing_id"))
        previous = self.tasks.get(task_id, {})
        stored = dict(previous)
        stored.update({k: v for k, v in task.items() if v not in (None, "")})
        stored["id_en_html"] = task_id
        stored["pestana_vista"] = tab or stored.get("pestana_vista") or stored.get("pestana") or ""
        stored["pestana"] = stored["pestana_vista"]
        if clear_reread:
            stored["requiere_relectura"] = 0
        self.tasks[task_id] = stored
        for archivo in (task.get("detalle") or {}).get("archivos", []):
            file_id = archivo.get("id_recurso")
            if file_id:
                self.files[file_id] = dict(archivo)

    def task_needs_reread(self, task_id):
        row = self.tasks.get((task_id or "").strip())
        return bool(row and row.get("requiere_relectura"))

    def task_snapshot(self, task_id):
        row = self.tasks.get((task_id or "").strip())
        if not row:
            return None
        return {
            "fecha_entrega_texto": row.get("fecha") or row.get("fecha_entrega_texto") or "",
            "estado_lista": row.get("estado_lista") or "",
        }

    def list_tasks(self, tab=None):
        rows = list(self.tasks.values())
        if tab:
            rows = [
                row for row in rows
                if row.get("pestana_vista") == tab or row.get("pestana") == tab
            ]
        return rows

    def list_files(self):
        return list(self.files.values())

    def notification_ids(self):
        return set(self.notifications)

    def save_notifications(self, items, run_id=None):
        added = 0
        for item in items:
            key = (item.get("id_notificacion") or "").strip()
            if not key:
                continue
            if key not in self.notifications:
                added += 1
            self.notifications[key] = dict(item)
        return added

    def stats(self):
        base = super().stats()
        rows = list(self.tasks.values())
        base["tareas"] = len(rows)
        base["upcoming"] = sum(1 for row in rows if row.get("pestana_vista") == "Upcoming")
        base["past_due"] = sum(1 for row in rows if row.get("pestana_vista") == "Past due")
        base["completed"] = sum(1 for row in rows if row.get("pestana_vista") == "Completed")
        base["archivos_descargados"] = sum(1 for row in self.files.values() if row.get("descargado_ok"))
        base["notificaciones"] = len(self.notifications)
        return base
