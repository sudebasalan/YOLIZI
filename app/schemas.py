"""Otobüsten gelen geçiş paketi. Aynı JSON, MQTT mesajı gövdesi olarak da kullanılabilir."""
from datetime import datetime
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field, field_validator

Lat = Annotated[float, Field(ge=-90, le=90)]
Lon = Annotated[float, Field(ge=-180, le=180)]


class Observation(BaseModel):
    type: Literal["cukur", "cop", "cizgi", "lamba"]
    lat: Lat
    lon: Lon
    heading: Optional[float] = Field(None, ge=0, le=360)
    severity: float = Field(ge=0, le=100)
    confidence: float = Field(ge=0, le=1)
    vibration: Optional[float] = Field(None, ge=0, le=20)
    trace: Optional[list[Annotated[float, Field(ge=-20, le=20)]]] = Field(None, min_length=70, max_length=70)      # titresim.py
    photo: Optional[str] = Field(None, pattern=r"^(ornek|kare):[a-z0-9-]{1,40}$")      # fotolar.py


class BusPass(BaseModel):
    pass_id: str = Field(min_length=1, max_length=80)
    bus_id: str = Field(min_length=1, max_length=40)
    line: str = Field(min_length=1, max_length=80)
    daily_trips: int = Field(30, ge=0, le=1000)
    timestamp: datetime
    night: bool = False
    source: Literal["simulasyon", "kamera", "cihaz", "telefon"] = "simulasyon"
    track: list[tuple[Lat, Lon]] = Field(default_factory=list, max_length=5000)
    observations: list[Observation] = Field(default_factory=list, max_length=500)

    @field_validator("timestamp")
    @classmethod
    def drop_timezone(cls, v):
        return v.astimezone().replace(tzinfo=None) if v.tzinfo else v
