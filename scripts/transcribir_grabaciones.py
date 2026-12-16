#!/usr/bin/env python3
"""
Transcribe las grabaciones WAV nuevas de Asterisk con whisper.cpp.

Uso:
    sudo python3 scripts/transcribir_grabaciones.py          # vigila en bucle
    sudo python3 scripts/transcribir_grabaciones.py --once   # realiza el script una única vez

Por cada archivo .wav se genera un .txt con el mismo nombre. Los WAV que ya
tienen su .txt se ignoran, por lo que no se transcriben dos veces.
"""

import argparse # procesa opciones
import os # realizar operaciones del sistema
import shutil # realizar operaciones sobre archivos
import subprocess # ejecutar procesos externos (FFmpeg/Whisper)
import sys # enviar errores
import tempfile # crear archivos temporales
import time # Ver antiguedad de los archivos
from pathlib import Path # facilita trabajar con rutas

MONITOR_DIR = Path("/var/spool/asterisk/monitor") # Ruta de grabaciones
WHISPER_BIN = Path("/etc/whisper/whisper.cpp/build/bin/whisper-cli") # Ruta del ejecutable
WHISPER_MODEL = Path("/etc/whisper/whisper.cpp/models/ggml-small.bin") # Ruta del modelo de Whisper
FFMPEG_BIN = Path(shutil.which("ffmpeg") or "/usr/bin/ffmpeg") # Ruta de FFmpeg


def ruta_txt(wav: Path, salida: Path | None) -> Path:
    """Devuelve el .txt que corresponde a una grabación."""
    if salida is None:
        return wav.with_suffix(".txt")
    return salida / (wav.stem + ".txt")

def transcribir(wav: Path, args) -> bool:
    txt = ruta_txt(wav, args.salida)

    # Si el txt ya existe no lo transcribe
    if txt.exists():
        return False

    # Evita procesar un WAV que Asterisk todavía está escribiendo.
    # Comprueba cuando se modifico por última vez para saber si Asterisk está modificando
    if time.time() - wav.stat().st_mtime < args.espera:
        return False

    txt.parent.mkdir(parents=True, exist_ok=True)
    base = txt.with_suffix("")

    # Crea un archivo temporal para pasarlo a 16kHz mono, lo ideal para Whisper.cpp
    fd, nombre_temporal = tempfile.mkstemp(prefix="voxibd-", suffix=".wav")
    os.close(fd)
    temporal = Path(nombre_temporal)

    # Utiliza FFmpeg para transformar el WAV temporal a 16kHz, en caso de que haya un error se notifica en terminal
    try:
        conversion = subprocess.run(
            [str(args.ffmpeg), "-y", "-loglevel", "error", "-i", str(wav),
             "-ar", "16000", "-ac", "1", str(temporal)],
            capture_output=True, text=True,
        )
        if conversion.returncode != 0:
            print(f"ERROR al convertir {wav.name}: {conversion.stderr.strip()}", file=sys.stderr, flush=True)
            return False
    # Se transcripbe con Whisper.cpp
        comando = [
            str(args.whisper),
            "-m", str(args.modelo),
            "-f", str(temporal),
            "-l", args.idioma,
            "-otxt",
            "-of", str(base),
            "-nt",
            "-np",
        ]

        print(f"Transcribiendo {wav.name} ...", flush=True)
        resultado = subprocess.run(comando, capture_output=True, text=True)

        if resultado.returncode != 0:
            print(f"ERROR al transcribir {wav.name}: {resultado.stderr.strip()}", file=sys.stderr, flush=True)
            return False

        if not txt.exists():
            print(f"ERROR: whisper.cpp no generó {txt}", file=sys.stderr, flush=True)
            return False

        # Confirma que la transcripción se ha generado correctamente
        # Se elimina el archivo temporal, tanto si hay exito como si hay error
        print(f"OK -> {txt}", flush=True)
        return True
    finally:
        temporal.unlink(missing_ok=True)

# Muestra la cantidad de transcripciones procesadas
def procesar_pendientes(args) -> int:
    total = 0
    for wav in sorted(args.directorio.glob("*.wav"), key=lambda p: p.stat().st_mtime):
        if transcribir(wav, args):
            total += 1
    return total

# Programa principal, declara todas las opciones disponibles, verifica que existan whisper y ffmpeg
def main() -> int:
    parser = argparse.ArgumentParser(description="Transcribe grabaciones WAV de Asterisk con whisper.cpp")
    parser.add_argument("--once", action="store_true", help="procesa las grabaciones pendientes y termina")
    parser.add_argument("--intervalo", type=int, default=10, help="segundos entre revisiones en modo vigilancia (por defecto: 10)")
    parser.add_argument("--espera", type=int, default=3, help="segundos mínimos desde la última modificación del WAV (por defecto: 3)")
    parser.add_argument("--idioma", default="es", help="idioma para whisper.cpp (por defecto: es; usa auto para detectar)")
    parser.add_argument("--directorio", type=Path, default=MONITOR_DIR, help=f"directorio de grabaciones (por defecto: {MONITOR_DIR})")
    parser.add_argument("--salida", type=Path, default=None, help="directorio para los .txt (por defecto: junto al WAV)")
    parser.add_argument("--whisper", type=Path, default=WHISPER_BIN, help=f"binario whisper-cli (por defecto: {WHISPER_BIN})")
    parser.add_argument("--modelo", type=Path, default=WHISPER_MODEL, help=f"modelo ggml (por defecto: {WHISPER_MODEL})")
    parser.add_argument("--ffmpeg", type=Path, default=FFMPEG_BIN, help=f"binario ffmpeg (por defecto: {FFMPEG_BIN})")
    args = parser.parse_args()

    if not args.directorio.is_dir():
        print(f"ERROR: no existe el directorio {args.directorio}", file=sys.stderr)
        return 1
    if not args.whisper.is_file():
        print(f"ERROR: no existe el binario {args.whisper}", file=sys.stderr)
        return 1
    if not args.modelo.is_file():
        print(f"ERROR: no existe el modelo {args.modelo}", file=sys.stderr)
        return 1
    if not args.ffmpeg.is_file():
        print(f"ERROR: no existe el binario {args.ffmpeg}", file=sys.stderr)
        return 1

    if args.once:
        total = procesar_pendientes(args)
        print(f"Grabaciones transcritas: {total}")
        return 0

    print(f"Vigilando {args.directorio} cada {args.intervalo} s. Pulsa Ctrl+C para salir.", flush=True)
    try:
        while True:
            procesar_pendientes(args)
            time.sleep(args.intervalo)
    except KeyboardInterrupt:
        print("\nSaliendo.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
