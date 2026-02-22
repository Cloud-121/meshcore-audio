import os, math, struct, asyncio, subprocess, base64, zlib
from meshcore import MeshCore

def compress_audio(input_mp3):
    raw_pcm = "temp.raw"
    bit_file = "output.bit"
    try:
        # Step 1: Normalize and Noise Gate
        # 1200bps is way clearer than 450bps but still needs clean input
        subprocess.run([
            'ffmpeg', '-y', '-i', input_mp3, 
            '-af', 'highpass=f=200, lowpass=f=3200, compand, volume=1.5', 
            '-f', 's16le', '-ar', '6000', '-ac', '1', raw_pcm
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        
        # Step 2: Encode at 1200bps (48 bits/6 bytes per frame)
        subprocess.run(['c2enc', '450', raw_pcm, bit_file], check=True)
        with open(bit_file, "rb") as f:
            return f.read()
    finally:
        for f in [raw_pcm, bit_file]:
            if os.path.exists(f): os.remove(f)

async def main(data, contact_id):
    meshcore = await MeshCore.create_serial("/dev/ttyUSB0")
    
    # 96 bytes = 16 frames exactly (1200bps mode)
    CHUNK_SIZE = 96 
    data_len = len(data)
    num_data_packets = math.ceil(data_len / CHUNK_SIZE)
    session_id = os.urandom(2) 

    data_chunks = []
    for i in range(num_data_packets):
        chunk = data[i*CHUNK_SIZE : (i+1)*CHUNK_SIZE]
        if len(chunk) < CHUNK_SIZE:
            chunk = chunk.ljust(CHUNK_SIZE, b'\x00')
        data_chunks.append(chunk)

    parity_chunk = bytearray(CHUNK_SIZE)
    for p in data_chunks:
        for i in range(CHUNK_SIZE):
            parity_chunk[i] ^= p[i]
    
    all_packets = data_chunks + [bytes(parity_chunk)]
    total_count = len(all_packets)

    print(f"[*] Sending Session {session_id.hex()} | {total_count} packets")

    for i, chunk in enumerate(all_packets):
        checksum = zlib.crc32(chunk) & 0xffffffff
        header = struct.pack("!2sBBHI", session_id, total_count, i, data_len, checksum)
        payload = base64.b64encode(header + chunk).decode('utf-8')
        
        await meshcore.commands.send_msg(contact_id, payload)
        print(f"Sent {i+1}/{total_count}")
        # Mesh stability delay
        await asyncio.sleep(1.1) 

if __name__ == "__main__":
    audio = compress_audio("audio.mp3")
    if audio:
        asyncio.run(main(audio, "0958fb0f2ca4d893dbb5893bf4ba0a53d07fa0d793d71f"))