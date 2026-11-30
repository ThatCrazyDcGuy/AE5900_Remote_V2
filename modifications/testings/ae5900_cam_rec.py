#!/usr/bin/env python3
"""Enter = Aufnahme starten, Enter = stoppen. Nur Video, kein Ton (-an).
Aufruf: python3 ae5900_cam_rec.py [--dev /dev/video0] [--res 1280x720] [--fps 15] [--out menue.mp4]
Vorher die Kamera im AE-5900-Remote abschalten (Setup: Kamera aus), sonst ist das Geraet belegt.
Benoetigt ffmpeg (sudo apt install ffmpeg)."""
import argparse, subprocess, sys, shutil
ap = argparse.ArgumentParser()
ap.add_argument('--dev', default='/dev/video0'); ap.add_argument('--res', default='1280x720')
ap.add_argument('--fps', default='15'); ap.add_argument('--out', default='menue.mp4')
a = ap.parse_args()
if not shutil.which('ffmpeg'): sys.exit('ffmpeg fehlt: sudo apt install ffmpeg')
input(f'Enter = Aufnahme starten ({a.dev}, {a.res}, {a.fps} fps) ... ')
cmd = ['ffmpeg', '-y', '-loglevel', 'warning', '-f', 'v4l2', '-framerate', a.fps, '-video_size', a.res,
       '-i', a.dev, '-an', '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '23', '-pix_fmt', 'yuv420p', a.out]
p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
try:
    input('Aufnahme laeuft - jetzt durchs Menue scrollen. Enter = Stopp ... ')
finally:
    try: p.stdin.write(b'q'); p.stdin.flush()
    except Exception: pass
    try: p.wait(timeout=10)
    except Exception: p.kill()
print('Gespeichert:', a.out)
