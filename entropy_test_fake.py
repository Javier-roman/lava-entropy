"""
LAVA_ENTROPY — Test fake (sin cámara)
Genera bytes aleatorios con alta entropía (~8.0 bits/byte) y los escribe
al mismo path que usa entropy.py, para testear que entropy:ingest funciona
sin necesidad de tener la cámara ni la lámpara conectada.
"""

import os
import json
import math
import secrets

OUTPUT_PATH   = os.environ.get("LAVA_ENTROPY_OUTPUT", r"storage\lava\entropy.txt")
FAKE_FRAMES   = 150   # simula los mismos frames que entropy.py captura

# ── GENERAR DATOS ─────────────────────────────────────────────────────────────
os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)

# secrets.token_bytes usa el CSPRNG del SO — entropía real ~8.0 bits/byte
data = secrets.token_bytes(2048)

# ── CALCULAR SHANNON LOCAL ────────────────────────────────────────────────────
frequencies = [0] * 256
for byte in data:
    frequencies[byte] += 1
length = len(data)
shannon = 0.0
for count in frequencies:
    if count > 0:
        p = count / length
        shannon -= p * math.log2(p)
shannon = round(shannon, 4)

# ── ESCRITURA ATÓMICA (datos + sidecar .meta) ────────────────────────────────
tmp_path = OUTPUT_PATH + '.tmp'
with open(tmp_path, 'wb') as f:
    f.write(data)
os.replace(tmp_path, OUTPUT_PATH)

meta_path = OUTPUT_PATH + '.meta'
tmp_meta  = meta_path + '.tmp'
with open(tmp_meta, 'w') as f:
    json.dump({'frames': FAKE_FRAMES, 'bytes': len(data), 'version': '1.0'}, f)
os.replace(tmp_meta, meta_path)

# ── REPORTE ───────────────────────────────────────────────────────────────────
estado = "OK" if shannon >= 6.5 else "BAJO"
print()
print("=" * 54)
print("  LAVA_ENTROPY - Test Fake (sin camara)")
print("=" * 54)
print()
print(f"  Bytes generados:  {len(data):,}")
print(f"  Shannon entropy:  {shannon:.4f} bits/byte  [{estado}]")
print(f"  Ruta:             {OUTPUT_PATH}")
print()
print("  Ahora ejecuta en otra terminal:")
print("    php artisan entropy:ingest")
print()
print("  Deberia mostrar:")
print("    ENTROPY_INGESTED: X.XX bits/byte, 2048 bytes")
print()
