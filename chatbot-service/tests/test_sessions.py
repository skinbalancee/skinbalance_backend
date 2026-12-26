import time

from app.sessions import BatasHarian, RateLimiter, SessionStore


def test_jumlah_sesi_dibatasi_dan_yang_tertua_dibuang():
    st = SessionStore(ttl_menit=120, maks_sesi=3)
    ids = [f"sesi-nomor-{i}-abcd" for i in range(3)]
    for i in ids:
        st.ambil(i)
        time.sleep(0.01)
    st.ambil(ids[0])                      # sesi 0 dipakai lagi, jadi bukan yang tertua
    baru = st.ambil("sesi-nomor-baru-abcd")
    assert len(st._data) == 3
    assert ids[1] not in st._data and ids[0] in st._data and baru.id in st._data


def test_rate_limiter_jendela_bergulir_dan_pemangkasan():
    rl = RateLimiter(2, jendela=1)
    assert [rl.izinkan("a") for _ in range(3)] == [True, True, False]
    assert rl.izinkan("b") is True        # kunci lain tidak terpengaruh
    time.sleep(1.1)
    assert rl.izinkan("a") is True        # jendela sudah lewat
    rl._pangkas(time.time() + 5)
    assert rl._catatan == {}


def test_batas_harian_menolak_setelah_penuh():
    b = BatasHarian(2)
    assert [b.ambil() for _ in range(3)] == [True, True, False]
    assert BatasHarian(0).ambil() is True   # 0 = tanpa batas
