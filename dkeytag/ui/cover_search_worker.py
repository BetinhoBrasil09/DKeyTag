"""Hilo de búsqueda automática de portada al cargar un disco (DKeyTag v1.1.1).

Corre en segundo plano para no frenar la carga del lote. Solo emite un
resultado cuando la portada en línea GANA a la local (más resolución y
coincidencia segura, ver dkeytag/services/cover_auto.py). Si no hay internet
o no hay candidata segura, no emite nada: el disco se queda con su portada
local sin molestar al usuario.
"""

from __future__ import annotations

import hashlib

from PyQt6.QtCore import QThread, pyqtSignal

from dkeytag.services.cover_auto import auto_search_online_cover, pick_better_cover


class CoverAutoSearchWorker(QThread):
    cover_found = pyqtSignal(str, object, str)  # album_id, CoverCandidate, firma local
    cover_finished = pyqtSignal(str)  # album_id

    def __init__(
        self,
        album_id: str,
        artist: str,
        album: str,
        local_width: int,
        local_height: int,
        local_signature: str,
        release_id: str = "",
        discogs_token: str = "",
    ) -> None:
        super().__init__()
        self.album_id = album_id
        self.artist = artist
        self.album = album
        self.local_width = local_width
        self.local_height = local_height
        self.local_signature = local_signature
        self.release_id = release_id
        self.discogs_token = discogs_token

    @staticmethod
    def signature_for(cover_bytes: bytes) -> str:
        if not cover_bytes:
            return ""
        return hashlib.sha256(cover_bytes).hexdigest()

    def run(self) -> None:
        try:
            online = auto_search_online_cover(
                self.artist,
                self.album,
                release_id=self.release_id,
                discogs_token=self.discogs_token,
            )
            winner = pick_better_cover(
                self.local_width, self.local_height, online, self.artist, self.album
            )
            if winner is not None:
                self.cover_found.emit(self.album_id, winner, self.local_signature)
        except Exception:
            pass
        finally:
            self.cover_finished.emit(self.album_id)
