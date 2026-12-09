import json
import base64
import time
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import getpass

def get_derived_key(user_password: str) -> bytes:
    """Derive encryption key from user password using the same salt as the app."""
    # Hardcoded salt from src/session_manager.py
    EXPORT_KEY_SALT = b"hll-geofences-salt"
    
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=EXPORT_KEY_SALT,
        iterations=1000,
    )
    return base64.urlsafe_b64encode(kdf.derive(user_password.encode()))

def decrypt_export_verification():
    print("=== HLL Geofences Session Decryptor ===")
    print("Use this to verify the contents of an exported session string.")
    print("")
    
    # 1. Get the encrypted string
    encrypted_str = input("Enter the Encrypted Session String: ").strip()
    if not encrypted_str:
        print("Error: Empty input.")
        return

    # 2. Get the password
    # Using input() instead of getpass here might be easier for pasting, 
    # but let's stick to standard input.
    password = input("Enter the Secret Password used to encrypt it: ").strip()
    
    try:
        # 3. Derive key
        key = get_derived_key(password)
        f = Fernet(key)
        
        # 4. Decrypt
        decrypted_data = f.decrypt(encrypted_str.encode())
        packet = json.loads(decrypted_data.decode())
        
        print("\nSUCCESS! Decrypted successfully.")
        print("-" * 40)
        
        # 5. Analyze Packet
        data = packet.get("data", {})
        exported_at = packet.get("exported_at")
        expires_at = packet.get("expires_at")
        
        if exported_at:
            print(f"Exported At: {time.ctime(exported_at)}")
        if expires_at:
            print(f"Expires At:  {time.ctime(expires_at)}")
            if time.time() > expires_at:
                print("STATUS:      [EXPIRED]")
            else:
                remaining = int((expires_at - time.time()) / 60)
                print(f"STATUS:      [VALID] ({remaining} min remaining)")
        else:
            print("Expires At:  Never")
            
        print("\nSession Data:")
        print(json.dumps(data, indent=4))
        print("-" * 40)

    except Exception as e:
        print(f"\nDECRYPTION FAILED: {e}")
        print("Please check if the password is correct or if the string is complete.")

if __name__ == "__main__":
    decrypt_export_verification()
