import os
from dataclasses import dataclass
from zoneinfo import ZoneInfo
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()
TZ = ZoneInfo("Asia/Kolkata")

def today():
    return datetime.now(TZ).date()

@dataclass(frozen=True)
class Settings:
    url: str
    key: str

    @classmethod
    def load(cls):
        return cls(os.getenv("SUPABASE_URL", ""), os.getenv("SUPABASE_ANON_KEY", ""))

    @property
    def ready(self):
        return bool(self.url and self.key and self.url.startswith(("https://", "http://localhost:", "http://127.0.0.1:", "http://host.docker.internal:")))
