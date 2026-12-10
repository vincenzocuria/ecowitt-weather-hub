import os
from pathlib import Path

# Carica automaticamente il file .env dalla radice del progetto se presente
_env_file = Path(__file__).resolve().parent.parent / ".env"
if _env_file.exists():
    with open(_env_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip("'\"")
                if k not in os.environ or os.environ[k] == "":
                    os.environ[k] = v

class Settings:

    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8080"))
    DATA_DIR: str = os.getenv("DATA_DIR", "./data")
    
    # Watchdog Stazione Offline (minuti di assenza dati prima dell'allerta)
    STATION_OFFLINE_TIMEOUT_MIN: int = int(os.getenv("STATION_OFFLINE_TIMEOUT_MIN", "10"))
    # Backup notturno del database: cartella (vuota = DATA_DIR/backups) e numero di copie da tenere
    DB_BACKUP_DIR: str = os.getenv("DB_BACKUP_DIR", "")
    DB_BACKUP_KEEP: int = int(os.getenv("DB_BACKUP_KEEP", "7"))
    # Timer dispositivi: tentativi, attesa tra i tentativi, ritardo massimo oltre il quale non si esegue più
    SCHEDULE_MAX_ATTEMPTS: int = int(os.getenv("SCHEDULE_MAX_ATTEMPTS", "3"))
    SCHEDULE_RETRY_DELAY_SEC: int = int(os.getenv("SCHEDULE_RETRY_DELAY_SEC", "60"))
    SCHEDULE_MAX_LATE_MIN: int = int(os.getenv("SCHEDULE_MAX_LATE_MIN", "30"))
    
    # Soglie Allarmi Standard
    SOIL_MOISTURE_LOW_THRESHOLD: float = float(os.getenv("SOIL_MOISTURE_LOW_THRESHOLD", "25.0"))
    SOIL_MOISTURE_HIGH_THRESHOLD: float = float(os.getenv("SOIL_MOISTURE_HIGH_THRESHOLD", "75.0"))
    LIGHTNING_MAX_DISTANCE_KM: float = float(os.getenv("LIGHTNING_MAX_DISTANCE_KM", "30.0"))
    TEMP_FREEZE_THRESHOLD_C: float = float(os.getenv("TEMP_FREEZE_THRESHOLD_C", "1.0"))
    TEMP_HEAT_THRESHOLD_C: float = float(os.getenv("TEMP_HEAT_THRESHOLD_C", "38.0"))
    TROPICAL_NIGHT_TEMP_THRESHOLD_C: float = float(os.getenv("TROPICAL_NIGHT_TEMP_THRESHOLD_C", "20.0"))
    SUPER_TROPICAL_NIGHT_TEMP_THRESHOLD_C: float = float(os.getenv("SUPER_TROPICAL_NIGHT_TEMP_THRESHOLD_C", "25.0"))
    RAIN_RATE_ALERT_MM_HR: float = float(os.getenv("RAIN_RATE_ALERT_MM_HR", "5.0"))
    
    # Soglie Eventi Anomali
    PRESSURE_DROP_3H_THRESHOLD: float = float(os.getenv("PRESSURE_DROP_3H_THRESHOLD", "3.0"))     # Calo >= 3 hPa in 3h -> burrasca (standard WMO/nautico)
    TEMP_DROP_1H_THRESHOLD: float = float(os.getenv("TEMP_DROP_1H_THRESHOLD", "5.5"))           # Crollo >= 5.5°C in 1h
    TEMP_RISE_1H_THRESHOLD: float = float(os.getenv("TEMP_RISE_1H_THRESHOLD", "5.5"))           # Impennata >= 5.5°C in 1h
    TEMP_ANOMALY_SOLAR_FILTER_ENABLED: bool = os.getenv("TEMP_ANOMALY_SOLAR_FILTER_ENABLED", "true").lower() in ("true", "1", "yes") # Filtro intelligente ciclo solare alba/tramonto
    TEMP_EXTREME_CHANGE_THRESHOLD: float = float(os.getenv("TEMP_EXTREME_CHANGE_THRESHOLD", "7.0")) # Variazione estrema >= 7.0°C in 1h (notifica sempre anche a ridosso alba/tramonto)
    GUST_SPIKE_THRESHOLD_KMH: float = float(os.getenv("GUST_SPIKE_THRESHOLD_KMH", "45.0"))       # Raffica anomala >= 45 km/h
    RAIN_BURST_THRESHOLD_MM_HR: float = float(os.getenv("RAIN_BURST_THRESHOLD_MM_HR", "25.0"))  # Nubifragio >= 25 mm/h
    UV_EXTREME_THRESHOLD: int = int(os.getenv("UV_EXTREME_THRESHOLD", "8"))                      # UV Pericoloso >= 8
    
    # Cooldown (minuti)
    LIGHTNING_COOLDOWN_MIN: int = int(os.getenv("LIGHTNING_COOLDOWN_MIN", "5"))
    SOIL_MOISTURE_COOLDOWN_MIN: int = int(os.getenv("SOIL_MOISTURE_COOLDOWN_MIN", "180"))
    TEMP_ALERT_COOLDOWN_MIN: int = int(os.getenv("TEMP_ALERT_COOLDOWN_MIN", "120"))
    RAIN_ALERT_COOLDOWN_MIN: int = int(os.getenv("RAIN_ALERT_COOLDOWN_MIN", "30"))
    RAIN_START_ALERT_ENABLED: bool = os.getenv("RAIN_START_ALERT_ENABLED", "true").lower() in ("true", "1", "yes")
    RAIN_START_COOLDOWN_MIN: int = int(os.getenv("RAIN_START_COOLDOWN_MIN", "30"))
    RAIN_FORECAST_ALERT_ENABLED: bool = os.getenv("RAIN_FORECAST_ALERT_ENABLED", "true").lower() in ("true", "1", "yes")
    RAIN_FORECAST_PROB_THRESHOLD: int = int(os.getenv("RAIN_FORECAST_PROB_THRESHOLD", "60"))
    RAIN_FORECAST_COOLDOWN_MIN: int = int(os.getenv("RAIN_FORECAST_COOLDOWN_MIN", "180"))

    # Fenomeni particolari nelle previsioni (gelo, caldo, vento, pioggia abbondante, temporali...).
    # Tre soglie per fenomeno: attenzione, forte, estremo.
    FORECAST_HAZARD_ALERT_ENABLED: bool = os.getenv("FORECAST_HAZARD_ALERT_ENABLED", "true").lower() in ("true", "1", "yes")
    FORECAST_COLD_ATTENTION_C: float = float(os.getenv("FORECAST_COLD_ATTENTION_C", "3.0"))
    FORECAST_COLD_STRONG_C: float = float(os.getenv("FORECAST_COLD_STRONG_C", "0.0"))
    FORECAST_COLD_EXTREME_C: float = float(os.getenv("FORECAST_COLD_EXTREME_C", "-4.0"))
    FORECAST_HEAT_ATTENTION_C: float = float(os.getenv("FORECAST_HEAT_ATTENTION_C", "34.0"))
    FORECAST_HEAT_STRONG_C: float = float(os.getenv("FORECAST_HEAT_STRONG_C", "37.0"))
    FORECAST_HEAT_EXTREME_C: float = float(os.getenv("FORECAST_HEAT_EXTREME_C", "40.0"))
    FORECAST_GUST_ATTENTION_KMH: float = float(os.getenv("FORECAST_GUST_ATTENTION_KMH", "50.0"))
    FORECAST_GUST_STRONG_KMH: float = float(os.getenv("FORECAST_GUST_STRONG_KMH", "70.0"))
    FORECAST_GUST_EXTREME_KMH: float = float(os.getenv("FORECAST_GUST_EXTREME_KMH", "90.0"))
    FORECAST_RAIN_DAY_ATTENTION_MM: float = float(os.getenv("FORECAST_RAIN_DAY_ATTENTION_MM", "30.0"))
    FORECAST_RAIN_DAY_STRONG_MM: float = float(os.getenv("FORECAST_RAIN_DAY_STRONG_MM", "60.0"))
    FORECAST_RAIN_DAY_EXTREME_MM: float = float(os.getenv("FORECAST_RAIN_DAY_EXTREME_MM", "100.0"))
    FORECAST_RAIN_HOUR_ATTENTION_MM: float = float(os.getenv("FORECAST_RAIN_HOUR_ATTENTION_MM", "10.0"))
    FORECAST_RAIN_HOUR_STRONG_MM: float = float(os.getenv("FORECAST_RAIN_HOUR_STRONG_MM", "20.0"))
    FORECAST_RAIN_HOUR_EXTREME_MM: float = float(os.getenv("FORECAST_RAIN_HOUR_EXTREME_MM", "40.0"))
    FORECAST_TEMP_ANOMALY_C: float = float(os.getenv("FORECAST_TEMP_ANOMALY_C", "7.0"))    # scarto dalla media del periodo
    FORECAST_TEMP_SWING_C: float = float(os.getenv("FORECAST_TEMP_SWING_C", "8.0"))        # salto della massima da un giorno all'altro
    RECORD_BROKEN_COOLDOWN_MIN: int = int(os.getenv("RECORD_BROKEN_COOLDOWN_MIN", "720")) # 12h per evitare spam
    ANOMALY_ALERT_COOLDOWN_MIN: int = int(os.getenv("ANOMALY_ALERT_COOLDOWN_MIN", "60"))
    STORM_ALERT_COOLDOWN_MIN: int = int(os.getenv("STORM_ALERT_COOLDOWN_MIN", "240"))  # Cooldown burrasca: 4h per evitare spam durante depressioni stazionarie
    
    # Impianto Fotovoltaico (Potenza Nominale kWp per Previsione Energetica)
    SOLAR_INSTALLED_KWP: float = float(os.getenv("SOLAR_INSTALLED_KWP", "6.0"))
    
    # Nome Stazione & Località
    STATION_NAME: str = os.getenv("STATION_NAME", "Stazione Meteo")
    LOCATION_NAME: str = os.getenv("LOCATION_NAME", "Corigliano-Rossano")
    
    # Coordinate Geografiche e Altitudine (Lat/Lon decimali ed Elevazione in metri s.l.m.)
    LATITUDE: float = float(os.getenv("LATITUDE", "39.623928"))
    LONGITUDE: float = float(os.getenv("LONGITUDE", "16.504933"))
    ELEVATION: float = float(os.getenv("ELEVATION", "68.0"))
    TIMEZONE: str = os.getenv("TIMEZONE", os.getenv("TZ", "Europe/Rome"))

    # Modelli Open-Meteo combinati per le previsioni (separati da virgola).
    # Con più modelli: pioggia e probabilità = mediana (un solo modello "bagnato" non basta),
    # altri valori numerici = media. ICON-2I copre solo i primi 3 giorni: oltre restano gli altri due.
    FORECAST_MODELS: str = os.getenv("FORECAST_MODELS", "italia_meteo_arpae_icon_2i,icon_seamless,ecmwf_ifs025")
    # Corregge le temperature previste con lo scarto modello-stazione degli ultimi 30 giorni
    FORECAST_CALIBRATION_ENABLED: bool = os.getenv("FORECAST_CALIBRATION_ENABLED", "true").lower() in ("true", "1", "yes")

    # Condizioni del mare (Open-Meteo Marine). Coordinate del punto di mare: di default la stazione,
    # Open-Meteo usa poi la cella di mare più vicina.
    # Pulsante Home Assistant (es. integrazione Wake on LAN) che accende la TV; vuoto = ricerca automatica
    HASS_TV_WAKE_BUTTON: str = os.getenv("HASS_TV_WAKE_BUTTON", "")

    MARINE_ENABLED: bool = os.getenv("MARINE_ENABLED", "true").lower() in ("true", "1", "yes")
    MARINE_LATITUDE: float = float(os.getenv("MARINE_LATITUDE", os.getenv("LATITUDE", "39.623928")))
    MARINE_LONGITUDE: float = float(os.getenv("MARINE_LONGITUDE", os.getenv("LONGITUDE", "16.504933")))

    def get_tz(self):
        """Restituisce l'oggetto ZoneInfo del fuso orario configurato."""
        from zoneinfo import ZoneInfo
        from datetime import timezone
        try:
            return ZoneInfo(self.TIMEZONE)
        except Exception:
            try:
                return ZoneInfo("Europe/Rome")
            except Exception:
                return timezone.utc

    def now_local(self):
        """Restituisce il datetime corrente timezone-aware nel fuso orario della stazione."""
        from datetime import datetime
        return datetime.now(self.get_tz())

    # Fascia Oraria Notturna / Quiet Hours (Protezione Anti-Spam Notturna)
    QUIET_HOURS_ENABLED: bool = os.getenv("QUIET_HOURS_ENABLED", "true").lower() in ("true", "1", "yes")
    QUIET_HOURS_START: int = int(os.getenv("QUIET_HOURS_START", "23"))  # Ore 23:00
    QUIET_HOURS_END: int = int(os.getenv("QUIET_HOURS_END", "7"))      # Ore 07:00

    def is_in_quiet_hours(self, dt=None) -> bool:
        """
        Verifica se il momento indicato (o l'orario corrente locale) rientra nelle Quiet Hours notturne.
        Gestisce correttamente l'attraversamento della mezzanotte (es. 23:00 -> 07:00).
        """
        if not self.QUIET_HOURS_ENABLED:
            return False
        if dt is None:
            dt = self.now_local()
        h = dt.hour
        start = self.QUIET_HOURS_START
        end = self.QUIET_HOURS_END
        if start > end:
            # Es: 23:00 -> 07:00 (attraversa la mezzanotte)
            return h >= start or h < end
        elif start < end:
            # Es: 00:00 -> 06:00
            return start <= h < end
        return False
    
    # Notifica Mattutina "Buongiorno Meteo" (Daily Digest)
    DAILY_DIGEST_ENABLED: bool = os.getenv("DAILY_DIGEST_ENABLED", "true").lower() in ("true", "1", "yes")
    DAILY_DIGEST_HOUR: int = int(os.getenv("DAILY_DIGEST_HOUR", "8"))
    DAILY_DIGEST_MINUTE: int = int(os.getenv("DAILY_DIGEST_MINUTE", "0"))

    # Configurazione Ingestione Stazione Ecowitt (Validazione PASSKEY opzionale)
    ECOWITT_STATION_PASSKEY: str = os.getenv("ECOWITT_STATION_PASSKEY", "")

    # Configurazione Accumulatore Aton Green Storage
    ATON_ENABLED: bool = os.getenv("ATON_ENABLED", "true").lower() in ("true", "1", "yes")
    ATON_USERNAME: str = os.getenv("ATON_USERNAME", "")
    ATON_PASSWORD: str = os.getenv("ATON_PASSWORD", "")
    ATON_SN: str = os.getenv("ATON_SN", "")
    ATON_POLL_INTERVAL_SEC: int = int(os.getenv("ATON_POLL_INTERVAL_SEC", "20"))

    # Soglie Allarmi Energetici
    ENERGY_HIGH_CONSUMPTION_W: float = float(os.getenv("ENERGY_HIGH_CONSUMPTION_W", "3500.0"))
    ENERGY_BATTERY_LOW_PCT: float = float(os.getenv("ENERGY_BATTERY_LOW_PCT", "15.0"))
    ENERGY_BATTERY_FULL_PCT: float = float(os.getenv("ENERGY_BATTERY_FULL_PCT", "98.0"))
    ENERGY_HIGH_CONSUMPTION_COOLDOWN_MIN: int = int(os.getenv("ENERGY_HIGH_CONSUMPTION_COOLDOWN_MIN", "30"))
    ENERGY_BATTERY_COOLDOWN_MIN: int = int(os.getenv("ENERGY_BATTERY_COOLDOWN_MIN", "120"))
    ENERGY_REPORT_HOUR: int = int(os.getenv("ENERGY_REPORT_HOUR", "21")) # Ore 21:00 report serale
    ENERGY_REPORT_ENABLED: bool = os.getenv("ENERGY_REPORT_ENABLED", "true").lower() in ("true", "1", "yes")

    # Configurazione LG ThinQ Climatizzazione Smart
    LG_THINQ_ENABLED: bool = os.getenv("LG_THINQ_ENABLED", "true").lower() in ("true", "1", "yes")
    LG_THINQ_PAT: str = os.getenv("LG_THINQ_PAT", os.getenv("THINQ_PAT", ""))
    LG_THINQ_COUNTRY: str = os.getenv("LG_THINQ_COUNTRY", "IT")
    LG_THINQ_POLL_INTERVAL_SEC: int = int(os.getenv("LG_THINQ_POLL_INTERVAL_SEC", "300"))
    
    # Automazione Clima & Solare Eco
    CLIMATE_SOLAR_ECO_ENABLED: bool = os.getenv("CLIMATE_SOLAR_ECO_ENABLED", "true").lower() in ("true", "1", "yes")
    CLIMATE_SOLAR_SURPLUS_THRESHOLD_W: float = float(os.getenv("CLIMATE_SOLAR_SURPLUS_THRESHOLD_W", "1500.0"))
    CLIMATE_BATTERY_MIN_SOC: float = float(os.getenv("CLIMATE_BATTERY_MIN_SOC", "60.0"))

    # Configurazione Samsung SmartThings
    SMARTTHINGS_ENABLED: bool = os.getenv("SMARTTHINGS_ENABLED", "true").lower() in ("true", "1", "yes")
    SMARTTHINGS_PAT: str = os.getenv("SMARTTHINGS_PAT", os.getenv("SAMSUNG_PAT", ""))
    SMARTTHINGS_REFRESH_TOKEN: str = os.getenv("SMARTTHINGS_REFRESH_TOKEN", "")
    SMARTTHINGS_CLIENT_ID: str = os.getenv("SMARTTHINGS_CLIENT_ID", "")
    SMARTTHINGS_CLIENT_SECRET: str = os.getenv("SMARTTHINGS_CLIENT_SECRET", "")
    SMARTTHINGS_POLL_INTERVAL_SEC: int = int(os.getenv("SMARTTHINGS_POLL_INTERVAL_SEC", "180"))

    # Configurazione Tuya / Smart Life
    TUYA_ENABLED: bool = os.getenv("TUYA_ENABLED", "true").lower() in ("true", "1", "yes")
    TUYA_CLIENT_ID: str = os.getenv("TUYA_CLIENT_ID", "")
    TUYA_SECRET: str = os.getenv("TUYA_SECRET", "")
    TUYA_REGION: str = os.getenv("TUYA_REGION", "eu")
    TUYA_POLL_INTERVAL_SEC: int = int(os.getenv("TUYA_POLL_INTERVAL_SEC", "30"))

    # Notifiche push (ntfy.sh) & Web Push
    ENABLE_NTFY: bool = os.getenv("ENABLE_NTFY", "true").lower() in ("true", "1", "yes")
    NTFY_TOPIC: str = os.getenv("NTFY_TOPIC", "")
    NTFY_ICON_URL: str = os.getenv("NTFY_ICON_URL", "")
    NTFY_CLICK_URL: str = os.getenv("NTFY_CLICK_URL", "")
    VAPID_CLAIM_EMAIL: str = os.getenv("VAPID_CLAIM_EMAIL", "mailto:admin@example.com")

    # Sicurezza & Accesso Riservato (Persistent Device Token)
    AUTH_TOKEN: str = os.getenv("AUTH_TOKEN", "")
    AUTH_COOKIE_NAME: str = "hub_auth_token"
    CORS_ALLOWED_ORIGINS: list = [o.strip() for o in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",") if o.strip()]

    # Protezione Civile & Allerte Meteo Ufficiali (Calabria & Nazionale)
    CIVIL_PROTECTION_ENABLED: bool = os.getenv("CIVIL_PROTECTION_ENABLED", "true").lower() in ("true", "1", "yes")
    CIVIL_PROTECTION_ALERT_PUSH_ENABLED: bool = os.getenv("CIVIL_PROTECTION_ALERT_PUSH_ENABLED", "true").lower() in ("true", "1", "yes")
    CIVIL_PROTECTION_MIN_ALERT_LEVEL: str = os.getenv("CIVIL_PROTECTION_MIN_ALERT_LEVEL", "GIALLA").upper() # GIALLA, ARANCIONE, ROSSA
    CIVIL_PROTECTION_ZONE_OVERRIDE: str = os.getenv("CIVIL_PROTECTION_ZONE_OVERRIDE", "") # Es. "Versante Jonico Settentrionale"
    CIVIL_PROTECTION_POLL_INTERVAL_MIN: int = int(os.getenv("CIVIL_PROTECTION_POLL_INTERVAL_MIN", "60"))

    # Configurazione Home Assistant (Hub Domotico Locale)
    HASS_ENABLED: bool = os.getenv("HASS_ENABLED", "true").lower() in ("true", "1", "yes")
    HASS_URL: str = os.getenv("HASS_URL", "http://192.168.1.250:8123").rstrip("/")
    HASS_TOKEN: str = os.getenv("HASS_TOKEN", "")
    HASS_POLL_INTERVAL_SEC: int = int(os.getenv("HASS_POLL_INTERVAL_SEC", "15"))

    # Apparati di rete mostrati in Casa con il link di amministrazione: "Nome|URL;Nome|URL"
    NETWORK_DEVICES: str = os.getenv("NETWORK_DEVICES", "Router Omada ER7206|https://192.168.1.1")

settings = Settings()





