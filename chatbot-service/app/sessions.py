from __future__ import annotations

import logging
import re
import threading
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Deque, Dict, List, Optional, Tuple

from .schemas import ScanResult

log = logging.getLogger("skinbalance.sessions")

ID_VALID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


@dataclass
class Sesi:
    draf_terakhir: str = field(default="", kw_only=True)  # data jawaban terakhir, untuk "kenapa?"
    id: str
    profil: dict = field(default_factory=dict)
    scan: Optional[ScanResult] = None
    riwayat: List[Tuple[str, str]] = field(default_factory=list)   # (pertanyaan, jawaban ringkas)
    terakhir: float = field(default_factory=time.time)
    aktif: dict = field(default_factory=dict)   # intent, polarity, concern terakhir


class SessionStore:
    """Penyimpanan sesi di memori. Untuk produksi dengan banyak server, ganti dengan Redis."""

    def __init__(self, ttl_menit: int = 120, maks_sesi: int = 5000):
        self.ttl = ttl_menit * 60
        self.maks = maks_sesi
        self._data: Dict[str, Sesi] = {}
        self._lock = threading.Lock()

    def ambil(self, session_id: Optional[str]) -> Sesi:
        with self._lock:
            self._bersihkan()
            sid = session_id if session_id and ID_VALID.match(session_id) else uuid.uuid4().hex
            sesi = self._data.get(sid)
            if sesi is None:
                sesi = self._data[sid] = Sesi(id=sid)
                self._batasi(sid)
            sesi.terakhir = time.time()
            return sesi

    def hapus(self, session_id: str) -> bool:
        with self._lock:
            return self._data.pop(session_id, None) is not None

    def _bersihkan(self) -> None:
        batas = time.time() - self.ttl
        for k in [k for k, v in self._data.items() if v.terakhir < batas]:
            del self._data[k]

    def _batasi(self, sid_baru: str) -> None:
        """Jaga jumlah sesi di memori: buang yang paling lama tidak dipakai."""
        lebih = len(self._data) - self.maks
        if self.maks > 0 and lebih > 0:
            tertua = sorted((s for k, s in self._data.items() if k != sid_baru), key=lambda s: s.terakhir)[:lebih]
            for s in tertua:
                del self._data[s.id]
            log.warning("Batas jumlah sesi tercapai; %d sesi tertua dibuang", len(tertua))


class RateLimiter:
    """Pembatas permintaan per kunci dengan jendela bergulir (default 60 detik), di memori."""

    def __init__(self, maks: int, jendela: int = 60):
        self.maks = maks
        self.jendela = jendela
        self._catatan: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._hitung = 0

    def izinkan(self, kunci: str) -> bool:
        if self.maks <= 0:
            return True
        sekarang = time.time()
        with self._lock:
            self._hitung += 1
            if self._hitung % 500 == 0:
                self._pangkas(sekarang)
            q = self._catatan[kunci]
            while q and q[0] < sekarang - self.jendela:
                q.popleft()
            if len(q) >= self.maks:
                return False
            q.append(sekarang)
            return True

    def _pangkas(self, sekarang: float) -> None:
        """Hapus kunci yang sudah lama tidak aktif supaya memori tidak membengkak."""
        for k in [k for k, q in self._catatan.items() if not q or q[-1] < sekarang - self.jendela]:
            del self._catatan[k]


class BatasHarian:
    """Penghitung global per hari (UTC) untuk membatasi biaya pemanggilan LLM."""

    def __init__(self, maks: int):
        self.maks = maks
        self._tanggal = ""
        self._n = 0
        self._lock = threading.Lock()

    def ambil(self) -> bool:
        """True bila masih ada jatah (dan jatah dipakai satu); False bila batas hari ini tercapai."""
        if self.maks <= 0:
            return True
        hari = time.strftime("%Y-%m-%d", time.gmtime())
        with self._lock:
            if hari != self._tanggal:
                self._tanggal, self._n = hari, 0
            if self._n >= self.maks:
                return False
            self._n += 1
            if self._n == self.maks:
                log.warning("Batas harian pemanggilan LLM (%d) tercapai; sisa hari ini dijawab dalam mode terbatas.", self.maks)
            return True
