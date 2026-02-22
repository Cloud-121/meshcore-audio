import os, math, struct, asyncio, subprocess, base64, zlib
from pydub import AudioSegment
import noisereduce as nr
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.style as style

input_mp3 = "audio.mp3"
raw_pcm = "temp.raw"
raw_file = "temp.raw"
bit_file = "output.bit"
output_mp3 = "output.mp3"

try:
        subprocess.run([
            'ffmpeg', '-y', '-i', input_mp3, 
            '-af', 'highpass=f=1200, lowpass=f=2000, compand, volume=2.4', 
            '-f', 's16le', '-ar', '8000', '-ac', '1', raw_pcm
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        
        # Step 2: Encode at 1200bps (48 bits/6 bytes per frame)
        subprocess.run(['c2enc', '700C', raw_pcm, bit_file], check=True)

        
        print(f"amount of bytes: {os.path.getsize(bit_file)}")
        print(f"sending in {math.ceil(os.path.getsize(bit_file) / 120)} packets")

                # Must use '1200' to match the sender
        subprocess.run(['c2dec', '700C', bit_file, raw_file], check=True)
        
        subprocess.run([
            'ffmpeg', '-y', '-f', 's16le', '-ar', '8000', '-ac', '1', '-i', raw_file,
            '-af', 'volume=8', output_mp3
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


        style.use('ggplot')

        # Load audio file
        audio = AudioSegment.from_file("output.mp3")

        # Convert audio to numpy array
        samples = np.array(audio.get_array_of_samples())
        # Reduce noise
        try:
            reduced_noise = nr.reduce_noise(samples, sr=audio.frame_rate)
        except RuntimeError as e:
            print(f"\n[X] Noise reduction failed: {e}")


        # Convert reduced noise signal back to audio
        reduced_audio = AudioSegment(
            (reduced_noise * 3).astype(np.int16).tobytes(), 
            frame_rate=audio.frame_rate, 
            sample_width=audio.sample_width, 
            channels=audio.channels
        )

        # Save reduced audio to file
        reduced_audio.export("output_clean.mp3", format="mp3")

except Exception as e: print(f"\n[X] Decoder Error: {e}")