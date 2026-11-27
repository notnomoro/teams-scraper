import sqlite3

from ..errors import TeamsScraperError
from ..i18n import text
from .base import Almacen
from .sqlite_ops import (
    aplicar_acciones_notificaciones,
    archivo_canal_ya_descargado,
    conectar_bd,
    estadisticas_bd,
    finalizar_ejecucion,
    guardar_archivo_canal_bd,
    guardar_calificacion_bd,
    guardar_canal_equipo_bd,
    guardar_carpeta_canal_bd,
    guardar_notificaciones_bd,
    guardar_posts_canal_bd,
    guardar_tarea_bd,
    ids_notificaciones_en_bd,
    iniciar_ejecucion,
    listar_notificaciones_bd,
    mensajes_avisos_en_bd,
    ruta_base_datos,
    sincronizar_catalogo_a_bd,
    tarea_requiere_relectura,
)

def _db(func):
    def wrapped(self, *args, **kwargs):
        try:
            return func(self, *args, **kwargs)
        except TeamsScraperError:
            raise
        except sqlite3.Error as error:
            raise TeamsScraperError("storage.failed", text("storage.failed", detail=error), error) from error

    return wrapped

class SqliteAlmacen(Almacen):
    def __init__(self, path=None):
        try:
            self.path = path or ruta_base_datos()
            self._cx = conectar_bd(self.path)
        except TeamsScraperError:
            raise
        except sqlite3.Error as error:
            raise TeamsScraperError("storage.failed", text("storage.failed", detail=error), error) from error

    @_db
    def start_run(self, mode):
        return iniciar_ejecucion(self._cx, mode)

    @_db
    def finish_run(self, run_id, result, processed, notes=""):
        return finalizar_ejecucion(self._cx, run_id, result, processed, notes)

    @_db
    def save_task(self, task, tab, run_id=None, clear_reread=False):
        return guardar_tarea_bd(
            self._cx,
            task,
            pestana=tab,
            ejecucion_id=run_id,
            limpiar_relectura=clear_reread,
        )

    @_db
    def task_needs_reread(self, task_id):
        return tarea_requiere_relectura(self._cx, task_id)

    @_db
    def task_snapshot(self, task_id):
        row = self._cx.execute(
            "SELECT fecha_entrega_texto, estado_lista FROM tareas WHERE id_origen = ?",
            ((task_id or "").strip(),),
        ).fetchone()
        return dict(row) if row else None

    @_db
    def sync_catalog(self):
        return sincronizar_catalogo_a_bd(self._cx)

    @_db
    def stats(self):
        return estadisticas_bd(self._cx)

    @_db
    def list_notifications(self):
        return listar_notificaciones_bd(self._cx)

    @_db
    def notification_ids(self):
        return ids_notificaciones_en_bd(self._cx)

    @_db
    def save_notifications(self, items, run_id=None):
        return guardar_notificaciones_bd(self._cx, items, ejecucion_id=run_id)

    @_db
    def apply_notification_actions(self, items, run_id=None):
        return aplicar_acciones_notificaciones(self._cx, items, ejecucion_id=run_id)

    @_db
    def channel_messages(self):
        return mensajes_avisos_en_bd(self._cx)

    @_db
    def save_channel_posts(self, posts, run_id=None):
        return guardar_posts_canal_bd(self._cx, posts, ejecucion_id=run_id)

    @_db
    def save_channel_folder(self, record, run_id=None):
        return guardar_carpeta_canal_bd(self._cx, record, ejecucion_id=run_id)

    @_db
    def save_team_channel(self, record, run_id=None):
        return guardar_canal_equipo_bd(self._cx, record, ejecucion_id=run_id)

    @_db
    def channel_file_downloaded(self, subject, channel, folder, name):
        return archivo_canal_ya_descargado(self._cx, subject, channel, folder, name)

    @_db
    def save_channel_file(self, record, run_id=None):
        return guardar_archivo_canal_bd(self._cx, record, ejecucion_id=run_id)

    @_db
    def save_grade(self, record, run_id=None):
        return guardar_calificacion_bd(self._cx, record, ejecucion_id=run_id)

    @_db
    def list_tasks(self, tab=None):
        if tab:
            rows = self._cx.execute(
                "SELECT * FROM tareas WHERE pestana_vista = ? ORDER BY ultima_vez_vista_en",
                (tab,),
            ).fetchall()
        else:
            rows = self._cx.execute("SELECT * FROM tareas ORDER BY ultima_vez_vista_en").fetchall()
        return [dict(row) for row in rows]

    @_db
    def list_files(self):
        rows = self._cx.execute("SELECT * FROM archivos ORDER BY actualizado_en").fetchall()
        return [dict(row) for row in rows]

    def close(self):
        self._cx.close()
