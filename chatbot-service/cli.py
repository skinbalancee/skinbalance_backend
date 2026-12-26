"""Chat lewat terminal untuk mencoba chatbot tanpa aplikasi.

    python cli.py                      # tanpa hasil scan
    python cli.py --scan scan_contoh.json
"""
import argparse
import json

from app.agent import Agen
from app.config import load_settings
from app.dataset import muat_passages, muat_sumber
from app.llm import buat_llm
from app.retriever import Retriever
from app.schemas import ScanResult
from app.sessions import SessionStore


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan", help="berkas JSON hasil scan")
    args = ap.parse_args()

    st = load_settings()
    sumber = muat_sumber(st.data_dir)
    passages, mode = muat_passages(st.data_dir, sumber)
    llm = buat_llm(st)
    agen = Agen(llm, Retriever(passages), sumber, st.max_steps)
    sesi = SessionStore(st.session_ttl_min).ambil(None)
    if args.scan:
        sesi.scan = ScanResult(**json.load(open(args.scan, encoding="utf-8")))
        print("Hasil scan dimuat:", [m.label for m in sesi.scan.masalah])
    print(f"Dataset: {mode} | LLM: {'aktif' if llm else 'TIDAK aktif (mode terbatas)'}")
    print("Ketik pertanyaan. Perintah: 'profil', 'keluar'.\n")
    while True:
        q = input("Anda: ").strip()
        if not q:
            continue
        if q.lower() in {"keluar", "exit", "quit"}:
            break
        if q.lower() == "profil":
            print(sesi.profil or "(kosong)")
            continue
        h = agen.jalankan(sesi, q)
        print(f"SkinBalance: {h.jawaban}\n")


if __name__ == "__main__":
    main()
