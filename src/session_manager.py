import json
import os
import time
import base64
import yaml
from typing import List, Optional, Dict
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import uuid

class SessionManager:
    """Manages RCON server sessions, persistent storage, and encrypted exports."""
    
    SESSIONS_FILE = "sessions.json"
    EXPORT_KEY_SALT = b"hll-geofences-salt" # Hardcoded salt for internal obfuscation
    
    def __init__(self):
        self.sessions: List[Dict] = []
        self.current_session_id: Optional[str] = None
        self._load_sessions()
        self._migrate_config_yml()

    def _get_internal_key(self) -> bytes:
        """Internal key for obfuscating sessions.json (basic protection)."""
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=self.EXPORT_KEY_SALT,
            iterations=1000,
        )

        # Bind key to the specific machine to prevent copying sessions.json
        machine_id = str(uuid.getnode()).encode()
        return base64.urlsafe_b64encode(kdf.derive(b"internal-app-secret" + machine_id))

    def _load_sessions(self):
        if os.path.exists(self.SESSIONS_FILE):
            try:
                with open(self.SESSIONS_FILE, 'rb') as f:
                    raw_data = f.read()
                
                # Attempt to decrypt
                try:
                    f_crypt = Fernet(self._get_internal_key())
                    decrypted = f_crypt.decrypt(raw_data)
                    data = json.loads(decrypted.decode())
                except Exception:
                    # Fallback for plain JSON (migration)
                    try:
                        data = json.loads(raw_data.decode())
                        # Re-save as encrypted immediately
                        self.sessions = data.get("sessions", [])
                        self.current_session_id = data.get("last_session_id")
                        self.save_settings()
                        return
                    except:
                        raise ValueError("Data is neither encrypted nor valid JSON")

                self.sessions = data.get("sessions", [])
                self.current_session_id = data.get("last_session_id")
            except Exception as e:
                print(f"Error loading sessions: {e}")
                self.sessions = []

    def save_settings(self):
        data = {
            "sessions": self.sessions,
            "last_session_id": self.current_session_id
        }
        try:
            f_crypt = Fernet(self._get_internal_key())
            encrypted = f_crypt.encrypt(json.dumps(data).encode())
            with open(self.SESSIONS_FILE, 'wb') as f:
                f.write(encrypted)
        except Exception as e:
            print(f"Error saving sessions: {e}")

    def _migrate_config_yml(self):
        """Migrate existing config.yml to sessions if it's the first run."""
        if not self.sessions and os.path.exists("config.yml"):
            try:
                with open("config.yml", 'r') as f:
                    config = yaml.safe_load(f)
                    servers = config.get("Servers", [])
                    for i, s in enumerate(servers):
                        session = {
                            "id": f"migrated_{i}_{int(time.time())}",
                            "name": f"Default Server {i+1}",
                            "host": s.get("Host"),
                            "port": s.get("Port"),
                            "password": s.get("Password"),
                            "crcon_url": s.get("CrconWsUrl"),
                            "crcon_token": s.get("CrconApiToken"),
                            "auto_connect": True
                        }
                        self.sessions.append(session)
                    self.save_settings()
            except Exception as e:
                print(f"Migration error: {e}")

    def add_session(self, name, host, port, password, crcon_url, crcon_token, auto_connect=False, **kwargs):
        session = {
            "id": f"session_{int(time.time())}",
            "name": name,
            "host": host,
            "port": port,
            "password": password,
            "crcon_url": crcon_url,
            "crcon_token": crcon_token,
            "auto_connect": auto_connect,
            "created_at": kwargs.get("created_at", int(time.time())),
            "expires_at": kwargs.get("expires_at"),
            "is_imported": kwargs.get("is_imported", False)
        }
        # Filter out Nones to keep clean
        if session["expires_at"] is None: del session["expires_at"]
        
        self.sessions.append(session)
        self.save_settings()
        return session

    def update_session(self, session_id, **kwargs):
        for s in self.sessions:
            if s['id'] == session_id:
                s.update(kwargs)
                self.save_settings()
                return True
        return False

    def delete_session(self, session_id):
        self.sessions = [s for s in self.sessions if s['id'] != session_id]
        if self.current_session_id == session_id:
            self.current_session_id = None
        self.save_settings()

    def set_active_session(self, session_id):
        self.current_session_id = session_id
        self.save_settings()

    def get_active_session(self) -> Optional[Dict]:
        """Get current session, enforcing expiration."""
        candidates = []
        if self.current_session_id:
            candidates = [s for s in self.sessions if s['id'] == self.current_session_id]
        
        # If no explicit current, try auto-connect
        if not candidates:
            candidates = [s for s in self.sessions if s.get("auto_connect")]
            
        if not candidates: return None
        
        session = candidates[0]
        
        # Check Expiry
        if session.get("expires_at"):
            if time.time() > session["expires_at"]:
                print(f"Session {session.get('name')} expired. Deleting.")
                self.delete_session(session['id'])
                return None
        
        return session

    def export_session(self, session_id: str, secret_key: str, expiry_hours: Optional[int] = None) -> str:
        """Export session to an encrypted string."""
        session = next((s for s in self.sessions if s['id'] == session_id), None)
        if not session: return ""
        
        # Prepare data packet
        packet = {
            "data": session,
            "exported_at": int(time.time()),
            "expires_at": int(time.time() + expiry_hours * 3600) if expiry_hours else None
        }
        
        # Derive key from user secret
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=self.EXPORT_KEY_SALT,
            iterations=1000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(secret_key.encode()))
        f = Fernet(key)
        
        encrypted_data = f.encrypt(json.dumps(packet).encode())
        return encrypted_data.decode()

    def import_session(self, encrypted_str: str, secret_key: str) -> Dict:
        """Decrypt and validate an imported session string."""
        try:
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=self.EXPORT_KEY_SALT,
                iterations=1000,
            )
            key = base64.urlsafe_b64encode(kdf.derive(secret_key.encode()))
            f = Fernet(key)
            
            decrypted_data = f.decrypt(encrypted_str.encode())
            packet = json.loads(decrypted_data.decode())
            
            # Check expiry of the transfer packet
            expires_at = packet.get("expires_at")
            if expires_at and time.time() > expires_at:
                raise ValueError("Session file has expired.")
            
            data = packet.get("data")
            # INJECT expiration into the session data itself so it persists
            if expires_at:
                data["expires_at"] = expires_at
                
            # INJECT creation time
            if packet.get("exported_at"):
                data["created_at"] = packet["exported_at"]
                
            # Mark as imported to prevent re-export
            data["is_imported"] = True
                
            return data
        except Exception as e:
            raise ValueError(f"Invalid export file or wrong password: {e}")
