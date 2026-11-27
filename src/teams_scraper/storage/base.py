class Almacen:
    """The storage contract. Subclass it and pass the instance to run(store=...)."""

    def start_run(self, mode):
        return 1

    def finish_run(self, run_id, result, processed, notes=""):
        return None

    def save_task(self, task, tab, run_id=None, clear_reread=False):
        raise NotImplementedError

    def task_needs_reread(self, task_id):
        return False

    def sync_catalog(self):
        return 0, 0

    def stats(self):
        return {
            "tareas": 0,
            "upcoming": 0,
            "past_due": 0,
            "completed": 0,
            "archivos_descargados": 0,
            "archivos_canal_descargados": 0,
            "notificaciones": 0,
            "avisos_canal": 0,
            "carpetas_canal": 0,
            "carpetas_vacias": 0,
            "requiere_relectura": 0,
        }

    def list_notifications(self):
        return []

    def notification_ids(self):
        return set()

    def save_notifications(self, items, run_id=None):
        return 0

    def apply_notification_actions(self, items, run_id=None):
        return {"avisos_canal": 0, "marcadas_relectura": [], "nuevas_sin_detalle": []}

    def channel_messages(self):
        return {}

    def save_channel_posts(self, posts, run_id=None):
        return {"nuevas": 0, "ya_en_bd": 0, "cambiaron": 0}

    def save_channel_folder(self, record, run_id=None):
        return True

    def save_team_channel(self, record, run_id=None):
        return True

    def channel_file_downloaded(self, subject, channel, folder, name):
        return None

    def save_channel_file(self, record, run_id=None):
        return None

    def save_grade(self, record, run_id=None):
        return "igual"

    def list_tasks(self, tab=None):
        return []

    def list_files(self):
        return []

    def close(self):
        return None

    def task_snapshot(self, task_id):
        return None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
