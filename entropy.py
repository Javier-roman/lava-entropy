"""
LAVA_ENTROPY — Extractor de entropía física de lámpara de lava
Captura frames de la cámara, extrae entropía del movimiento del fluido
y escribe los bytes a storage/lava/entropy.txt para que entropy:ingest los consuma.
"""

import cv2
import numpy as np
import os
import time
import math
import argparse
import sys
from pathlib import Path

# Forzar UTF-8 en stdout para evitar UnicodeEncodeError en Windows (cp1252)
if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# ── CONFIGURACIÓN ────────────────────────────────────────────────────────────
CAMERA_INDEX  = 0      # índice de la cámara (0 = primera webcam)
TARGET_FRAMES = 150    # frames a capturar por lote
MIN_BYTES     = 512    # bytes mínimos de entropía acumulada
MIN_SHANNON   = 6.5    # entropía de Shannon mínima (bits/byte)
INTERVAL_SECS = 300    # segundos entre lotes en modo continuo (5 min)
OUTPUT_PATH   = os.environ.get("LAVA_ENTROPY_OUTPUT", r"storage\lava\entropy.txt")


# ── CÁLCULO DE ENTROPÍA DE SHANNON ───────────────────────────────────────────

def calculate_shannon_entropy(data: bytes) -> float:
    """Calcula la entropía de Shannon de un buffer de bytes (bits/byte)."""
    if not data:
        return 0.0
    frequencies = [0] * 256
    for byte in data:
        frequencies[byte] += 1
    length = len(data)
    entropy = 0.0
    for count in frequencies:
        if count > 0:
            p = count / length
            entropy -= p * math.log2(p)
    return round(entropy, 4)


# ── CAPTURA DE ENTROPÍA DESDE CÁMARA ─────────────────────────────────────────

def capture_entropy_batch(camera_index: int = 0,
                          target_frames: int = TARGET_FRAMES,
                          verbose: bool = True) -> bytes | None:
    """
    Captura frames de la cámara y extrae entropía del movimiento.

    Algoritmo:
      1. Convierte cada frame a escala de grises
      2. Calcula diferencia absoluta entre frames consecutivos
      3. Aplica threshold=10 para filtrar ruido estático
      4. Acumula los valores de diferencia como bytes de entropía
         (impredecibles porque dependen del caos del fluido)

    Retorna bytes de entropía o None si hay error de cámara.
    """
    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        print(f"ERROR: No se puede abrir la cámara {camera_index}")
        print("       Comprueba que la cámara esté conectada y no en uso.")
        print(f"       Prueba: python entropy.py --list-cameras")
        return None

    entropy_buffer = bytearray()
    prev_gray = None
    frames_processed = 0

    print(f"Capturando {target_frames} frames desde cámara {camera_index}...")

    try:
        while frames_processed < target_frames:
            ret, frame = cap.read()
            if not ret:
                print("ERROR: No se puede leer frame de la cámara")
                break

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            if prev_gray is not None:
                # Diferencia entre frames consecutivos
                diff = cv2.absdiff(gray, prev_gray)

                # Threshold: solo píxeles con movimiento real (> 10 de diferencia)
                _, thresh = cv2.threshold(diff, 10, 255, cv2.THRESH_BINARY)

                # Extraer solo los píxeles donde hubo movimiento
                motion_pixels = diff[thresh > 0]

                if len(motion_pixels) > 0:
                    # Los valores de diferencia son impredecibles —
                    # dependen del movimiento caótico del fluido de la lámpara
                    entropy_buffer.extend(motion_pixels.tobytes())

                frames_processed += 1

                if verbose and frames_processed % 25 == 0:
                    shannon = calculate_shannon_entropy(bytes(entropy_buffer))
                    print(f"  Frame {frames_processed:3d}/{target_frames} — "
                          f"bytes: {len(entropy_buffer):6d} — "
                          f"Shannon: {shannon:.4f} bits/byte")

            prev_gray = gray

    finally:
        cap.release()

    return bytes(entropy_buffer)


# ── ESCRITURA ATÓMICA ─────────────────────────────────────────────────────────

def write_entropy_file(data: bytes, output_path: str, frames_processed: int) -> bool:
    """
    Escritura atómica del archivo de entropía + sidecar .meta.
    Escribe primero a .tmp y luego renombra para evitar que
    entropy:ingest lea un archivo a medias.
    El sidecar entropy.txt.meta contiene el frame_count real para que
    entropy:ingest lo almacene correctamente en la BD.
    """
    import json as _json
    try:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        # Escribir datos de entropía (atómico)
        tmp_path = output_path + '.tmp'
        with open(tmp_path, 'wb') as f:
            f.write(data)
        os.replace(tmp_path, output_path)

        # Escribir sidecar de metadatos (atómico)
        meta = {
            'frames': frames_processed,
            'bytes': len(data),
            'version': '1.0',
        }
        meta_path = output_path + '.meta'
        tmp_meta  = meta_path + '.tmp'
        with open(tmp_meta, 'w') as f:
            _json.dump(meta, f)
        os.replace(tmp_meta, meta_path)

        return True
    except Exception as e:
        print(f"ERROR escribiendo archivo: {e}")
        return False


# ── MODOS DE OPERACIÓN ────────────────────────────────────────────────────────

def run_once(camera_index: int = 0, verbose: bool = True) -> bool:
    """Genera un solo lote de entropía y escribe el archivo."""
    print(f"\n[LAVA_ENTROPY] Iniciando captura — {time.strftime('%H:%M:%S')}")

    data = capture_entropy_batch(camera_index, TARGET_FRAMES, verbose)

    if data is None:
        return False

    if len(data) < MIN_BYTES:
        print(f"ERROR: Buffer insuficiente ({len(data)} bytes, mínimo {MIN_BYTES})")
        print("       ¿Está la lámpara en movimiento?")
        return False

    shannon = calculate_shannon_entropy(data)

    print(f"\n[LAVA_ENTROPY] Resultados del lote:")
    print(f"  Bytes acumulados: {len(data):,}")
    estado = "OK" if shannon >= MIN_SHANNON else "BAJO"
    print(f"  Shannon entropy:  {shannon:.4f} bits/byte  [{estado}]")

    if shannon < MIN_SHANNON:
        print(f"\nADVERTENCIA: Shannon {shannon:.4f} < {MIN_SHANNON} bits/byte")
        print("  ¿Está la lámpara caliente y con el fluido en movimiento?")
        print("  El archivo NO se escribirá — entropía insuficiente.")
        return False

    if write_entropy_file(data, OUTPUT_PATH, TARGET_FRAMES):
        size = os.path.getsize(OUTPUT_PATH)
        print(f"  Archivo escrito:  {OUTPUT_PATH}")
        print(f"  Tamaño en disco:  {size:,} bytes")
        print(f"[LAVA_ENTROPY] Lote completado [OK]")
        return True

    return False


def run_continuous(camera_index: int = 0):
    """Loop infinito — genera un lote cada INTERVAL_SECS segundos."""
    print(f"[LAVA_ENTROPY] Modo continuo — lote cada {INTERVAL_SECS}s ({INTERVAL_SECS//60} min)")
    print(f"[LAVA_ENTROPY] Salida: {OUTPUT_PATH}")
    print("Presiona Ctrl+C para detener\n")

    lotes_ok   = 0
    lotes_fail = 0

    while True:
        try:
            ok = run_once(camera_index)
            if ok:
                lotes_ok += 1
            else:
                lotes_fail += 1

            print(f"\n[LAVA_ENTROPY] Stats acumuladas: {lotes_ok} OK, {lotes_fail} fallidos")
            print(f"[LAVA_ENTROPY] Próximo lote en {INTERVAL_SECS}s "
                  f"({time.strftime('%H:%M:%S', time.localtime(time.time() + INTERVAL_SECS))})...\n")
            time.sleep(INTERVAL_SECS)

        except KeyboardInterrupt:
            print(f"\n[LAVA_ENTROPY] Detenido por el usuario — "
                  f"{lotes_ok} lotes generados, {lotes_fail} fallidos")
            sys.exit(0)


def list_cameras():
    """Detecta y muestra todas las cámaras disponibles."""
    print("Buscando cámaras disponibles (índices 0-4)...")
    found = 0
    for i in range(5):
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            ret, frame = cap.read()
            if ret:
                h, w = frame.shape[:2]
                print(f"  Camara {i}: {w}x{h} [OK]")
                found += 1
            else:
                print(f"  Cámara {i}: abre pero no lee frames")
            cap.release()
        else:
            print(f"  Cámara {i}: no disponible")
    if found == 0:
        print("\nNo se encontró ninguna cámara.")
        print("Verifica que la webcam esté conectada y no en uso por otra app.")
    else:
        print(f"\n{found} cámara(s) encontrada(s).")
        print(f"Uso: python entropy.py --camera <índice>")


# ── ENTRY POINT ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description='LAVA_ENTROPY — Extractor de entropía de lámpara de lava',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
  python entropy.py --list-cameras     # detectar cámaras disponibles
  python entropy.py --test             # test de un lote con stats
  python entropy.py --once             # generar un lote y salir
  python entropy.py                    # modo continuo (cada 5 min)
  python entropy.py --camera 1         # usar cámara índice 1
        """
    )
    parser.add_argument(
        '--camera', type=int, default=CAMERA_INDEX,
        help=f'Índice de la cámara (default: {CAMERA_INDEX})'
    )
    parser.add_argument(
        '--once', action='store_true',
        help='Generar solo un lote y salir (exit 0 = éxito, 1 = fallo)'
    )
    parser.add_argument(
        '--test', action='store_true',
        help='Modo test: captura 1 lote, muestra estadísticas y sale'
    )
    parser.add_argument(
        '--list-cameras', action='store_true',
        help='Listar cámaras disponibles y salir'
    )
    args = parser.parse_args()

    if args.list_cameras:
        list_cameras()
        return

    if args.test or args.once:
        ok = run_once(args.camera, verbose=True)
        sys.exit(0 if ok else 1)
    else:
        run_continuous(args.camera)


if __name__ == '__main__':
    main()
