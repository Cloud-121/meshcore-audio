import asyncio, base64, subprocess, os, struct, zlib
from meshcore import MeshCore, EventType

INCOMING_BUFFER = {}

def decode_audio(full_binary_data, session_id, original_len):
    if not os.path.exists("audio"): os.makedirs("audio")
    # Exact truncation is vital to prevent noise at the end
    clean_data = full_binary_data[:original_len]
    
    sid_str = session_id.hex()
    bit_file, raw_file = f"{sid_str}.bit", f"{sid_str}.raw"
    output_mp3 = f"audio/msg_{sid_str}.mp3"

    try:
        with open(bit_file, "wb") as f: f.write(clean_data)
        
        # Must use '1200' to match the sender
        subprocess.run(['c2dec', '450', bit_file, raw_file], check=True)
        
        subprocess.run([
            'ffmpeg', '-y', '-f', 's16le', '-ar', '6000', '-ac', '1', '-i', raw_file,
            '-af', 'volume=1.8', output_mp3
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        
        print(f"\n[!] SUCCESS: {output_mp3}")
    except Exception as e: print(f"\n[X] Decoder Error: {e}")
    finally:
        for f in [bit_file, raw_file]:
            if os.path.exists(f): os.remove(f)

async def handle_packet(encoded_text):
    try:
        raw = base64.b64decode(encoded_text.strip())
        if len(raw) < 10: return 
        
        sid, total, idx, orig_len, expected_crc = struct.unpack("!2sBBHI", raw[:10])
        payload = raw[10:]

        # Check for corruption
        if zlib.crc32(payload) & 0xffffffff != expected_crc:
            print(f"[*] Corrupt packet {idx} ignored.")
            return

        if sid not in INCOMING_BUFFER:
            INCOMING_BUFFER[sid] = {"total": total, "chunks": {}, "orig_len": orig_len}

        INCOMING_BUFFER[sid]["chunks"][idx] = payload
        print(f"[{sid.hex()}] Progress: {len(INCOMING_BUFFER[sid]['chunks'])}/{total}  ", end='\r')

        # Check if complete (or healable)
        if len(INCOMING_BUFFER[sid]["chunks"]) >= (total - 1):
            received_indices = set(INCOMING_BUFFER[sid]["chunks"].keys())
            missing = list(set(range(total)) - received_indices)

            if len(missing) == 1:
                m_idx = missing[0]
                recovered = bytearray(len(payload))
                for c_data in INCOMING_BUFFER[sid]["chunks"].values():
                    for i in range(len(c_data)): recovered[i] ^= c_data[i]
                INCOMING_BUFFER[sid]["chunks"][m_idx] = bytes(recovered)
                print(f"\n[{sid.hex()}] Healed packet {m_idx}")

            # Verify we have all data packets (0 to total-2)
            final_bin = b""
            can_assemble = True
            for i in range(total - 1):
                if i in INCOMING_BUFFER[sid]["chunks"]:
                    final_bin += INCOMING_BUFFER[sid]["chunks"][i]
                else:
                    can_assemble = False
            
            if can_assemble:
                decode_audio(final_bin, sid, INCOMING_BUFFER[sid]["orig_len"])
                # CRITICAL: Remove from buffer so it doesn't loop
                del INCOMING_BUFFER[sid]

    except Exception as e: pass

async def main():
    mesh = await MeshCore.create_serial("/dev/ttyUSB1")
    print("[*] Monitoring Mesh for Audio...")
    while True:
        res = await mesh.commands.get_msg()
        if res.type == EventType.CONTACT_MSG_RECV:
            await handle_packet(res.payload['text'])
        await asyncio.sleep(0.1)

if __name__ == "__main__":
    asyncio.run(main())