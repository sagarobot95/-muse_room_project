"""Makes one file of a take to send to someone or to use elsewhere. The ending of the target chooses the format.

share.py <mix.wav> <target.mp3 | .flac | .m4a | .aiff>
flac, m4a (Apple Lossless) and aiff hold exactly the sound of mix.wav: 48 kHz, 24-bit, nothing changed.
mp3: only the volume is raised, by one fixed amount, to about -14 LUFS or until the peaks reach -1.5 dB. No limiter or compression.
"""
import os
import re
import subprocess
import sys

LOUDNESS, PEAK = -14, -1.5
LOSSLESS = {"flac": ["-c:a", "flac", "-sample_fmt", "s32", "-bits_per_raw_sample", "24"], "m4a": ["-c:a", "alac", "-sample_fmt", "s32p", "-bits_per_raw_sample", "24", "-f", "ipod"],
            "aiff": ["-c:a", "pcm_s24be", "-f", "aiff"]}
LARGEST = 15e6                  # bytes: WhatsApp takes audio up to 16 MB


def gain(source):
    """How much louder the sound must be, in dB, to be as loud as other music."""
    out = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-i", source, "-af", "ebur128=peak=true", "-f", "null", "-"],
                         capture_output=True, text=True, check=True).stderr
    end = out[out.rindex("Summary:"):]
    loud, peak = (float(re.search(p, end)[1]) for p in (r"I:\s+(-?[\d.]+|-inf) LUFS", r"Peak:\s+(-?[\d.]+|-inf) dBFS"))
    if peak < -70:
        raise ValueError("this mix is silent")
    return min(LOUDNESS - loud, PEAK - peak)


def make(source, target):
    kind, part = target.rsplit(".", 1)[1], target + ".part"
    if kind in LOSSLESS:
        how = LOSSLESS[kind] if "-f" in LOSSLESS[kind] else [*LOSSLESS[kind], "-f", kind]
        subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", source, "-map_metadata", "-1", *how, part], check=True)
        os.replace(part, target)
        return
    louder = gain(source)
    seconds = (os.path.getsize(source) - 44) / 6 / 48000
    rate = next((r for r in (320, 256, 192, 160) if r * 125 * seconds < LARGEST), 128)
    subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", source, "-map_metadata", "-1", "-af", f"volume={louder:.2f}dB",
                    "-c:a", "libmp3lame", "-b:a", f"{rate}k", "-f", "mp3", part], check=True)
    os.replace(part, target)
    print(f"{louder:+.1f} dB, {rate} kbit/s")


if __name__ == "__main__":
    make(*sys.argv[1:])
