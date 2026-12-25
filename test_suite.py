import json
import os
import sys
import unittest
import time
import tempfile
import atexit
import shutil
from datetime import datetime, timedelta, timezone

# Isolate test suite database in an isolated temporary directory to NEVER pollute production DB
_test_dir = tempfile.mkdtemp(prefix="ecowitt_test_")
os.environ["DATA_DIR"] = _test_dir
atexit.register(lambda: shutil.rmtree(_test_dir, ignore_errors=True))

# Ensure project root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend.config import settings
from backend.ecowitt_parser import parse_ecowitt_payload, f_to_c, inch_to_mm, mph_to_kmh, inhg_to_hpa
from backend.analytics import (
    calc_zambretti_forecast, evaluate_window_ventilation, evaluate_laundry_index,
    calc_humidex, evaluate_outdoor_activity, calc_sun_ephemeris, calc_moon_phase,
    calc_vpd, calc_beaufort_scale
)
from backend.database import (
    calc_dew_point, calc_apparent_temp, deg_to_compass, save_reading,
    get_latest_reading, check_and_update_records, get_all_records, get_records_history,
    get_timeseries, search_history, get_today_extremes, get_station_status
)
from backend.forecast_service import forecast_service
from backend.alert_engine import engine
from backend.notifier import notifier
from unittest.mock import MagicMock, patch

# Disabilita completamente l'invio di notifiche reali su smartphone durante i test unitari
notifier.send_alert = MagicMock(return_value={"success": True})
notifier.send_push = MagicMock(return_value=True)
notifier.send_ntfy = MagicMock(return_value=True)


class TestEcowittHub(unittest.TestCase):

    @classmethod
    def tearDownClass(cls):
        import asyncio
        from backend.homeassistant_service import homeassistant_service
        from backend.thinq_service import thinq_service
        try:
            try:
                loop = asyncio.get_event_loop()
            except RuntimeError:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
            if loop.is_running():
                asyncio.create_task(homeassistant_service.close())
                if hasattr(thinq_service, "close"):
                    asyncio.create_task(thinq_service.close())
            else:
                loop.run_until_complete(homeassistant_service.close())
                if hasattr(thinq_service, "close"):
                    loop.run_until_complete(thinq_service.close())
        except Exception:
            pass

    def test_unit_conversions(self):
        self.assertEqual(f_to_c(32.0), 0.0)
        self.assertEqual(f_to_c(212.0), 100.0)
        self.assertEqual(f_to_c(68.0), 20.0)
        self.assertIsNone(f_to_c(None))

        self.assertEqual(inch_to_mm(1.0), 25.4)
        self.assertEqual(mph_to_kmh(10.0), 16.1)
        self.assertEqual(inhg_to_hpa(29.92), 1013.2)

    def test_parser_complete_payload(self):
        raw = {
            "PASSKEY": "AA:BB:CC:DD:EE:FF",
            "stationtype": "GW1100A_V2.2.3",
            "dateutc": "2026-08-15 12:00:00",
            "tempf": "77.0",       # 25.0 °C
            "humidity": "50",
            "tempinf": "71.6",     # 22.0 °C
            "humidityin": "45",
            "baromrelin": "29.92", # 1013.2 hPa
            "baromabsin": "29.62", # 1003.0 hPa
            "winddir": "180",
            "windspeedmph": "5.0", # 8.0 km/h
            "windgustmph": "12.0", # 19.3 km/h
            "maxdailygust": "15.0",# 24.1 km/h
            "rainratein": "0.1",   # 2.5 mm/h
            "eventrainin": "0.5",  # 12.7 mm
            "hourlyrainin": "0.2", # 5.1 mm
            "dailyrainin": "0.8",  # 20.3 mm
            "weeklyrainin": "1.5", # 38.1 mm
            "monthlyrainin": "2.0",# 50.8 mm
            "yearlyrainin": "15.0",# 381.0 mm
            "solarradiation": "650.0",
            "uv": "6",
            "wh65batt": "0",
            "wh57batt": "0",
            "soilmoisture1": "45",
            "wh51batt1": "0"
        }
        parsed = parse_ecowitt_payload(raw)

        self.assertEqual(parsed["temp_c"], 25.0)
        self.assertEqual(parsed["humidity"], 50.0)
        self.assertEqual(parsed["temp_in_c"], 22.0)
        self.assertEqual(parsed["pressure_rel_hpa"], 1013.2)
        self.assertEqual(parsed["rain_rate_mm_hr"], 2.5)
        self.assertEqual(parsed["hourly_rain_mm"], 5.1)
        self.assertEqual(parsed["daily_rain_mm"], 20.3)
        self.assertEqual(parsed["weekly_rain_mm"], 38.1)
        self.assertEqual(parsed["monthly_rain_mm"], 50.8)
        self.assertEqual(parsed["yearly_rain_mm"], 381.0)
        self.assertEqual(parsed["soil_moisture"].get("ch1"), 45.0)
        self.assertEqual(parsed["batteries"]["wh65"], "0")
        self.assertEqual(parsed["batteries"]["soil"]["ch1"], "0")

    def test_meteorological_calculations(self):
        # Dew point
        dp = calc_dew_point(25.0, 50.0)
        self.assertAlmostEqual(dp, 13.9, delta=0.5)

        # Apparent temp (heat index / wind chill)
        app_t = calc_apparent_temp(32.0, 70.0, 5.0)
        self.assertGreater(app_t, 32.0)  # Heat index increases perceived temp

        # Compass direction
        self.assertIn("N", deg_to_compass(0))
        self.assertIn("S", deg_to_compass(180))
        self.assertIn("W", deg_to_compass(270))
        self.assertIn("E", deg_to_compass(90))

        # VPD
        vpd = calc_vpd(25.0, 50.0)
        self.assertGreater(vpd, 0.5)

        # Beaufort scale
        b0 = calc_beaufort_scale(0.5)
        self.assertEqual(b0["grade"], 0)
        self.assertEqual(b0["label"], "Calma")

        b5 = calc_beaufort_scale(35.0)
        self.assertEqual(b5["grade"], 5)
        self.assertEqual(b5["label"], "Vento teso")

        b8 = calc_beaufort_scale(65.0)
        self.assertEqual(b8["grade"], 8)
        self.assertEqual(b8["label"], "Burrasca")

    def test_zambretti_and_comfort(self):
        # Rising pressure
        z_rise = calc_zambretti_forecast(1020.0, 1.5, 0)
        self.assertIn(z_rise["letter"], ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J"])

        # Falling pressure
        z_fall = calc_zambretti_forecast(995.0, -2.5, 180)
        self.assertIn(z_fall["letter"], ["R", "S", "T", "U", "V", "W", "X", "Y", "Z"])

        # Window advice
        w_adv = evaluate_window_ventilation(temp_out=20.0, hum_out=50.0, temp_in=25.0, hum_in=50.0)
        self.assertEqual(w_adv["status"], "open_cool")

        # Laundry advice
        l_adv = evaluate_laundry_index(temp_out=28.0, hum_out=40.0, wind_speed=15.0, solar_rad=700.0)
        self.assertEqual(l_adv["status"], "excellent")

    def test_sun_and_moon_ephemeris(self):
        sun = calc_sun_ephemeris(lat=41.9028, lon=12.4964)
        self.assertIn("sunrise", sun)
        self.assertIn("sunset", sun)
        self.assertIn("daylight_duration", sun)

        moon = calc_moon_phase()
        self.assertIn("phase_name", moon)
        self.assertIn("illumination_pct", moon)

    def test_forecast_cross_check_no_hardcoded_city(self):
        summary = forecast_service.build_cross_check_summary({"temp_c": 35.0, "rain_rate_mm_hr": 0.0})
        if summary.get("available"):
            if not settings.LOCATION_NAME:
                self.assertNotIn("Corigliano", summary.get("text", ""))

    def test_aton_battery_direction(self):
        from backend.aton_service import AtonService
        svc = AtonService()
        # pBatteria > 0 means discharging (+W to house)
        parsed_discharging = svc._parse_telemetry({"pSolare": 782, "pUtenze": 888, "pBatteria": 105, "pRete": 0, "soc": 80})
        self.assertTrue(parsed_discharging["battery_discharging"])
        self.assertFalse(parsed_discharging["battery_charging"])
        self.assertEqual(parsed_discharging["battery_status"], "discharging")

        # pBatteria < 0 means charging (-W into battery)
        parsed_charging = svc._parse_telemetry({"pSolare": 1500, "pUtenze": 500, "pBatteria": -950, "pRete": 0, "soc": 40})
        self.assertTrue(parsed_charging["battery_charging"])
        self.assertFalse(parsed_charging["battery_discharging"])
        self.assertEqual(parsed_charging["battery_status"], "charging")

    def test_zambretti_steady_1013(self):
        # 1013.7 hPa with steady pressure should NOT be a thunderstorm
        z = calc_zambretti_forecast(1013.7, 0.0, 180)
        self.assertIn(z["letter"], ["K", "L", "M", "N", "O"])
        self.assertNotIn("temporali", z["text"].lower())
        self.assertNotIn("maltempo", z["text"].lower())

    def test_humidex_canadian_scale(self):
        # T=32.6, DP=16.0 -> Humidex approx 37.5 (Disagio moderato)
        h = calc_humidex(32.6, 16.0)
        self.assertEqual(h["level"], "moderate_discomfort")
        self.assertEqual(h["text"], "Disagio moderato")

        # High heat and humidex outdoor activity should be warned, not green
        outdoor = evaluate_outdoor_activity(temp_c=32.6, wind_gust_kmh=4.0, rain_rate=0.0, uv_index=7, humidex_val=h["value"])
        self.assertEqual(outdoor["level"], "warning")
        self.assertIn("Caldo", outdoor["title"])

    def test_thinq_service_state_management(self):
        from backend.thinq_service import LGThinQService
        svc = LGThinQService()
        # Hermetic mock device cache
        svc.devices_cache = {
            "test-ac-1": {
                "device_id": "test-ac-1",
                "alias": "Camera da letto",
                "model_name": "RAC_056905_WW",
                "device_type": "DEVICE_AIR_CONDITIONER",
                "power": "POWER_ON",
                "is_on": True,
                "current_temp": 28.5,
                "target_temp": 26.0,
                "mode": "COOL",
                "fan_speed": "LOW"
            },
            "test-fridge-1": {
                "device_id": "test-fridge-1",
                "alias": "FRIGORIFERO",
                "model_name": "2GLRETRECF__F",
                "device_type": "DEVICE_REFRIGERATOR",
                "target_temp": 4,
                "express_mode": False,
                "door_open": False
            }
        }
        dev = svc.get_cached_device("test-ac-1")
        self.assertIsNotNone(dev)
        self.assertEqual(dev["alias"], "Camera da letto")
        self.assertTrue(dev["is_on"])
        self.assertEqual(dev["target_temp"], 26.0)

        fridge = svc.get_cached_device("test-fridge-1")
        self.assertIsNotNone(fridge)
        self.assertEqual(fridge["target_temp"], 4)
        self.assertFalse(fridge["door_open"])

        all_devs = svc.get_cached_devices()
        self.assertEqual(len(all_devs), 2)

    def test_smartthings_service_parsing_and_synergy(self):
        from backend.smartthings_service import SmartThingsService
        st = SmartThingsService()

        # Mock washer status
        dev_info = {"deviceId": "test-w1", "label": "Lavatrice Samsung AI"}
        mock_status = {
            "components": {
                "main": {
                    "switch": {"switch": {"value": "on"}},
                    "washerOperatingState": {"washerJobState": {"value": "wash"}, "machineState": {"value": "run"}},
                    "custom.washerWaterTemperature": {"washerWaterTemperature": {"value": "60"}},
                    "custom.washerSpinSpeed": {"washerSpinSpeed": {"value": "1400"}},
                    "samsungce.washerDelayEnd": {"remainingTime": {"value": 45}}
                }
            }
        }
        parsed_w = st.parse_washer_data(mock_status, dev_info)
        self.assertTrue(parsed_w["is_on"])
        self.assertTrue(parsed_w["is_running"])
        self.assertEqual(parsed_w["water_temp"], "60°C")
        self.assertEqual(parsed_w["spin_speed"], "1400 rpm")
        self.assertEqual(parsed_w["remaining_min"], 45)

        # Mock presence S26 Ultra & S25 Ultra
        p_info_s25 = {"deviceId": "test-p1", "label": "S25 Ultra di Vincenzo"}
        p_info_s26 = {"deviceId": "test-p2", "label": "S26 Ultra di Vincenzo"}
        p_status = {
            "components": {
                "main": {
                    "presenceSensor": {"presence": {"value": "present"}}
                }
            }
        }
        parsed_p = st.parse_presence_data(p_status, p_info_s26)
        self.assertTrue(parsed_p["is_present"])
        self.assertEqual(parsed_p["device_name"], "S26 Ultra")
        self.assertIn("A Casa", parsed_p["presence_label"])

        # Test Solar Synergy calculation with S26 prioritized over S25
        st.devices = [dev_info, p_info_s25, p_info_s26]
        st.device_statuses["test-w1"] = mock_status
        st.device_statuses["test-p1"] = p_status
        st.device_statuses["test-p2"] = p_status

        summary = st.get_summary(
            energy_latest={"p_solare": 2500.0, "soc": 85.0, "p_batteria": 200.0},
            drying_index={"score": 85, "status": "good", "desc": "Ottimo: sole e vento favorevoli"}
        )
        self.assertEqual(summary["presence"]["device_name"], "S26 Ultra")

        self.assertTrue(summary["solar_synergy"]["solar_optimal"])
        self.assertIn("Surplus Solare", summary["solar_synergy"]["solar_message"])
        self.assertIsNotNone(summary["laundry_drying_synergy"])
        self.assertTrue(summary["laundry_drying_synergy"]["optimal"])

    def test_smartthings_dishwasher_parsing(self):
        from backend.smartthings_service import SmartThingsService
        st = SmartThingsService()

        # 1. Caso reale Samsung: Nessun switch "on", ma machineState "run" e jobState "wash"
        dw_info = {"deviceId": "test-dw1", "label": "Lavastoviglie Samsung Series 7"}
        mock_dw_status_running = {
            "components": {
                "main": {
                    "switch": {"switch": {"value": "off"}},  # switch spento o non gestito
                    "dishwasherOperatingState": {
                        "dishwasherJobState": {"value": "wash"},
                        "machineState": {"value": "run"},
                        "remainingTime": {"value": 65}
                    },
                    "samsungce.dishwasherCycle": {
                        "dishwasherCycle": {"value": "eco"}
                    }
                }
            }
        }
        parsed = st.parse_dishwasher_data(mock_dw_status_running, dw_info)
        self.assertTrue(parsed["is_on"], "La lavastoviglie deve risultare accesa se in stato run/wash")
        self.assertTrue(parsed["is_running"], "La lavastoviglie deve risultare in esecuzione")
        self.assertEqual(parsed["job_state_label"], "Lavaggio in Corso 🍽️")
        self.assertEqual(parsed["cycle_name"], "Eco")
        self.assertEqual(parsed["remaining_min"], 65)
        self.assertIsNotNone(parsed["finish_estimate"])

        # 2. Caso con remainingTime espresso in secondi (es. 4800 s = 80 min)
        mock_dw_seconds = {
            "components": {
                "main": {
                    "dishwasherOperatingState": {
                        "dishwasherJobState": {"value": "rinse"},
                        "machineState": {"value": "run"},
                        "remainingTime": {"value": 4800}
                    },
                    "samsungce.dishwasherCycle": {
                        "dishwasherCycle": {"value": "intensive"}
                    }
                }
            }
        }
        parsed_sec = st.parse_dishwasher_data(mock_dw_seconds, dw_info)
        self.assertTrue(parsed_sec["is_running"])
        self.assertEqual(parsed_sec["job_state_label"], "Risciacquo 💧")
        self.assertEqual(parsed_sec["cycle_name"], "Intensivo / Pentole")
        self.assertEqual(parsed_sec["remaining_min"], 80)

        # 3. Caso con completionTime ISO timestamp
        from datetime import datetime, timedelta, timezone
        target_time = datetime.now(timezone.utc) + timedelta(minutes=40)
        target_iso = target_time.strftime("%Y-%m-%dT%H:%M:%SZ")
        mock_dw_iso = {
            "components": {
                "main": {
                    "dishwasherOperatingState": {
                        "dishwasherJobState": {"value": "dry"},
                        "machineState": {"value": "run"},
                        "completionTime": {"value": target_iso}
                    },
                    "samsungce.dishwasherCycle": {
                        "dishwasherCycle": {"value": "auto"}
                    }
                }
            }
        }
        parsed_iso = st.parse_dishwasher_data(mock_dw_iso, dw_info)
        self.assertTrue(parsed_iso["is_running"])
        self.assertEqual(parsed_iso["job_state_label"], "Asciugatura Piatti ♨️")
        self.assertEqual(parsed_iso["cycle_name"], "Auto")
        self.assertAlmostEqual(parsed_iso["remaining_min"], 40, delta=1)

        # 4. Caso in standby / spenta
        mock_dw_standby = {
            "components": {
                "main": {
                    "switch": {"switch": {"value": "off"}},
                    "dishwasherOperatingState": {
                        "dishwasherJobState": {"value": "none"},
                        "machineState": {"value": "stop"}
                    }
                }
            }
        }
        parsed_standby = st.parse_dishwasher_data(mock_dw_standby, dw_info)
        self.assertFalse(parsed_standby["is_running"])
        self.assertEqual(parsed_standby["job_state_label"], "In Standby / Pronto")

        # 5. Caso con sanitize (Igienizzazione ad alta temperatura)
        mock_dw_sanitize = {
            "components": {
                "main": {
                    "dishwasherOperatingState": {
                        "dishwasherJobState": {"value": "sanitize"},
                        "machineState": {"value": "run"},
                        "remainingTime": {"value": 25}
                    },
                    "samsungce.dishwasherCycle": {
                        "dishwasherCycle": {"value": "sanitize"}
                    }
                }
            }
        }
        parsed_san = st.parse_dishwasher_data(mock_dw_sanitize, dw_info)
        self.assertTrue(parsed_san["is_running"])
        self.assertIn("Sanitize", parsed_san["job_state_label"])
        self.assertIn("Igienizzante", parsed_san["cycle_name"])

        # 5. Riconoscimento automatico in get_summary tramite capability anche con nome generico
        generic_dev = {"deviceId": "test-generic-dw", "label": "Cucina Samsung Smart"}
        st.devices = [generic_dev]
        st.device_statuses["test-generic-dw"] = mock_dw_status_running
        summary = st.get_summary()
        self.assertIsNotNone(summary["dishwasher"], "Deve identificare la lavastoviglie tramite capability dishwasherOperatingState")
        self.assertTrue(summary["dishwasher"]["is_running"])
        from backend.main import templates, app
        from fastapi.testclient import TestClient

        # Test filter formatting
        dt_str = "2026-08-15T14:32:00Z"
        formatted_short = templates.env.filters["local_dt_short"](dt_str)
        self.assertIn("15/08/2026", formatted_short)
        self.assertIn(":", formatted_short)

        formatted_date = templates.env.filters["local_date"](dt_str)
        self.assertEqual(formatted_date, "15/08/2026")

        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN} if settings.AUTH_TOKEN else {})
        res = client.get("/alerts-page")
        self.assertEqual(res.status_code, 200)
        self.assertIn("ntf-page", res.text)
        self.assertIn("Segna tutte lette", res.text)
        self.assertIn("mobile-bell", res.text)
        self.assertIn("href=\"/telecomando\" class=\"mobile-tab", res.text)

        res_rec = client.get("/records")
        self.assertEqual(res_rec.status_code, 200)
        self.assertIn("<h1>Record</h1>", res_rec.text)

        res_idx = client.get("/")
        self.assertEqual(res_idx.status_code, 200)
        self.assertIn("dashboard-tabs-nav", res_idx.text)
        self.assertIn("pane_weather", res_idx.text)
        self.assertIn("pane_energy_home", res_idx.text)
        # Home semplificata: Salute e Analisi avanzate nascoste, dettagli stazione in sezione richiudibile
        self.assertNotIn("pane_astro_comfort", res_idx.text)
        self.assertNotIn("pane_health", res_idx.text)
        self.assertIn("home_details", res_idx.text)

        res_more = client.get("/more")
        self.assertEqual(res_more.status_code, 200)
        self.assertIn("data-theme-choice", res_more.text)

        res_set = client.get("/settings")
        self.assertEqual(res_set.status_code, 200)
        self.assertIn("<h1>Impostazioni</h1>", res_set.text)
        self.assertNotIn("16 Regole Attive", res_set.text)
        self.assertIn("Filtro notturno 23:00–07:00", res_set.text)
        self.assertIn("Nubifragio in corso", res_set.text)
        self.assertNotIn("ECMWF IFS 9km", res_set.text)
        self.assertIn("Database e manutenzione", res_set.text)
        self.assertIn("Nomi dei sensori", res_set.text)
        self.assertIn("Notifiche Push", res_set.text)
        self.assertIn("Clima Smart", res_set.text)

    def test_sqlite_wal_mode_and_stats(self):
        from backend.database import get_connection, get_database_stats
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("PRAGMA journal_mode;")
        row = cursor.fetchone()
        journal_mode = row[0].lower()
        self.assertEqual(journal_mode, "wal")
        conn.close()

        stats = get_database_stats()
        self.assertTrue(stats["wal_mode_enabled"])
        self.assertIn("weather_records_count", stats)
        self.assertIn("db_size_mb", stats)

    def test_extended_sensors_parser(self):
        raw = {
            "PASSKEY": "EXTENDED_TEST",
            "stationtype": "GW2000A_V3.0.0",
            "dateutc": "2026-08-15 15:00:00",
            "tempf": "86.0",
            "humidity": "40",
            "pm25_ch1": "12.5",
            "pm25_avg_24h_ch1": "10.2",
            "pm25batt1": "0",
            "pm10_ch1": "25.0",
            "pm10_avg_24h_ch1": "22.1",
            "pm10batt1": "0",
            "co2": "650",
            "co2_24h": "580",
            "co2_batt": "0",
            "leak_ch1": "0",
            "leak_ch2": "1", # Allarme perdita
            "leakbatt1": "0",
            "tf_ch1": "75.2", # WN34 sonda
            "tf_batt1": "0"
        }
        parsed = parse_ecowitt_payload(raw)
        self.assertIn("air_quality", parsed)
        self.assertEqual(parsed["air_quality"]["pm25"]["ch1"]["current"], 12.5)
        self.assertEqual(parsed["air_quality"]["pm10"]["ch1"]["current"], 25.0)
        self.assertEqual(parsed["air_quality"]["co2"]["current_ppm"], 650)
        self.assertEqual(parsed["leak_sensors"]["ch1"], 0)
        self.assertEqual(parsed["leak_sensors"]["ch2"], 1)
        self.assertAlmostEqual(parsed["water_probes"]["ch1"]["temp_c"], 24.0, delta=0.5)
        self.assertEqual(parsed["batteries"]["leak"]["ch1"], "0")
        self.assertEqual(parsed["batteries"]["wn34"]["ch1"], "0")

    def test_sensor_aliases_and_maintenance(self):
        from backend.database import save_sensor_alias, get_sensor_aliases, perform_database_maintenance, get_connection
        from datetime import timedelta

        # 1. Test Sensor Alias
        save_sensor_alias("soil_ch1", "Prato Giardino")
        save_sensor_alias("temp_ch1", "Soggiorno")
        aliases = get_sensor_aliases()
        self.assertEqual(aliases.get("soil_ch1"), "Prato Giardino")
        self.assertEqual(aliases.get("temp_ch1"), "Soggiorno")

        # 2. Test Downsampling Maintenance
        conn = get_connection()
        cursor = conn.cursor()
        old_ts_1 = "2025-01-01 10:05:00"
        old_ts_2 = "2025-01-01 10:20:00"
        old_ts_3 = "2025-01-01 10:40:00"
        # Formato reale prodotto dal parser Ecowitt (ISO con 'T' e offset): in passato non veniva mai compattato
        iso_rows = [("2025-01-02T08:01:00.123456+00:00", 20.0), ("2025-01-02T08:30:00+00:00", 22.0)]
        for ts, t_c in [(old_ts_1, 10.0), (old_ts_2, 12.0), (old_ts_3, 14.0)] + iso_rows:
            cursor.execute("""
                INSERT INTO weather_records (timestamp, temp_c, humidity, pressure_rel_hpa, rain_rate_mm_hr)
                VALUES (?, ?, ?, ?, ?)
            """, (ts, t_c, 50, 1015.0, 0.0))
        conn.commit()
        conn.close()

        res = perform_database_maintenance(retention_days=60)
        self.assertEqual(res["status"], "success")

        # Check that the hour 2025-01-01 10:00:00 now has 1 consolidated record with average temp 12.0
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM weather_records WHERE timestamp = '2025-01-01T10:00:00+00:00'")
        row = cursor.fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["temp_c"], 12.0)
        cursor.execute("SELECT COUNT(*) AS n, MAX(temp_c) AS t FROM weather_records WHERE timestamp LIKE '2025-01-02%'")
        iso_row = cursor.fetchone()
        self.assertEqual(iso_row["n"], 1)
        self.assertEqual(iso_row["t"], 21.0)
        conn.close()

    def test_system_api_endpoints(self):
        from backend.main import app
        from fastapi.testclient import TestClient
        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN} if settings.AUTH_TOKEN else {})

        # DB Stats
        stats_resp = client.get("/api/system/db-stats")
        self.assertEqual(stats_resp.status_code, 200)
        data = stats_resp.json()
        self.assertTrue(data["wal_mode_enabled"])

        # Backup DB
        backup_resp = client.get("/api/system/backup")
        self.assertEqual(backup_resp.status_code, 200)
        self.assertGreater(len(backup_resp.content), 100)

        # Aliases API
        alias_resp = client.post("/api/sensors/aliases", json={"sensor_id": "soil_ch2", "alias": "Piante Balcone"})
        self.assertEqual(alias_resp.status_code, 200)
        get_al = client.get("/api/sensors/aliases")
        self.assertEqual(get_al.status_code, 200)
        self.assertEqual(get_al.json()["aliases"].get("soil_ch2"), "Piante Balcone")

    def test_rain_start_and_forecast_alerts(self):
        from backend.alert_engine import AlertEngine
        import time

        test_engine = AlertEngine()
        sent_alerts = []

        # Monkeypatch notifier for testing
        def mock_send(alert_type, title, message, priority="normal", extra_data=None):
            sent_alerts.append({"type": alert_type, "title": title, "msg": message, "prio": priority})

        from backend import alert_engine
        original_send = alert_engine.notifier.send_alert
        alert_engine.notifier.send_alert = mock_send

        try:
            now = time.time()
            test_engine.is_raining = False
            test_engine.last_rain_start_alert = 0.0
            test_engine.last_rain_alert = 0.0
            test_engine.last_rain_burst_alert = 0.0

            # 1. First rain reading (rain start)
            self.assertFalse(test_engine.is_raining)
            test_engine._check_rain({"rain_rate_mm_hr": 0.8, "event_rain_mm": 0.2}, now)
            self.assertTrue(test_engine.is_raining)
            self.assertEqual(len(sent_alerts), 1)
            self.assertEqual(sent_alerts[0]["type"], "rain_start")
            self.assertIn("Ha Iniziato a Piovere", sent_alerts[0]["title"])

            # 2. Second rain reading during the same rain event (should not re-trigger rain_start)
            sent_alerts.clear()
            test_engine._check_rain({"rain_rate_mm_hr": 1.2, "event_rain_mm": 0.4}, now + 10)
            self.assertEqual(len(sent_alerts), 0)

            # 3. Heavy rain (rain rate >= 5.0 mm/h) triggers rain_heavy alert
            test_engine._check_rain({"rain_rate_mm_hr": 8.5, "event_rain_mm": 2.0}, now + 20)
            self.assertEqual(len(sent_alerts), 1)
            self.assertEqual(sent_alerts[0]["type"], "rain")
            self.assertIn("Pioggia Intensa", sent_alerts[0]["title"])

            # 4. Rain stops (after 900+ seconds of 0 rain, is_raining resets)
            test_engine._check_rain({"rain_rate_mm_hr": 0.0, "event_rain_mm": 0.0}, now + 1000)
            self.assertFalse(test_engine.is_raining)
        finally:
            alert_engine.notifier.send_alert = original_send

    def test_elevation_and_pressure_conversion(self):
        from backend.analytics import abs_to_rel_pressure, calc_zambretti_forecast
        from backend.config import settings

        self.assertEqual(settings.ELEVATION, 68.0)
        self.assertEqual(settings.LOCATION_NAME, "Corigliano-Rossano")

        # Test absolute to relative pressure conversion at 68m
        # At 1008.0 hPa abs and 68m, rel should be approx 1016.1 hPa (+8.1 hPa)
        p_rel = abs_to_rel_pressure(1008.0, elevation_m=68.0, temp_c=20.0)
        self.assertAlmostEqual(p_rel, 1016.1, delta=0.2)

        # Test Zambretti with calculated MSLP
        z_res = calc_zambretti_forecast(p_rel, pressure_diff_3h=-1.2, wind_deg=180)
        self.assertIn("letter", z_res)
        self.assertIn("text", z_res)

    def test_tuya_service_and_db_config(self):
        from backend.tuya_service import tuya_service
        from backend.database import get_tuya_device_configs, save_tuya_device_config

        # Test DB save and retrieve
        test_dev_id = "test_plug_123"
        save_tuya_device_config(test_dev_id, enabled=True, custom_name="Test Presa Forno", category="cz", icon="🔌")
        configs = get_tuya_device_configs()
        self.assertIn(test_dev_id, configs)
        self.assertTrue(configs[test_dev_id]["enabled"])
        self.assertEqual(configs[test_dev_id]["custom_name"], "Test Presa Forno")

        # Test toggle to disabled
        save_tuya_device_config(test_dev_id, enabled=False)
        configs = get_tuya_device_configs()
        self.assertFalse(configs[test_dev_id]["enabled"])

        # Test status formatting
        mock_dev_info = {
            "id": test_dev_id,
            "name": "Smart Socket Raw",
            "category": "cz",
            "product_name": "smart plug"
        }
        mock_raw_status = [
            {"code": "switch_1", "value": True},
            {"code": "cur_power", "value": 1500}, # 150.0 W
            {"code": "cur_voltage", "value": 2305}, # 230.5 V
            {"code": "cur_current", "value": 650} # 0.65 A
        ]
        formatted = tuya_service._format_device_status(mock_dev_info, mock_raw_status, configs[test_dev_id])
        self.assertEqual(formatted["name"], "Test Presa Forno")
        self.assertFalse(formatted["enabled"])
        self.assertTrue(formatted["is_on"])
        self.assertEqual(formatted["power_w"], 150.0)
        self.assertEqual(formatted["voltage_v"], 230.5)
        self.assertEqual(formatted["current_a"], 0.65)

    def test_alert_badges_and_read_status(self):
        from backend.database import log_alert_db, get_unread_alerts_count, mark_all_alerts_as_read, get_alert_logs, mark_alert_as_read
        from fastapi.testclient import TestClient
        from backend.main import app

        # Inserisci notifiche di test
        log_alert_db("lightning", "Fulmine Vicino", "Fulmine a 5km", {"distance_km": "5"})
        log_alert_db("freeze", "Allerta Gelo", "Temperatura a 0°C", {"temp_c": "0"})
        
        unread = get_unread_alerts_count()
        self.assertGreaterEqual(unread, 2)

        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN} if settings.AUTH_TOKEN else {})
        res = client.get("/api/alerts/unread-count")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["unread_count"], unread)

        # Segna tutte come lette
        res_mark = client.post("/api/alerts/mark-all-read")
        self.assertEqual(res_mark.status_code, 200)
        self.assertEqual(res_mark.json()["unread_count"], 0)
        self.assertEqual(get_unread_alerts_count(), 0)

        # Verifica conteggio a zero
        res_zero = client.get("/api/alerts/unread-count")
        self.assertEqual(res_zero.json()["unread_count"], 0)

    def test_history_kpis_and_page(self):
        from backend.database import get_history_kpis, get_connection
        from fastapi.testclient import TestClient
        from backend.main import app

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO weather_records (timestamp, temp_c, humidity, temp_in_c, humidity_in, pressure_rel_hpa, wind_speed_kmh, wind_gust_kmh, daily_rain_mm, rain_rate_mm_hr, solar_radiation, uv_index)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, ("2026-08-18 10:00:00", 28.5, 55, 23.0, 50, 1014.2, 12.0, 22.5, 4.2, 1.5, 750, 7))
        conn.commit()
        conn.close()

        kpis = get_history_kpis()
        self.assertGreaterEqual(kpis["total_records"], 1)
        self.assertIsNotNone(kpis["max_temp"])
        self.assertIsNotNone(kpis["max_gust"])
        self.assertGreaterEqual(kpis["total_rain"], 4.2)

        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN} if settings.AUTH_TOKEN else {})
        res = client.get("/history")
        self.assertEqual(res.status_code, 200)
        self.assertIn("Riepilogo Parametri del Periodo", res.text)
        self.assertIn("history-record-card", res.text)
        self.assertIn("export/csv", res.text)

        # Test API search kpis
        api_res = client.get("/api/search/kpis")
        self.assertEqual(api_res.status_code, 200)
        self.assertIn("max_temp", api_res.json())

    def test_devices_page_and_apis(self):
        from fastapi.testclient import TestClient
        from backend.main import app

        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN} if settings.AUTH_TOKEN else {})
        res = client.get("/devices")
        self.assertEqual(res.status_code, 200)
        self.assertIn("<h1>Casa</h1>", res.text)
        self.assertIn("devices-header-card", res.text)
        self.assertIn("devices-grid", res.text)

        # Test devices all API
        api_res = client.get("/api/devices/all")
        self.assertEqual(api_res.status_code, 200)
        self.assertIn("devices", api_res.json())
        self.assertIn("stats", api_res.json())

    def test_house_breakdown_api(self):
        from fastapi.testclient import TestClient
        from backend.main import app
        from backend.aton_service import aton_service

        # Imposta dati energetici mock per Aton
        aton_service.latest_data = {
            "p_utenze": 650.0,
            "p_solare": 1200.0,
            "p_batteria": -550.0,
            "p_rete": 0.0,
            "soc": 85.0
        }

        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN} if settings.AUTH_TOKEN else {})
        res = client.get("/api/energy/house-breakdown")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("total_house_w", data)
        self.assertEqual(data["total_house_w"], 650.0)
        self.assertIn("monitored_power_w", data)
        self.assertIn("unmonitored_power_w", data)
        self.assertIn("monitored_pct", data)
        self.assertIn("unmonitored_pct", data)
        self.assertIn("active_consumers", data)
        self.assertIn("standby_devices", data)
        self.assertIsInstance(data["active_consumers"], list)
        self.assertIsInstance(data["standby_devices"], list)

        # Verifica che nessuna entità non elettrica (presenza, salute, bilancia) sia nei consumatori attivi
        for c in data["active_consumers"]:
            self.assertNotIn(c.get("type"), ("presence", "health", "scale", "sensor"))
            if c.get("power_w", 0) <= 0:
                self.assertIn(c.get("type"), ("climate", "thermostat", "appliance"))

    def test_homeassistant_service_parsing(self):
        from backend.homeassistant_service import HomeAssistantService
        ha = HomeAssistantService()
        ha.entities = {
            "sensor.lavanderia_lavatrice_machine_state": {"state": "run", "attributes": {"friendly_name": "Lavatrice Machine State"}},
            "sensor.lavanderia_lavatrice_job_state": {"state": "wash", "attributes": {"friendly_name": "Lavatrice Job State"}},
            "sensor.lavanderia_lavatrice_completion_time": {"state": "2026-08-24T08:30:00+00:00", "attributes": {}},
            "select.lavanderia_lavatrice_temperatura_dell_acqua": {"state": "40 °C", "attributes": {}},
            "select.lavanderia_lavatrice_spin_level": {"state": "1200 rpm", "attributes": {}},
            "sensor.cucina_lavastoviglie_machine_state": {"state": "run", "attributes": {"friendly_name": "Lavastoviglie Machine State"}},
            "sensor.cucina_lavastoviglie_job_state": {"state": "rinse", "attributes": {"friendly_name": "Lavastoviglie Job State"}},
            "sensor.cucina_lavastoviglie_completion_time": {"state": "2026-08-24T07:45:00+00:00", "attributes": {}},
            "person.vincenzo_curia": {"state": "home", "attributes": {"friendly_name": "Vincenzo Curia", "latitude": 39.62, "longitude": 16.50}},
            "sensor.galaxy_s26_ultra_battery_level": {"state": "88", "attributes": {"unit_of_measurement": "%"}},
            "valve.aiuola_valve": {"state": "closed", "attributes": {"friendly_name": "Aiuola Valvola"}},
            "switch.cisterna_presa": {"state": "on", "attributes": {"friendly_name": "Presa Cisterna"}},
            "sensor.cisterna_presa_power": {"state": "120.5", "attributes": {"unit_of_measurement": "W"}}
        }

        w = ha.parse_washer_data()
        self.assertTrue(w["is_on"])
        self.assertTrue(w["is_running"])
        self.assertEqual(w["water_temp"], "40 °C")
        self.assertEqual(w["spin_speed"], "1200 rpm")

        dw = ha.parse_dishwasher_data()
        self.assertTrue(dw["is_on"])
        self.assertTrue(dw["is_running"])

        p = ha.parse_presence_data()
        self.assertTrue(p["is_present"])
        self.assertEqual(p["battery_percent"], 88)

        summary = ha.get_summary(
            energy_latest={"p_solare": 3000.0, "soc": 90.0, "p_batteria": 100.0},
            drying_index={"score": 90, "status": "excellent", "desc": "Condizioni ideali"}
        )
        self.assertTrue(summary["solar_synergy"]["solar_optimal"])
        self.assertTrue(summary["presence"]["is_present"])
        self.assertEqual(summary["presence"]["battery_percent"], 88)

        catalog = ha.get_catalog_devices()
        self.assertGreater(len(catalog), 0)
        cat_ids = [d["id"] for d in catalog]
        self.assertIn("hass_washer", cat_ids)
        self.assertIn("hass_dishwasher", cat_ids)
        self.assertIn("hass_presence", cat_ids)
        self.assertIn("hass_valve.aiuola_valve", cat_ids)

        valve_dev = next(d for d in catalog if d["id"] == "hass_valve.aiuola_valve")
        self.assertEqual(valve_dev["category"], "irrigation")
        self.assertEqual(valve_dev["icon"], "💧")

        # Verifica che il parser di irrigazione NON generi valvole fittizie se vuoto
        empty_irr = ha.parse_irrigation_data()
        self.assertEqual(len(empty_irr["valves"]), 1) # solo la reale valve.aiuola_valve
        self.assertEqual(empty_irr["valves"][0]["id"], "valve.aiuola_valve")

    def test_homeassistant_shutters_and_irrigation_categorization(self):
        from backend.homeassistant import CatalogHelper, parse_irrigation_data
        
        entities = {
            "cover.persiana_camera": {"state": "open", "attributes": {"friendly_name": "Persiana Camera"}},
            "switch.tenda_balcone": {"state": "off", "attributes": {"friendly_name": "Tenda Balcone", "device_class": "curtain"}},
            "switch.valvola_irrigazione_orto": {"state": "off", "attributes": {"friendly_name": "Valvola Irrigazione Orto"}},
            "switch.presa_tv": {"state": "on", "attributes": {"friendly_name": "Presa TV"}}
        }

        devices = CatalogHelper.get_catalog_devices(entities)
        dev_by_id = {d["raw_id"]: d for d in devices}

        self.assertEqual(dev_by_id["cover.persiana_camera"]["category"], "shutters")
        self.assertEqual(dev_by_id["cover.persiana_camera"]["icon"], "🪟")
        self.assertEqual(dev_by_id["switch.tenda_balcone"]["category"], "shutters")
        self.assertEqual(dev_by_id["switch.valvola_irrigazione_orto"]["category"], "irrigation")
        self.assertEqual(dev_by_id["switch.valvola_irrigazione_orto"]["icon"], "💧")
        self.assertEqual(dev_by_id["switch.presa_tv"]["category"], "plugs")

        # Verifica che senza entità di irrigazione restituisca 0 valvole (nessun mock)
        no_valves_irr = parse_irrigation_data({"switch.presa_tv": {"state": "on"}})
        self.assertEqual(len(no_valves_irr["valves"]), 0)
        self.assertFalse(no_valves_irr["is_open"])

    def test_homeassistant_modular_package(self):
        from backend.homeassistant import (
            HomeAssistantClient, CatalogHelper, DeviceController, SynergiesHelper,
            parse_washer_data, parse_dishwasher_data, parse_presence_data,
            parse_climate_data, parse_irrigation_data, parse_energy_data
        )

        # 1. Test Client defaults
        client = HomeAssistantClient()
        self.assertEqual(len(client.entities), 0)

        # 2. Test Climate Parser
        mock_entities = {
            "climate.termostato_salotto": {
                "state": "heat",
                "attributes": {
                    "friendly_name": "Termostato Salotto",
                    "current_temperature": 20.5,
                    "temperature": 22.0,
                    "hvac_modes": ["off", "heat", "auto"]
                }
            },
            "sensor.pv_power": {"state": "2400.0"},
            "sensor.battery_soc": {"state": "75.0"},
            "sensor.battery_power": {"state": "-800.0"},
            "sensor.house_power": {"state": "1600.0"},
            "switch.scaldabagno": {"state": "on", "attributes": {"friendly_name": "Scaldabagno"}},
            "sensor.scaldabagno_potenza": {"state": "1200.0"}
        }

        climates = parse_climate_data(mock_entities)
        self.assertEqual(len(climates), 1)
        self.assertEqual(climates[0]["name"], "Termostato Salotto")
        self.assertEqual(climates[0]["current_temp"], 20.5)
        self.assertEqual(climates[0]["target_temp"], 22.0)
        self.assertTrue(climates[0]["is_on"])

        # 3. Test Energy Parser from HA entities
        energy = parse_energy_data(mock_entities)
        self.assertIsNotNone(energy)
        self.assertEqual(energy["p_solare"], 2400.0)
        self.assertEqual(energy["soc"], 75.0)
        self.assertEqual(energy["p_batteria"], -800.0)
        self.assertEqual(energy["p_utenze"], 1600.0)

        # 4. Test CatalogHelper Power Map
        power_map = CatalogHelper.build_power_map(mock_entities)
        self.assertEqual(power_map.get("scaldabagno"), 1200.0)

        # 5. Test DeviceController ID resolution
        controller = DeviceController(client)
        self.assertEqual(controller.resolve_entity_id("04564850cc50e3d1ca35"), "switch.cisterna_presa")
        self.assertEqual(controller.resolve_entity_id("luce_corridoio"), "switch.luce_corridoio")
        self.assertEqual(controller.resolve_entity_id("light.luce_cucina"), "light.luce_cucina")

        # 6. Test SynergiesHelper
        sol_syn = SynergiesHelper.calculate_solar_synergy(p_solare=2000.0, soc=80.0)
        self.assertTrue(sol_syn["solar_optimal"])
        self.assertEqual(sol_syn["solar_badge_class"], "badge-success")

        dry_syn = SynergiesHelper.calculate_drying_synergy(
            washer_data={"is_running": True},
            drying_index={"score": 75, "desc": "Ottimo"}
        )
        self.assertIsNotNone(dry_syn)
        self.assertTrue(dry_syn["optimal"])


    @staticmethod
    def _hz_hours(date, temps=None, gusts=None, rain=None, codes=None, start=0):
        hours = []
        for i in range(start, 24):
            hours.append({
                "iso_time": f"{date}T{i:02d}:00", "hour_label": f"{i:02d}:00",
                "temp_c": (temps or {}).get(i, 15.0), "apparent_temp_c": (temps or {}).get(i, 15.0),
                "wind_gust_kmh": (gusts or {}).get(i, 10.0), "wind_dir_name": "Maestrale",
                "rain_mm": (rain or {}).get(i, 0.0), "weather_code": (codes or {}).get(i, 1),
            })
        return hours

    def test_forecast_hazards_detects_cold_wind_rain_and_storms(self):
        from backend.forecast_hazards import detect_day_hazards

        day = {"date": "2026-01-10", "temp_min": -1.0, "temp_max": 8.0, "rain_sum_mm": 65.0, "uv_max": 2.0}
        hours = self._hz_hours("2026-01-10", temps={5: -1.0}, gusts={14: 55.0, 15: 78.0, 16: 60.0},
                               rain={15: 12.0, 16: 4.0}, codes={15: 96})
        found = {h["type"]: h for h in detect_day_hazards(day, hours)}

        self.assertEqual(found["cold"]["level"], 2)
        self.assertEqual(found["cold"]["title"], "Gelo")
        self.assertEqual(found["wind"]["level"], 2)
        self.assertIn("78 km/h tra le 14 e le 16", found["wind"]["detail"])
        self.assertEqual(found["rain"]["level"], 2)
        self.assertEqual(found["thunder"]["title"], "Temporali con grandine")
        self.assertNotIn("heat", found)
        self.assertNotIn("uv", found)

    def test_forecast_hazards_quiet_day_has_none_and_heat_levels(self):
        from backend.forecast_hazards import detect_day_hazards

        calm = {"date": "2026-05-10", "temp_min": 14.0, "temp_max": 23.0, "rain_sum_mm": 1.0, "uv_max": 6.0,
                "normal": {"tmax": 22.0, "tmin": 13.0}}
        self.assertEqual(detect_day_hazards(calm, self._hz_hours("2026-05-10")), [])

        hot = {"date": "2026-07-20", "temp_min": 26.0, "temp_max": 41.0, "rain_sum_mm": 0.0, "uv_max": 9.0}
        found = {h["type"]: h for h in detect_day_hazards(hot, self._hz_hours("2026-07-20", temps={14: 41.0}))}
        self.assertEqual(found["heat"]["level"], 3)
        self.assertEqual(found["heat_night"]["level"], 1)
        self.assertFalse(found["uv"]["notify"], "UV da solo a livello attenzione non deve notificare")

        prev = {"temp_max": 20.0}
        cool = {"date": "2026-03-02", "temp_min": 6.0, "temp_max": 11.0, "rain_sum_mm": 0.0, "uv_max": 3.0,
                "normal": {"tmax": 17.0, "tmin": 9.0}}
        found = {h["type"]: h for h in detect_day_hazards(cool, self._hz_hours("2026-03-02"), prev)}
        self.assertEqual(found["swing"]["title"], "Crollo delle temperature")
        self.assertNotIn("cold", found, "6 °C sotto la media non basta: la soglia è 7")

    def test_forecast_hazards_today_only_counts_remaining_hours(self):
        from datetime import datetime as _dt
        from backend.forecast_hazards import attach_hazards, upcoming_hazards

        days = [
            {"date": "2026-07-20", "day_name": "Oggi", "temp_min": 22.0, "temp_max": 39.0, "rain_sum_mm": 45.0, "uv_max": 10.0},
            {"date": "2026-07-21", "day_name": "Domani", "temp_min": 21.0, "temp_max": 30.0, "rain_sum_mm": 0.0, "uv_max": 5.0},
        ]
        hours = (self._hz_hours("2026-07-20", temps={14: 39.0, 21: 27.0}, rain={8: 30.0, 9: 15.0})
                 + self._hz_hours("2026-07-21", gusts={3: 95.0}))
        attach_hazards(days, hours, _dt(2026, 7, 20, 20, 30))

        self.assertEqual(days[0]["hazards"], [], "Alle 20:30 il caldo e la pioggia della giornata sono già passati")
        self.assertEqual([h["type"] for h in days[1]["hazards"]], ["wind", "swing"])
        top = upcoming_hazards(days, _dt(2026, 7, 20, 20, 30))[0]
        self.assertEqual((top["type"], top["level"], top["day_name"]), ("wind", 3, "Domani"))

        # Dopo mezzanotte la cache parte ancora da ieri: ieri non va segnalato come "oggi"
        attach_hazards(days, hours, _dt(2026, 7, 21, 0, 10))
        self.assertEqual(days[0]["hazards"], [])
        self.assertEqual(upcoming_hazards(days, _dt(2026, 7, 21, 0, 10))[0]["date"], "2026-07-21")

    def test_forecast_hazard_alert_is_sent_once_and_again_only_if_worse(self):
        from backend.alert_engine import AlertEngine
        from backend import alert_engine as ae

        def forecast(level):
            hz = {"type": "wind", "level": level, "level_label": "Forte", "icon": "💨", "title": "Burrasca",
                  "detail": "Raffiche fino a 75 km/h", "notify": True}
            quiet = {"type": "uv", "level": 1, "level_label": "Attenzione", "icon": "☀️", "title": "UV molto alto",
                     "detail": "", "notify": False}
            today = settings.now_local().strftime("%Y-%m-%d")
            yesterday = (settings.now_local() - timedelta(days=1)).strftime("%Y-%m-%d")
            return {"is_stale": False, "daily": [{"date": yesterday, "hazards": [dict(hz, type="rain")]},
                                                 {"date": today, "hazards": [hz, quiet]}]}

        eng = AlertEngine.__new__(AlertEngine)
        eng.notified_forecast_hazards = {"2020-01-01:wind": 2}
        eng._save_state = lambda: None
        with patch("backend.forecast_service.forecast_service.fetch_open_meteo", side_effect=lambda: forecast(2)), \
             patch.object(ae.notifier, "send_alert") as send:
            eng.check_forecast_hazards()
            eng._last_forecast_hazard_check = 0.0
            eng.check_forecast_hazards()
        self.assertEqual(send.call_count, 1)
        self.assertEqual(send.call_args.kwargs["alert_type"], "forecast_hazard")
        self.assertEqual(send.call_args.kwargs["priority"], "high")
        self.assertNotIn("UV", send.call_args.kwargs["message"])
        self.assertNotIn("2020-01-01:wind", eng.notified_forecast_hazards, "I giorni passati vanno dimenticati")

        eng._last_forecast_hazard_check = 0.0
        with patch("backend.forecast_service.forecast_service.fetch_open_meteo", side_effect=lambda: forecast(3)), \
             patch.object(ae.notifier, "send_alert") as send:
            eng.check_forecast_hazards()
        self.assertEqual(send.call_count, 1, "Se il fenomeno peggiora si avvisa di nuovo")
        self.assertEqual(send.call_args.kwargs["priority"], "urgent")

    def test_climate_turn_on_keeps_last_mode_or_follows_room_temperature(self):
        from backend.homeassistant.controllers import pick_climate_on_mode

        split = {"attributes": {"hvac_modes": ["off", "cool", "heat", "dry", "fan_only"], "current_temperature": 17.5}}
        self.assertEqual(pick_climate_on_mode(split), "heat", "Stanza fredda: si riaccende in riscaldamento")
        self.assertEqual(pick_climate_on_mode(split, "dry"), "dry", "L'ultima modalità usata ha la precedenza")
        split["attributes"]["current_temperature"] = 27.0
        self.assertEqual(pick_climate_on_mode(split), "cool")
        thermostat = {"attributes": {"hvac_modes": ["off", "heat"], "current_temperature": 26.0}}
        self.assertEqual(pick_climate_on_mode(thermostat, "cool"), "heat", "Mai una modalità che l'apparecchio non ha")
        self.assertEqual(pick_climate_on_mode({}), "cool")

    def test_turn_all_never_touches_ventilation_units(self):
        from backend.routers.devices import _is_protected_device

        self.assertTrue(_is_protected_device({"raw_id": "fan.vmc_soggiorno", "name": "VMC Soggiorno", "type": "fan"}))
        self.assertTrue(_is_protected_device({"raw_id": "switch.frigo", "name": "Presa frigo"}))
        self.assertFalse(_is_protected_device({"raw_id": "climate.cucina", "name": "Clima cucina"}))

    def test_vmc_drops_humidity_boost_when_sensor_is_missing(self):
        from backend import vmc_automation as V

        cfg = dict(V.DEFAULTS)
        dev = {"humidity": None, "temp_indoor": 21.0, "temp_outdoor": 12.0, "preset_modes": ["night"]}
        mode, _reason, active = V.desired_mode(dev, cfg, datetime(2026, 12, 10, 15, 0), True)
        self.assertFalse(active)
        self.assertFalse(mode.startswith(f"speed:{cfg['humid_speed_day']}") and cfg["humid_speed_day"] != 2)

    def test_pressure_trend_ignores_a_reading_older_than_the_3h_window(self):
        import sqlite3
        from backend import database as db

        def conn_with(hours_ago):
            conn = sqlite3.connect(":memory:")
            conn.row_factory = sqlite3.Row
            conn.execute("CREATE TABLE weather_records (timestamp TEXT, pressure_rel_hpa REAL)")
            ts = (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).isoformat()
            conn.execute("INSERT INTO weather_records VALUES (?, ?)", (ts, 1020.0))
            return conn

        with patch.object(db, "get_connection", side_effect=lambda: conn_with(9)):
            self.assertFalse(db.get_pressure_trend(1015.0)["is_storm_alert"], "9 ore fa non è un calo in 3 ore")
        with patch.object(db, "get_connection", side_effect=lambda: conn_with(3.2)):
            self.assertTrue(db.get_pressure_trend(1015.0)["is_storm_alert"])

    def test_freeze_and_uv_alert_once_per_episode(self):
        from backend.alert_engine import AlertEngine

        eng = AlertEngine()
        eng._save_state = lambda: None
        eng.last_freeze_alert = eng.last_uv_alert = 0.0
        eng.freeze_notified_temp, eng.last_uv_alert_day = None, ""
        sent = []
        with patch("backend.alert_engine.notifier.send_alert", side_effect=lambda **kw: sent.append(kw["alert_type"])):
            t0 = time.time()
            eng._check_temperatures({"temp_c": 0.5}, t0)
            eng._check_temperatures({"temp_c": 0.2}, t0 + 3 * 3600)      # stessa gelata, 3 ore dopo
            self.assertEqual(sent, ["freeze"])
            eng._check_temperatures({"temp_c": -2.0}, t0 + 6 * 3600)     # peggiora di oltre 2 °C
            self.assertEqual(sent, ["freeze", "freeze"])
            eng._check_temperatures({"temp_c": 6.0}, t0 + 12 * 3600)     # episodio finito
            eng._check_temperatures({"temp_c": 0.8}, t0 + 30 * 3600)     # notte dopo
            self.assertEqual(sent, ["freeze", "freeze", "freeze"])

    def test_offline_alert_waits_after_startup(self):
        from backend.alert_engine import AlertEngine
        from backend import alert_engine as ae

        eng = AlertEngine()
        eng._save_state = lambda: None
        eng.is_station_offline = False
        offline = {"status": "offline", "seconds_ago": 1800}
        with patch.object(ae, "get_station_status", return_value=offline), \
             patch.object(ae.notifier, "send_alert") as send:
            eng.check_offline_watchdog()
            self.assertEqual(send.call_count, 0, "Appena avviato non si dà la stazione per persa")
            eng._started_at = time.time() - 3600
            eng.check_offline_watchdog()
            self.assertEqual(send.call_count, 1)

    def test_civil_protection_alert_is_not_repeated_at_midnight(self):
        from backend.alert_engine import AlertEngine
        from backend import alert_engine as ae

        orange = {"level": "ARANCIONE", "severity": 2, "label": "Allerta arancione", "icon": "🟠", "active_hazards": []}
        green = {"level": "VERDE", "severity": 0, "label": "Nessuna allerta", "icon": "🟢", "active_hazards": []}
        pending = {"level": "ATTESA", "severity": 0, "label": "In attesa", "icon": "⏳", "active_hazards": []}
        eng = AlertEngine()
        eng._save_state = lambda: None
        eng.cp_notified_days, eng.last_notified_cp_key = {}, ""
        day1 = datetime(2026, 11, 3, 16, 0, tzinfo=timezone.utc)

        def run(now, today, tomorrow):
            eng._last_cp_check_time = 0.0
            data = {"status": "success", "bulletin_id": "b1", "zone_name": "Zona", "today": today, "tomorrow": tomorrow}
            with patch("backend.civil_protection_service.civil_protection_service.fetch_alerts", return_value=data), \
                 patch("backend.config.settings.now_local", return_value=now), \
                 patch.object(ae.notifier, "send_alert") as send:
                eng.check_civil_protection_alerts()
            return send.call_count

        self.assertEqual(run(day1, green, orange), 1)
        self.assertEqual(run(day1 + timedelta(hours=9), orange, pending), 0, "Stesso bollettino dopo mezzanotte")
        red = dict(orange, level="ROSSA", severity=3)
        self.assertEqual(run(day1 + timedelta(hours=10), red, pending), 1, "Se peggiora si avvisa di nuovo")

    def test_downsampling_keeps_soil_moisture_and_averages_wind_direction_as_an_angle(self):
        import sqlite3
        from backend import database as db

        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        cols = [c for c, _ in db._WEATHER_DOWNSAMPLE_COLUMNS]
        conn.execute(f"CREATE TABLE weather_records (id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT, {', '.join(cols)})")
        for minute, wind_dir, soil in ((5, 350.0, '{"ch1": 40.0}'), (25, 10.0, '{"ch1": 44.0, "ch2": 30.0}'), (45, 0.0, None)):
            conn.execute("INSERT INTO weather_records (timestamp, wind_dir_deg, soil_moisture_json, temp_c) VALUES (?, ?, ?, 10.0)",
                         (f"2026-01-05T08:{minute:02d}:00+00:00", wind_dir, soil))
        hours, purged = db._downsample_table_hourly(conn, "weather_records", db._WEATHER_DOWNSAMPLE_COLUMNS, "2026-02-01")
        self.assertEqual((hours, purged), (1, 2))
        row = conn.execute("SELECT wind_dir_deg, soil_moisture_json FROM weather_records").fetchone()
        self.assertEqual(row["wind_dir_deg"], 0.0, "350° e 10° sono nord, non sud")
        self.assertEqual(json.loads(row["soil_moisture_json"]), {"ch1": 42.0, "ch2": 30.0})

    def test_database_backup_is_a_valid_copy_and_old_ones_are_pruned(self):
        import sqlite3
        import tempfile
        from backend import database as db

        with tempfile.TemporaryDirectory() as tmp:
            src_path = os.path.join(tmp, "live.db")
            src = sqlite3.connect(src_path)
            src.execute("CREATE TABLE weather_records (timestamp TEXT, temp_c REAL)")
            src.execute("INSERT INTO weather_records VALUES ('2026-12-10T10:00:00+00:00', 12.5)")
            src.commit()
            src.close()
            dest = os.path.join(tmp, "backups")
            os.makedirs(dest)
            for day in ("2026-01-01", "2026-01-02", "2026-01-03"):
                open(os.path.join(dest, f"weather_history_{day}.db"), "w").close()
            with patch.object(db, "DB_PATH", src_path):
                res = db.backup_database(dest, keep=2)
            copy = sqlite3.connect(res["path"])
            self.assertEqual(copy.execute("SELECT temp_c FROM weather_records").fetchone()[0], 12.5)
            copy.close()
            self.assertEqual(len(os.listdir(dest)), 2)
            self.assertIn("weather_history_2026-01-03.db", os.listdir(dest))

    def test_station_reading_with_future_date_or_impossible_values_is_sanitized(self):
        from backend.ecowitt_parser import parse_ecowitt_payload, drop_implausible_values

        parsed = parse_ecowitt_payload({"PASSKEY": "MOCK", "dateutc": "2031-01-01 00:00:00", "tempf": "9999", "humidity": "55"})
        ts = datetime.fromisoformat(parsed["timestamp"])
        self.assertLess(abs((ts - datetime.now(timezone.utc)).total_seconds()), 60, "Una data futura diventa 'adesso'")
        dropped = drop_implausible_values(parsed)
        self.assertIsNone(parsed["temp_c"])
        self.assertEqual(parsed["humidity"], 55.0)
        self.assertTrue(any(d.startswith("temp_c=") for d in dropped))

    def test_manual_routine_run_does_not_consume_the_scheduled_run(self):
        from backend import routines as R

        calls = []

        class FakeConn:
            def execute(self, sql, params=()):
                calls.append((sql, params))
            def commit(self): pass
            def close(self): pass

        with patch.object(R, "get_connection", return_value=FakeConn()):
            R._mark_run("r1", None, {"ok": True})
        sql, params = calls[0]
        self.assertIn("COALESCE(?, last_run_date)", sql)
        self.assertIsNone(params[1], "A mano: la data dell'ultima esecuzione programmata resta com'è")

    def test_device_timer_retries_then_gives_up_and_skips_when_too_late(self):
        import sqlite3
        from backend import database as db
        from backend.device_scheduler import minutes_late

        conn = sqlite3.connect(":memory:", check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE scheduled_device_tasks (task_id TEXT, execute_at TEXT, status TEXT, result_json TEXT)")
        conn.execute("INSERT INTO scheduled_device_tasks VALUES ('t1', '2026-12-10T10:00:00+00:00', 'running', NULL)")

        class Keep:
            def __getattr__(self, name): return getattr(conn, name)
            def close(self): pass

        with patch.object(db, "get_connection", return_value=Keep()):
            self.assertTrue(db.retry_scheduled_task("t1", 60, 3, "timeout"))
            row = conn.execute("SELECT status, result_json FROM scheduled_device_tasks").fetchone()
            self.assertEqual((row["status"], json.loads(row["result_json"])["attempts"]), ("pending", 1))
            self.assertTrue(db.retry_scheduled_task("t1", 60, 3, "timeout"))
            self.assertFalse(db.retry_scheduled_task("t1", 60, 3, "timeout"), "Al terzo errore non si riprova più")
            conn.execute("UPDATE scheduled_device_tasks SET status = 'running'")
            self.assertEqual(db.requeue_interrupted_scheduled_tasks(), 1)

        now = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
        self.assertEqual(minutes_late("2026-12-10T10:00:00+00:00", now), 120.0)
        self.assertIsNone(minutes_late("non una data", now))

    def test_soil_saturated_alert_still_fires_while_raining_but_watering_advice_does_not(self):
        from backend.alert_engine import AlertEngine
        from backend import alert_engine as ae

        eng = AlertEngine()
        eng._save_state = lambda: None
        eng.last_soil_alert, eng.last_soil_wet_alert = {}, {}
        sent = []
        with patch.object(ae.notifier, "send_alert", side_effect=lambda **kw: sent.append(kw["alert_type"])), \
             patch("backend.database.get_sensor_aliases", return_value={}), \
             patch("backend.forecast_service.forecast_service.fetch_open_meteo", return_value={}):
            wet = settings.SOIL_MOISTURE_HIGH_THRESHOLD + 2
            dry = settings.SOIL_MOISTURE_LOW_THRESHOLD - 2
            eng._check_soil_moisture({"soil_moisture": {"ch1": wet, "ch2": dry}, "rain_rate_mm_hr": 4.0}, time.time())
        self.assertEqual(sent, ["soil_wet"])

    def test_laundry_advice_at_wash_end_follows_current_weather(self):
        from backend.alert_engine import laundry_is_good_outside

        self.assertTrue(laundry_is_good_outside({"temp_c": 27.0, "humidity": 40.0, "wind_speed_kmh": 12.0, "solar_radiation": 650.0}))
        self.assertFalse(laundry_is_good_outside({"temp_c": 27.0, "humidity": 40.0, "wind_speed_kmh": 12.0, "solar_radiation": 650.0, "rain_rate_mm_hr": 1.2}))
        self.assertFalse(laundry_is_good_outside({"temp_c": 22.0, "humidity": 45.0, "wind_speed_kmh": 10.0, "solar_radiation": 0.0}), "Di notte no")
        self.assertFalse(laundry_is_good_outside({}))

    def test_token_is_masked_in_access_log_and_cookie_is_secure_over_https(self):
        from backend.helpers.security import redact_token, request_is_https

        self.assertEqual(redact_token("/?token=abc123&x=1"), "/?token=***&x=1")
        self.assertEqual(redact_token("/api/latest?x=1&KEY=zzz"), "/api/latest?x=1&KEY=***")
        self.assertEqual(redact_token("/api/latest"), "/api/latest")

        class Req:
            def __init__(self, headers, scheme):
                self.headers, self.url = headers, type("U", (), {"scheme": scheme})()
        self.assertTrue(request_is_https(Req({"x-forwarded-proto": "https"}, "http")))
        self.assertFalse(request_is_https(Req({}, "http")))

    def test_network_devices_parse_and_catalog_entry(self):
        from backend import network_devices as nd

        parsed = nd.parse_network_devices(
            "Router|https://192.168.1.1; Senza url ; Script|javascript:alert(1); NAS|http://192.168.1.250:8080/cgi"
        )
        self.assertEqual([d["name"] for d in parsed], ["Router", "NAS"])
        self.assertEqual((parsed[0]["host"], parsed[0]["port"]), ("192.168.1.1", 443))
        self.assertEqual(parsed[1]["port"], 8080)

        nd._reachability_cache.clear()
        with patch.object(nd.socket, "create_connection", side_effect=OSError("giù")) as conn:
            devs = nd.get_network_catalog_devices("Router|https://192.168.1.1")
            nd.get_network_catalog_devices("Router|https://192.168.1.1")
        self.assertEqual(conn.call_count, 1, "Il controllo di raggiungibilità va tenuto in cache")
        self.assertEqual(devs[0]["id"], "net_192_168_1_1")
        self.assertEqual(devs[0]["category"], "network")
        self.assertFalse(devs[0]["is_online"])
        self.assertEqual(devs[0]["admin_url"], "https://192.168.1.1")
        nd._reachability_cache.clear()

    def test_devices_deduplication(self):
        from backend.routers.devices import build_devices_catalog
        from backend.homeassistant_service import homeassistant_service

        homeassistant_service.entities = {
            "valve.aiuola_valve": {
                "entity_id": "valve.aiuola_valve",
                "state": "closed",
                "attributes": {"friendly_name": "Valvola Orto HA"}
            }
        }

        catalog = build_devices_catalog()
        valve_devices = [d for d in catalog["devices"] if "valve.aiuola_valve" in d.get("raw_id", "") or "valve.aiuola_valve" in d.get("id", "")]
        self.assertEqual(len(valve_devices), 1, "La valvola presente su HA deve essere inclusa nel catalogo")

    def test_fujitsu_climate_cucina_integration(self):
        from backend.homeassistant import parse_climate_data, CatalogHelper
        from backend.routers.devices import build_devices_catalog
        from backend.homeassistant_service import homeassistant_service

        homeassistant_service.entities = {
            "climate.cucina": {
                "entity_id": "climate.cucina",
                "state": "cool",
                "attributes": {
                    "friendly_name": "Cucina",
                    "current_temperature": 28.5,
                    "temperature": 26.0,
                    "hvac_modes": ["off", "cool", "heat", "auto", "dry"],
                    "fan_modes": ["auto", "low", "medium", "high", "diffuse"],
                    "fan_mode": "medium",
                    "swing_modes": ["vertical", "horizontal", "both"],
                    "swing_mode": "vertical"
                }
            },
            "sensor.climatizzatore_potenza": {"state": "450.0"},
            "sensor.climatizzatore_energia_totale": {"state": "128.5"},
            "sensor.climatizzatore_tensione": {"state": "230.2"},
            "sensor.climatizzatore_corrente": {"state": "2.1"}
        }

        climates = parse_climate_data(homeassistant_service.entities)
        self.assertEqual(len(climates), 1)
        cucina = climates[0]
        self.assertEqual(cucina["name"], "Cucina")
        self.assertEqual(cucina["brand"], "Fujitsu")
        self.assertEqual(cucina["model_name"], "Fujitsu General FGLair (AC-UTY)")
        self.assertEqual(cucina["current_temp"], 28.5)
        self.assertEqual(cucina["target_temp"], 26.0)
        self.assertEqual(cucina["power_w"], 450.0)
        self.assertEqual(cucina["voltage_v"], 230.2)
        self.assertEqual(cucina["energy_total_kwh"], 128.5)
        self.assertTrue(cucina["is_on"])
        self.assertTrue(cucina["rotate_up_down"])

        catalog = build_devices_catalog()
        cucina_dev = next((d for d in catalog["devices"] if "climate.cucina" in d.get("raw_id", "")), None)
        self.assertIsNotNone(cucina_dev)
        self.assertEqual(cucina_dev["category"], "climate")
        self.assertEqual(cucina_dev["category_label"], "Climatizzatore Fujitsu FGLair • HA")
        self.assertEqual(cucina_dev["power_w"], 450.0)


    def test_tropical_nights_and_soil_moisture(self):
        from backend.database import (
            get_tropical_nights_stats, get_soil_moisture_summary,
            check_and_update_records, get_all_records, get_timeseries, get_history_kpis, save_reading
        )
        from fastapi.testclient import TestClient
        from backend.main import app

        # 1. Inserisci letture con notti tropicali e sensori suolo
        from datetime import datetime as _dt, timedelta as _td
        from zoneinfo import ZoneInfo as _Zi
        def _night(day, temp_min, soil):
            # notte completa: una lettura ogni ora dalle 00 alle 08 locali
            start = _dt.fromisoformat(day).replace(tzinfo=_Zi("Europe/Rome"))
            for h in range(9):
                save_reading({"timestamp": (start + _td(hours=h)).astimezone(_Zi("UTC")).isoformat(),
                              "temp_c": temp_min + (0 if h == 4 else 1.0), "soil_moisture": {"ch1": soil}})
        _night("2026-07-15", 22.5, 42.0)
        _night("2026-07-16", 26.2, 40.0)   # Notte Rovente >= 25°C
        _night("2026-07-17", 23.0, 55.0)
        # un giorno con una sola lettura pomeridiana non è una notte registrata
        save_reading({"timestamp": "2026-07-20T13:00:00+00:00", "temp_c": 34.8})

        # 2. Test calcolo statistiche Notti Tropicali
        trop_stats = get_tropical_nights_stats(year=2026)
        self.assertEqual(trop_stats["year"], 2026)
        self.assertGreaterEqual(trop_stats["total_tropical_nights"], 3)
        self.assertGreaterEqual(trop_stats["total_super_tropical_nights"], 1)
        self.assertGreaterEqual(trop_stats["highest_min_temp"], 22.5)
        self.assertLess(trop_stats["highest_min_temp"], 34.8)
        self.assertGreaterEqual(trop_stats["max_streak"], 1)
        self.assertIn("monthly_stats", trop_stats)

        # 3. Test record temp_min_highest
        new_recs = check_and_update_records({
            "temp_min_highest": 26.2,
            "temp_min_highest_date": "2026-07-16",
            "timestamp": "2026-07-16T08:00:00"
        })
        all_records = get_all_records()
        rec_keys = [r["record_key"] for r in all_records]
        self.assertIn("temp_min_highest", rec_keys)

        # 4. Test stato e trend umidità terreno
        soil_summary = get_soil_moisture_summary()
        self.assertTrue(soil_summary["has_sensors"])
        self.assertIn("ch1", soil_summary["channels"])
        self.assertIn("status_label", soil_summary["channels"]["ch1"])
        self.assertIn("trend_icon", soil_summary["channels"]["ch1"])

        # 5. Test timeseries soil moisture
        ts = get_timeseries("24h")
        self.assertIn("soil_moisture", ts)

        # 6. Test KPI archivio con tropical_nights
        kpis = get_history_kpis("2026-07-01", "2026-07-31")
        self.assertIn("tropical_nights", kpis)
        self.assertIn("very_hot_nights", kpis)
        self.assertGreaterEqual(kpis["tropical_nights"], 3)
        self.assertGreaterEqual(kpis["very_hot_nights"], 1)

        # 7. Test API endpoints
        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN} if settings.AUTH_TOKEN else {})
        r_trop = client.get("/api/climate/tropical-nights?year=2026")
        self.assertEqual(r_trop.status_code, 200)
        self.assertIn("total_tropical_nights", r_trop.json())

        r_soil = client.get("/api/soil/summary")
        self.assertEqual(r_soil.status_code, 200)
        self.assertIn("has_sensors", r_soil.json())

        r_page = client.get("/records")
        self.assertEqual(r_page.status_code, 200)
        self.assertIn("Notti tropicali", r_page.text)
        self.assertIn("Notte più calda", r_page.text)

        r_charts = client.get("/charts")
        self.assertEqual(r_charts.status_code, 200)
        self.assertIn("chartSoil", r_charts.text)

        r_radar = client.get("/radar")
        self.assertEqual(r_radar.status_code, 200)
        self.assertIn("radar-map", r_radar.text)
        self.assertIn("STATION_LAT", r_radar.text)
        self.assertIn("RainViewer", r_radar.text)

        r_kiosk = client.get("/kiosk")
        self.assertEqual(r_kiosk.status_code, 200)
        self.assertIn("kiosk-container", r_kiosk.text)
        self.assertIn("kiosk-clock", r_kiosk.text)

        r_home = client.get("/")
        self.assertEqual(r_home.status_code, 200)
        self.assertIn("hero_tropical_pill", r_home.text)

        # 8. Test alert engine soil dry & soil wet
        from backend import alert_engine
        from backend.alert_engine import AlertEngine
        test_engine = AlertEngine()
        test_engine.last_soil_alert = {}
        test_engine.last_soil_wet_alert = {}

        original_send = alert_engine.notifier.send_alert
        mock_soil_alerts = []
        alert_engine.notifier.send_alert = lambda *args, **kwargs: mock_soil_alerts.append((args, kwargs))
        # Previsione deterministica senza pioggia: il test non deve dipendere dal meteo reale
        from backend.forecast_service import forecast_service as _fs
        original_fetch = _fs.fetch_open_meteo
        _fs.fetch_open_meteo = lambda *a, **k: {"hourly_next_36h": []}

        try:
            # Terreno troppo umido / saturo
            test_engine._check_soil_moisture({
                "soil_moisture": {"ch1": 85.0},
                "rain_rate_mm_hr": 0.0,
                "daily_rain_mm": 0.0
            }, now=100000.0)
            self.assertIn("ch1", test_engine.last_soil_wet_alert)

            # Terreno secco
            test_engine._check_soil_moisture({
                "soil_moisture": {"ch2": 12.0},
                "rain_rate_mm_hr": 0.0,
                "daily_rain_mm": 0.0
            }, now=100000.0)
            self.assertIn("ch2", test_engine.last_soil_alert)
        finally:
            _fs.fetch_open_meteo = original_fetch
            alert_engine.notifier.send_alert = original_send

    def test_api_live_security_and_sanitization(self):
        """Verifica che /api/live non esponga MAI credenziali, PASSKEY, MAC o dati raw."""
        from fastapi.testclient import TestClient
        from backend.main import app

        save_reading({
            "PASSKEY": "SECRET_MAC_KEY_12345",
            "stationtype": "GW1100_TEST",
            "raw_data_json": '{"PASSKEY": "SECRET_MAC_KEY_12345"}',
            "raw_payload": "PASSKEY=SECRET_MAC_KEY_12345",
            "station_mac": "AA:BB:CC:DD:EE:FF",
            "temp_c": 24.5,
            "humidity": 55.0,
            "pressure_rel_hpa": 1014.2,
            "wind_speed_kmh": 6.2,
            "rain_rate_mm_hr": 0.0
        })

        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN} if settings.AUTH_TOKEN else {})
        res = client.get("/api/live")
        self.assertEqual(res.status_code, 200)
        data = res.json()

        # Sicurezza
        self.assertNotIn("PASSKEY", data)
        self.assertNotIn("raw_data_json", data)
        self.assertNotIn("raw_payload", data)
        self.assertNotIn("station_mac", data)
        self.assertNotIn("stationtype", data)
        self.assertEqual(data.get("temp_c"), 24.5)
        self.assertIn("analytics", data)
        self.assertIn("now_highlights", data["analytics"])
        self.assertIn("air_quality", data["analytics"])
        self.assertIn("solar_forecast", data["analytics"])
        self.assertIn("rain_nowcast", data["analytics"])

    def test_air_quality_and_pollens_engine(self):
        """Testa il motore di analisi qualità dell'aria EAQI e pollini CAMS."""
        from backend.forecast_service import forecast_service
        from backend.analytics import evaluate_window_ventilation

        mock_raw = {
            "current": {
                "european_aqi": 30,
                "pm2_5": 14.5,
                "pm10": 22.0,
                "nitrogen_dioxide": 18.0,
                "ozone": 55.0,
                "grass_pollen": 45.0,
                "olive_pollen": 12.0
            }
        }
        res = forecast_service._process_air_quality_payload(mock_raw)
        self.assertEqual(res["eaqi"]["value"], 2)
        self.assertEqual(res["eaqi"]["label"], "Buona")
        self.assertEqual(res["pollutants"]["pm2_5"]["val"], 14.5)
        self.assertIn("grass", res["pollens"])
        self.assertEqual(res["pollens"]["grass"]["level"], "Alto")

        # Test cross-check finestre con AQI degradato
        bad_aqi = {
            "eaqi": {"value": 4, "label": "Scadente"},
            "pollutants": {"pm2_5": {"val": 38.0}},
            "dominant_pollen": {"severity_score": 1, "name": "Nessuno"}
        }
        win_advice = evaluate_window_ventilation(
            temp_out=21.0,
            hum_out=50.0,
            temp_in=25.0,
            hum_in=50.0,
            rain_rate=0.0,
            air_quality=bad_aqi
        )
        self.assertEqual(win_advice["status"], "close_aqi")
        self.assertIn("PM2.5", win_advice["desc"])

    def test_evapotranspiration_and_smart_irrigation(self):
        """Testa il calcolo di ET₀ e il consigliere d'irrigazione intelligente WH51."""
        from backend.analytics import calc_evapotranspiration, evaluate_smart_irrigation

        et0 = calc_evapotranspiration(temp_c=28.0, humidity=40.0, solar_rad=600.0, wind_kmh=12.0)
        self.assertGreaterEqual(et0, 2.5)
        self.assertLessEqual(et0, 8.5)

        # 1. Pioggia prevista nelle 24h -> Non irrigare
        adv_rain = evaluate_smart_irrigation(
            soil_moisture_pct=22.0,
            temp_c=28.0,
            solar_rad=600.0,
            rain_forecast_24h_mm=6.5,
            recent_rain_48h_mm=0.0,
            et_mm=et0
        )
        self.assertEqual(adv_rain["status"], "skip_rain")
        self.assertEqual(adv_rain["liters_sqm_rec"], 0.0)

        # 2. Terreno secco e nessuna pioggia -> Consiglia irrigazione
        adv_water = evaluate_smart_irrigation(
            soil_moisture_pct=20.0,
            temp_c=30.0,
            solar_rad=700.0,
            rain_forecast_24h_mm=0.0,
            recent_rain_48h_mm=0.0,
            et_mm=et0
        )
        self.assertEqual(adv_water["status"], "water_needed")
        self.assertGreater(adv_water["liters_sqm_rec"], 1.5)

    def test_solar_forecast_and_battery_predictor(self):
        """Testa la stima di produzione fotovoltaico e finestra elettrodomestici."""
        from backend.forecast_service import forecast_service

        # Previsione fissa: con quella vera il risultato dipendeva dalla stagione e dalla rete
        sunny = {"daily": [{"radiation_mj_m2": 20.0}, {"radiation_mj_m2": 22.0}]}
        with patch.object(forecast_service, "fetch_open_meteo", return_value=sunny):
            res = forecast_service.fetch_solar_forecast(aton_data={"soc": 45, "p_solare": 1500, "p_utenze": 600})
        self.assertGreater(res["tomorrow_est_kwh"], 5.0)
        self.assertIn("11:00", res["best_appliances_window"])
        self.assertIsNotNone(res["battery_100_est"])

    def test_record_delta_threshold_and_cooldown(self):
        """Testa che piccole variazioni e temperature notturne in calo non generino spam di record."""
        from backend.database import check_and_update_records, get_all_records, get_connection
        from backend.alert_engine import AlertEngine

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM weather_extremes WHERE record_key = 'temp_max'")
        cursor.execute("DELETE FROM records_history WHERE record_key = 'temp_max'")
        conn.commit()
        conn.close()

        # Imposta record base
        check_and_update_records("temp_max", 38.0, "2026-08-10 14:00:00")
        
        # Incremento sotto soglia (0.05°C < 0.2°C) -> non deve aggiornare
        upd_small = check_and_update_records("temp_max", 38.05, "2026-08-10 14:05:00")
        self.assertFalse(upd_small["is_new"])

        # Incremento significativo (38.5°C >= 38.2°C) -> deve aggiornare
        upd_big = check_and_update_records("temp_max", 38.5, "2026-08-10 14:30:00")
        self.assertTrue(upd_big["is_new"])

        # Test cooldown per-key su AlertEngine
        ae = AlertEngine()
        ae.last_record_alert_by_key = {}
        now_ts = 1000000.0
        
        # Primo alert su temp_min -> consentito
        can_send_1 = ae._should_send_record_alert("temp_min", now_ts)
        self.assertTrue(can_send_1)
        
        # Secondo alert su temp_min 5 minuti dopo -> bloccato da cooldown
        can_send_2 = ae._should_send_record_alert("temp_min", now_ts + 300.0)
        self.assertFalse(can_send_2)
        
        # Alert su temp_max -> consentito (chiave diversa)
        can_send_3 = ae._should_send_record_alert("temp_max", now_ts + 300.0)
        self.assertTrue(can_send_3)

    def test_climate_automations_config(self):
        from backend.database import get_climate_automations_config, save_climate_automations_config
        cfg = get_climate_automations_config()
        self.assertIn("master_enabled", cfg)
        self.assertIn("away_action", cfg)
        self.assertIn("comfort_guard_action", cfg)
        self.assertIn("comfort_max_temp", cfg)

        saved = save_climate_automations_config({
            "away_action": "notify",
            "max_runtime_hours": 6,
            "comfort_guard_action": "on",
            "comfort_max_temp": 26.0,
            "comfort_min_rest_min": 25
        })
        self.assertEqual(saved["max_runtime_hours"], 6)
        self.assertEqual(saved["comfort_guard_action"], "on")
        self.assertEqual(saved["comfort_max_temp"], 26.0)
        self.assertEqual(saved["comfort_min_rest_min"], 25)

        from fastapi.testclient import TestClient
        from backend.main import app
        from backend.config import settings
        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN})
        resp = client.get("/api/climate/automations/config")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("config", resp.json())
        self.assertEqual(resp.json()["config"]["comfort_max_temp"], 26.0)

        # Test trigger test-action comfort
        resp_test = client.post("/api/climate/automations/test-action", json={"scenario": "comfort"})
        self.assertEqual(resp_test.status_code, 200)
        self.assertEqual(resp_test.json()["status"], "sent")

    def test_civil_protection_days_follow_real_date(self):
        """Il "domani" di un bollettino emesso ieri è l'oggi reale; un giorno non coperto è "in attesa"."""
        from unittest.mock import patch
        from backend.civil_protection_service import civil_protection_service as cps
        green = cps._extract_day_summary(None, "", "today")
        yellow = dict(green, level="GIALLA", severity=1)
        raw = {"status": "success", "bulletin_id": "20261031_1420", "bulletin_today": green, "bulletin_tomorrow": yellow}
        tz = settings.get_tz()

        with patch.object(type(settings), "now_local", lambda self: datetime(2026, 10, 31, 16, 0, tzinfo=tz)):
            v = cps._relative_view(raw)
        self.assertEqual(v["today"]["level"], "VERDE")
        self.assertEqual(v["tomorrow"]["level"], "GIALLA")

        with patch.object(type(settings), "now_local", lambda self: datetime(2026, 11, 1, 9, 0, tzinfo=tz)):
            v = cps._relative_view(raw)
        self.assertEqual(v["today"]["level"], "GIALLA")
        self.assertEqual(v["tomorrow"]["level"], "ATTESA")
        self.assertTrue(v["is_alert_active"])
        self.assertEqual(v["today_date_str"], "dom 1 nov")

        with patch.object(type(settings), "now_local", lambda self: datetime(2026, 11, 2, 9, 0, tzinfo=tz)):
            v = cps._relative_view(raw)
        self.assertEqual(v["today"]["level"], "ATTESA")
        self.assertFalse(v["is_alert_active"])

    def test_civil_protection_service(self):
        from backend.civil_protection_service import (
            civil_protection_service, _parse_alert_level, _point_in_polygon, ALERT_SEVERITY
        )
        
        # Test helper livello di allerta
        self.assertEqual(_parse_alert_level("Assenza di fenomeni"), "VERDE")
        self.assertEqual(_parse_alert_level("ORDINARIA CRITICITA' PER RISCHIO TEMPORALI / ALLERTA GIALLA"), "GIALLA")
        self.assertEqual(_parse_alert_level("MODERATA CRITICITA' / ALLERTA ARANCIONE"), "ARANCIONE")
        self.assertEqual(_parse_alert_level("ELEVATA CRITICITA' / ALLERTA ROSSA"), "ROSSA")

        # Test point in polygon
        poly = [[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0]]
        self.assertTrue(_point_in_polygon(5.0, 5.0, poly))
        self.assertFalse(_point_in_polygon(15.0, 5.0, poly))

        # Test fetch_alerts
        data = civil_protection_service.fetch_alerts()
        self.assertIn("status", data)
        self.assertIn("today", data)
        self.assertIn("tomorrow", data)
        self.assertIn("zone_name", data)
        self.assertIn(data["today"]["level"], ["VERDE", "GIALLA", "ARANCIONE", "ROSSA"])

        # Test API endpoints
        from fastapi.testclient import TestClient
        from backend.main import app
        from backend.config import settings
        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN})
        
        resp = client.get("/api/civil_protection")
        self.assertEqual(resp.status_code, 200)
        json_resp = resp.json()
        self.assertEqual(json_resp["status"], "success")
        self.assertIn("today", json_resp)

        # Test test-alert civil protection
        resp_test = client.post("/api/test-alert?alert_type=civil_protection")
        self.assertEqual(resp_test.status_code, 200)
        self.assertEqual(resp_test.json()["status"], "sent")

    def test_device_scheduler(self):
        from backend.device_scheduler import device_scheduler
        from backend.database import get_active_scheduled_tasks, cancel_scheduled_task
        from fastapi.testclient import TestClient
        from backend.main import app
        from backend.config import settings
        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN})

        # 1. Crea schedule con ritardo 60 minuti (es. accendi clima tra 1 ora)
        t1 = device_scheduler.create_schedule(
            ecosystem="thinq",
            device_id="dev_clima_cameretta_123",
            device_name="Clima Cameretta",
            action="turn_on",
            delay_minutes=60
        )
        self.assertTrue(t1["task_id"].startswith("sched_"))
        self.assertEqual(t1["action"], "turn_on")
        self.assertEqual(t1["device_name"], "Clima Cameretta")

        # 2. Crea schedule con ritardo 300 minuti (es. spegni dopo 5 ore)
        t2 = device_scheduler.create_schedule(
            ecosystem="tuya",
            device_id="dev_cisterna_999",
            device_name="Cisterna",
            action="turn_off",
            delay_minutes=300
        )
        self.assertEqual(t2["action"], "turn_off")

        # 3. Verifica query task attivi
        active = device_scheduler.get_schedules()
        self.assertTrue(any(x["task_id"] == t1["task_id"] for x in active))
        self.assertTrue(any(x["task_id"] == t2["task_id"] for x in active))

        # 4. Verifica API GET /api/devices/schedules
        resp = client.get("/api/devices/schedules")
        self.assertEqual(resp.status_code, 200)
        scheds = resp.json().get("schedules", [])
        self.assertTrue(len(scheds) >= 2)

        # 5. Verifica API POST /api/devices/schedule
        resp_post = client.post("/api/devices/schedule", json={
            "ecosystem": "tuya",
            "device_id": "test_plug_api",
            "device_name": "Presa Test",
            "action": "turn_off",
            "delay_minutes": 15
        })
        self.assertEqual(resp_post.status_code, 200)
        task_api = resp_post.json()["task"]
        self.assertEqual(task_api["action"], "turn_off")

        # 6. Verifica API DELETE /api/devices/schedule/{task_id}
        resp_del = client.delete(f"/api/devices/schedule/{task_api['task_id']}")
        self.assertEqual(resp_del.status_code, 200)
        self.assertEqual(resp_del.json()["status"], "cancelled")

        # 7. Verifica esecuzione task scaduto
        # Crea task già scaduto nel passato
        import backend.device_scheduler
        backend.device_scheduler.notifier.send_alert = MagicMock(return_value={"success": True})
        past_iso = "2020-01-01T00:00:00+00:00"
        t_due = device_scheduler.create_schedule(
            ecosystem="tuya",
            device_id="dev_past",
            device_name="Dispositivo Passato",
            action="turn_off",
            target_time_iso=past_iso
        )
        import asyncio
        loop = asyncio.new_event_loop()
        count = loop.run_until_complete(device_scheduler.execute_due_tasks())
        loop.close()
        self.assertGreaterEqual(count, 1)

        # Pulisci task t1 e t2
        device_scheduler.cancel_schedule(t1["task_id"])
        device_scheduler.cancel_schedule(t2["task_id"])

    def test_tuya_local_crud_and_endpoints(self):
        from backend.database import (
            save_tuya_local_device, get_tuya_local_devices, get_tuya_local_device,
            update_tuya_local_status, update_tuya_local_device_ip, delete_tuya_local_device
        )
        from fastapi.testclient import TestClient
        from backend.main import app
        from backend.config import settings
        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN})

        # 1. Save local device
        save_tuya_local_device(
            device_id="local_test_plug_01",
            name="Presa Cisterna LAN",
            local_key="0123456789abcdef",
            ip_address="192.168.1.150",
            version="3.3",
            category="cz"
        )

        dev = get_tuya_local_device("local_test_plug_01")
        self.assertIsNotNone(dev)
        self.assertEqual(dev["name"], "Presa Cisterna LAN")
        self.assertEqual(dev["local_key"], "0123456789abcdef")
        self.assertEqual(dev["ip_address"], "192.168.1.150")

        # 2. Update status and IP
        update_tuya_local_status("local_test_plug_01", is_on=True, power_w=240.5, voltage_v=229.0, current_a=1.05)
        update_tuya_local_device_ip("local_test_plug_01", "192.168.1.155")
        
        dev_updated = get_tuya_local_device("local_test_plug_01")
        self.assertEqual(dev_updated["ip_address"], "192.168.1.155")
        self.assertTrue(dev_updated["is_on"])
        self.assertEqual(dev_updated["power_w"], 240.5)

        # 3. GET /api/tuya/local/devices
        resp = client.get("/api/tuya/local/devices")
        self.assertEqual(resp.status_code, 200)
        local_devs = resp.json().get("devices", [])
        self.assertTrue(any(d["device_id"] == "local_test_plug_01" for d in local_devs))

        # 4. POST /api/tuya/local/device
        resp_post = client.post("/api/tuya/local/device", json={
            "device_id": "api_local_dev_99",
            "name": "Luce Giardino LAN",
            "local_key": "fedcba9876543210",
            "ip_address": "192.168.1.160",
            "version": "3.3"
        })
        self.assertEqual(resp_post.status_code, 200)

        # 5. DELETE /api/tuya/local/device
        resp_del = client.delete("/api/tuya/local/device/api_local_dev_99")
        self.assertEqual(resp_del.status_code, 200)
        self.assertEqual(resp_del.json()["status"], "ok")

        # Clean up
        delete_tuya_local_device("local_test_plug_01")

    def test_device_aliases_and_rename_endpoints(self):
        from backend.database import save_device_alias, get_device_aliases, delete_device_alias
        from backend.routers.devices import build_devices_catalog
        from fastapi.testclient import TestClient
        from backend.main import app
        from backend.config import settings
        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN})

        # 1. Test database functions
        test_id = "test_alias_dev_100"
        save_device_alias(test_id, "Nuovo Nome Test")
        aliases = get_device_aliases()
        self.assertEqual(aliases.get(test_id), "Nuovo Nome Test")

        # 2. Test API GET /api/devices/aliases
        resp_get = client.get("/api/devices/aliases")
        self.assertEqual(resp_get.status_code, 200)
        self.assertEqual(resp_get.json()["aliases"].get(test_id), "Nuovo Nome Test")

        # 3. Test API POST /api/devices/rename
        resp_rename = client.post("/api/devices/rename", json={
            "device_id": "tuya_test_renamed_plug",
            "alias": "Presa Sala TV",
            "ecosystem": "tuya"
        })
        self.assertEqual(resp_rename.status_code, 200)
        self.assertEqual(resp_rename.json()["alias"], "Presa Sala TV")
        
        aliases_after = get_device_aliases()
        self.assertEqual(aliases_after.get("tuya_test_renamed_plug"), "Presa Sala TV")
        self.assertEqual(aliases_after.get("test_renamed_plug"), "Presa Sala TV")

        # 4. Test GET /devices page loads with timer & rename attributes
        resp_page = client.get("/devices")
        self.assertEqual(resp_page.status_code, 200)
        self.assertIn("modal-rename-box", resp_page.text)
        self.assertIn("card-rename-trigger", resp_page.text)

        # Cleanup
        delete_device_alias(test_id)
        delete_device_alias("tuya_test_renamed_plug")
        delete_device_alias("test_renamed_plug")

    def test_monthly_records_and_digest(self):
        from backend.database import (
            calculate_monthly_summary, save_monthly_summary,
            get_monthly_records, get_all_monthly_summaries,
            rebuild_all_historical_monthly_summaries
        )
        from backend.config import settings
        from backend.alert_engine import engine
        from fastapi.testclient import TestClient
        from backend.main import app

        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN} if settings.AUTH_TOKEN else {})

        # 1. Test rebuild historical summaries
        rebuild_res = rebuild_all_historical_monthly_summaries()
        self.assertEqual(rebuild_res["status"], "success")

        # 2. Test get monthly records and summaries
        m_recs = get_monthly_records()
        self.assertGreaterEqual(len(m_recs), 10)
        
        m_sums = get_all_monthly_summaries(limit=10)
        self.assertIsInstance(m_sums, list)

        # 3. Test API GET /api/records/monthly
        resp_api = client.get("/api/records/monthly")
        self.assertEqual(resp_api.status_code, 200)
        self.assertIn("monthly_records", resp_api.json())
        self.assertIn("monthly_summaries", resp_api.json())

        # 4. Test API GET /api/export/records-csv
        resp_csv = client.get("/api/export/records-csv")
        self.assertEqual(resp_csv.status_code, 200)
        self.assertIn("ALBO DEI RECORD MENSILI STORICI", resp_csv.text)

        # 5. Test send monthly digest simulation
        digest_res = engine.send_monthly_digest(year=2026, month=8)
        self.assertIn("title", digest_res)
        self.assertIn("Resoconto Mensile", digest_res["title"])

    def test_samsung_health_and_health_connect_integration(self):
        from backend.homeassistant.parsers.health import parse_health_data
        from backend.homeassistant.catalog import CatalogHelper
        from backend.homeassistant import homeassistant_service
        from fastapi.testclient import TestClient
        from backend.main import app
        from backend.config import settings

        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN} if settings.AUTH_TOKEN else {})

        # 1. Mock entities dictionary matching user's Samsung S26 Health Connect setup
        mock_entities = {
            "sensor.samsung_s26_daily_steps": {"entity_id": "sensor.samsung_s26_daily_steps", "state": "3450"},
            "sensor.samsung_s26_steps_sensor": {"entity_id": "sensor.samsung_s26_steps_sensor", "state": "140000"},
            "sensor.samsung_s26_total_calories_burned": {"entity_id": "sensor.samsung_s26_total_calories_burned", "state": "2100.5"},
            "sensor.samsung_s26_basal_metabolic_rate": {"entity_id": "sensor.samsung_s26_basal_metabolic_rate", "state": "1650.0"},
            "sensor.samsung_s26_daily_distance": {"entity_id": "sensor.samsung_s26_daily_distance", "state": "1250.0"},
            "sensor.samsung_s26_daily_floors": {"entity_id": "sensor.samsung_s26_daily_floors", "state": "4"},
            "sensor.samsung_s26_heart_rate": {"entity_id": "sensor.samsung_s26_heart_rate", "state": "72.0"},
            "sensor.samsung_s26_oxygen_saturation": {"entity_id": "sensor.samsung_s26_oxygen_saturation", "state": "98.0"},
            "sensor.samsung_s26_vo2_max": {"entity_id": "sensor.samsung_s26_vo2_max", "state": "38.5"},
            "sensor.samsung_s26_sleep_duration": {"entity_id": "sensor.samsung_s26_sleep_duration", "state": "430.0"},
            "sensor.samsung_s26_weight": {"entity_id": "sensor.samsung_s26_weight", "state": "80500.0"},
            "sensor.samsung_s26_body_fat": {"entity_id": "sensor.samsung_s26_body_fat", "state": "27.5"},
            "sensor.samsung_s26_lean_body_mass": {"entity_id": "sensor.samsung_s26_lean_body_mass", "state": "58300.0"},
            "sensor.samsung_s26_body_water_mass": {"entity_id": "sensor.samsung_s26_body_water_mass", "state": "42500.0"},
            "sensor.samsung_s26_bone_mass": {"entity_id": "sensor.samsung_s26_bone_mass", "state": "2900.0"},
            "sensor.samsung_s26_daily_hydration": {"entity_id": "sensor.samsung_s26_daily_hydration", "state": "1500.0"},
            "sensor.samsung_s26_battery_level": {"entity_id": "sensor.samsung_s26_battery_level", "state": "85"}
        }

        # 2. Test parser output
        health = parse_health_data(mock_entities)
        self.assertTrue(health["is_available"])
        self.assertEqual(health["steps"]["daily"], 3450)
        self.assertEqual(health["steps"]["floors"], 4)
        self.assertEqual(health["steps"]["distance_km"], 1.25)
        self.assertEqual(health["calories"]["total_kcal"], 2100.5)
        self.assertEqual(health["calories"]["active_kcal"], 450.5)
        self.assertEqual(health["heart"]["rate_bpm"], 72)
        self.assertEqual(health["heart"]["spo2_pct"], 98.0)
        self.assertEqual(health["sleep"]["duration_formatted"], "7h 10m")
        self.assertEqual(health["body"]["weight_kg"], 80.5)
        self.assertEqual(health["body"]["fat_pct"], 27.5)
        self.assertEqual(health["battery_pct"], 85)

        # 3. Test Catalog inclusion
        catalog_devs = CatalogHelper.get_catalog_devices(mock_entities, enabled=True)
        health_dev = next((d for d in catalog_devs if d["id"] == "hass_health_samsung"), None)
        self.assertIsNotNone(health_dev)
        self.assertEqual(health_dev["category"], "health")
        self.assertIn("passi", health_dev["status_text"])

        # 4. Test API GET /api/health/summary
        resp_h = client.get("/api/health/summary")
        self.assertEqual(resp_h.status_code, 200)

        # 5. Test Live API includes health payload
        resp_live = client.get("/api/live")
        self.assertEqual(resp_live.status_code, 200)
        self.assertIn("health", resp_live.json())

        # 6. Test API GET /api/health/history
        resp_hist = client.get("/api/health/history?days=14")
        self.assertEqual(resp_hist.status_code, 200)
        self.assertIn("history", resp_hist.json())
        self.assertIn("analytics", resp_hist.json())
        self.assertIn("avg_daily_steps_7d", resp_hist.json()["analytics"])

        # 7. Test Smartwatch multi-device step resolution (Watch with 8,750 steps vs Phone with 1,200 steps)
        mock_watch_entities = {
            "sensor.samsung_s26_daily_steps": {"entity_id": "sensor.samsung_s26_daily_steps", "state": "1200"},
            "sensor.galaxy_watch6_steps_sensor": {"entity_id": "sensor.galaxy_watch6_steps_sensor", "state": "8750"},
            "sensor.galaxy_watch6_heart_rate": {"entity_id": "sensor.galaxy_watch6_heart_rate", "state": "76.0"},
            "sensor.galaxy_watch6_battery_level": {"entity_id": "sensor.galaxy_watch6_battery_level", "state": "92"},
            "sensor.samsung_s26_battery_level": {"entity_id": "sensor.samsung_s26_battery_level", "state": "78"},
        }
        watch_health = parse_health_data(mock_watch_entities)
        self.assertTrue(watch_health["is_available"])
        self.assertEqual(watch_health["steps"]["daily"], 8750)
        self.assertEqual(watch_health["steps"]["watch_steps"], 8750)
        self.assertEqual(watch_health["steps"]["phone_steps"], 1200)
        self.assertTrue(watch_health["has_smartwatch"])
        self.assertIn("Galaxy Watch", watch_health["device_name"])
        self.assertEqual(watch_health["watch_battery_pct"], 92)
        self.assertEqual(watch_health["battery_pct"], 78)

        # 8. Test regression fix: Android hardware steps_sensor (cumulative since boot) must not overwrite daily_steps
        # Also test watch battery_level not being overwritten by battery_state ('discharging'), and clean device name
        mock_real_setup = {
            "sensor.samsung_s26_daily_steps": {"entity_id": "sensor.samsung_s26_daily_steps", "state": "2599"},
            "sensor.samsung_s26_steps_sensor": {"entity_id": "sensor.samsung_s26_steps_sensor", "state": "11099"},
            "sensor.samsung_s26_daily_distance": {"entity_id": "sensor.samsung_s26_daily_distance", "state": "1970.974"},
            "sensor.samsung_s26_battery_level": {"entity_id": "sensor.samsung_s26_battery_level", "state": "86"},
            "sensor.galaxy_watch_ultra_70kf_daily_steps": {"entity_id": "sensor.galaxy_watch_ultra_70kf_daily_steps", "state": "778"},
            "sensor.galaxy_watch_ultra_70kf_steps_sensor": {"entity_id": "sensor.galaxy_watch_ultra_70kf_steps_sensor", "state": "345328"},
            "sensor.galaxy_watch_ultra_70kf_battery_level": {"entity_id": "sensor.galaxy_watch_ultra_70kf_battery_level", "state": "100"},
            "sensor.galaxy_watch_ultra_70kf_battery_state": {"entity_id": "sensor.galaxy_watch_ultra_70kf_battery_state", "state": "discharging"},
            "sensor.galaxy_watch_ultra_70kf_current_time_zone": {
                "entity_id": "sensor.galaxy_watch_ultra_70kf_current_time_zone",
                "state": "Central European Summer Time",
                "attributes": {"friendly_name": "Galaxy Watch Ultra (70KF) Current time zone"}
            },
            "sensor.samsung_s26_weight": {
                "entity_id": "sensor.samsung_s26_weight",
                "state": "79900.0",
                "attributes": {"date": "2026-09-05T06:33:57Z", "source": "com.tuya.smartlife"}
            }
        }
        real_health = parse_health_data(mock_real_setup)
        self.assertTrue(real_health["is_available"])
        self.assertEqual(real_health["steps"]["daily"], 2599)  # NOT 11099!
        self.assertEqual(real_health["steps"]["total_odometer"], 345328)
        self.assertEqual(real_health["steps"]["distance_km"], 1.97)  # NOT 8.32 km!
        self.assertEqual(real_health["battery_pct"], 86)
        self.assertEqual(real_health["watch_battery_pct"], 100)  # NOT None!
        self.assertNotIn("Current time zone", real_health["device_name"])
        self.assertIn("Galaxy Watch Ultra", real_health["device_name"])
        self.assertEqual(real_health["body"]["weight_kg"], 79.9)
        self.assertIsNotNone(real_health["body"]["measured_at_formatted"])


    def test_devices_catalog_tristate_and_ecowitt(self):
        from backend.routers.devices import build_devices_catalog
        from backend.database import save_reading
        
        save_reading({
            "temp_c": 26.5,
            "temp_in_c": 24.0,
            "humidity": 45.0,
            "wind_speed_kmh": 8.0,
            "lightning_distance_km": 15.0,
            "lightning_count": 2,
            "lightning_last_time": "10:15",
            "soil_moisture": {"ch1": 58.0}
        })
        
        catalog = build_devices_catalog()
        devices = catalog.get("devices", [])
        dev_ids = [d["id"] for d in devices]
        
        self.assertIn("ecowitt_station_gateway", dev_ids)
        self.assertIn("ecowitt_wh57_lightning", dev_ids)
        
        gw_dev = next(d for d in devices if d["id"] == "ecowitt_station_gateway")
        self.assertEqual(gw_dev["category"], "weather")
        self.assertTrue(gw_dev["is_online"])
        self.assertTrue(gw_dev["is_on"])
        self.assertIn("Connessa & Live", gw_dev["status_text"])
        
        l_dev = next(d for d in devices if d["id"] == "ecowitt_wh57_lightning")
        self.assertEqual(l_dev["category"], "weather")
        self.assertTrue(l_dev["is_online"])
        self.assertTrue(l_dev["is_on"]) # is_on = True because lightning distance detected
    def test_quiet_hours_and_night_alert_system(self):
        """Testa il sistema di Quiet Hours (Non Disturbare Notturno) e preavviso Notte Tropicale."""
        from datetime import datetime
        from unittest.mock import patch
        from backend.config import settings
        from backend.notifier import notifier, EMERGENCY_ALERT_TYPES
        from backend.alert_engine import AlertEngine
        from backend.database import get_alert_logs

        # 1. Test logica intervallo orario is_in_quiet_hours (23:00 - 07:00)
        settings.QUIET_HOURS_ENABLED = True
        settings.QUIET_HOURS_START = 23
        settings.QUIET_HOURS_END = 7

        dt_night_23 = datetime(2026, 8, 10, 23, 15, 0)
        dt_night_03 = datetime(2026, 8, 11, 3, 30, 0)
        dt_morning_06 = datetime(2026, 8, 11, 6, 59, 0)
        dt_morning_07 = datetime(2026, 8, 11, 7, 0, 0)
        dt_day_14 = datetime(2026, 8, 11, 14, 0, 0)

        self.assertTrue(settings.is_in_quiet_hours(dt_night_23))
        self.assertTrue(settings.is_in_quiet_hours(dt_night_03))
        self.assertTrue(settings.is_in_quiet_hours(dt_morning_06))
        self.assertFalse(settings.is_in_quiet_hours(dt_morning_07))
        self.assertFalse(settings.is_in_quiet_hours(dt_day_14))

        # Disabilitando il toggle generale
        settings.QUIET_HOURS_ENABLED = False
        self.assertFalse(settings.is_in_quiet_hours(dt_night_03))
        settings.QUIET_HOURS_ENABLED = True

        # 2. Test soppressione push per allarmi ordinari e passaggio per emergenze durante Quiet Hours
        from backend.notifier import NotificationService
        with patch.object(settings, "is_in_quiet_hours", return_value=True), \
             patch.object(notifier, "_send_web_push") as mock_web_push, \
             patch("requests.post") as mock_requests_post:

            # A. Allarme ordinario (es. batteria scarica alle 03:00 o terreno secco)
            NotificationService.send_alert(
                notifier,
                alert_type="battery_low",
                title="🪫 Batteria Aton Bassa",
                message="Batteria al 15% di notte.",
                priority="normal"
            )
            # Web push e ntfy NON devono essere stati chiamati (silenzio notturno)
            mock_web_push.assert_not_called()
            mock_requests_post.assert_not_called()

            # B. Emergenza reale (es. allagamento, grandine, sovraccarico 4.5 kW)
            NotificationService.send_alert(
                notifier,
                alert_type="leak",
                title="🚨 ALLARME ALLAGAMENTO!",
                message="Rilevata perdita d'acqua.",
                priority="urgent"
            )
            mock_web_push.assert_called_once()
            if settings.ENABLE_NTFY and settings.NTFY_TOPIC:
                mock_requests_post.assert_called_once()

        # 3. Test preavviso Notte Tropicale nel bilancio serale delle 21:00
        ae = AlertEngine()
        _now_l = settings.now_local().replace(tzinfo=None)
        _night0 = _now_l.replace(hour=22, minute=0, second=0, microsecond=0)
        if _now_l.hour < 8:
            _night0 -= timedelta(days=1)
        mock_forecast = {
            "hourly_next_36h": [
                {"iso_time": t, "temp_c": v} for t, v in zip(
                    [(_night0 + timedelta(hours=k)).strftime("%Y-%m-%dT%H:%M") for k in range(-1, 6)],
                    [12.0, 26.5, 25.2, 24.8, 23.5, 22.0, 21.5]
                )
            ]
        }
        with patch("backend.forecast_service.forecast_service.fetch_open_meteo", return_value=mock_forecast), \
             patch.object(notifier, "send_alert") as mock_engine_send_alert:
            res = ae.send_evening_energy_digest()
            self.assertIn("🌴 Notte Tropicale Prevista", res["message"])
            self.assertIn("21.5°C", res["message"])

        # Reset flag
        settings.QUIET_HOURS_ENABLED = True

    def test_fixes_audit_and_optimizations(self):
        import time
        from unittest.mock import patch
        from fastapi.testclient import TestClient
        from backend.main import app
        from backend.alert_engine import AlertEngine
        from backend.ecowitt_parser import parse_ecowitt_payload
        from backend.notifier import NotificationService

        # 1. Test root endpoints for Service Worker, Manifest and Redirect
        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN} if settings.AUTH_TOKEN else {})
        r_sw = client.get("/sw.js")
        self.assertEqual(r_sw.status_code, 200)
        self.assertEqual(r_sw.headers.get("Service-Worker-Allowed"), "/")

        r_man = client.get("/manifest.json")
        self.assertEqual(r_man.status_code, 200)

        r_redir = client.get("/alerts", follow_redirects=False)
        self.assertEqual(r_redir.status_code, 301)
        self.assertEqual(r_redir.headers.get("location"), "/alerts-page")

        # 2. Test Rain event logic fix: event_rain > 0 with rain_rate == 0 must not keep is_raining True
        ae = AlertEngine()
        now = time.time()
        # Start of rain
        ae._check_rain({"rain_rate_mm_hr": 5.0, "event_rain_mm": 5.0}, now)
        self.assertTrue(ae.is_raining)
        # Rain stopped 20 minutes ago, but gateway still reports event_rain = 5.0 mm
        ae._check_rain({"rain_rate_mm_hr": 0.0, "event_rain_mm": 5.0}, now + 1200)
        self.assertFalse(ae.is_raining)

        # 3. Test Lightning count reset at midnight
        ae.last_lightning_count = 15
        ae.last_lightning_epoch = 1700000000
        # Gateway resets to 0 at midnight
        ae._check_lightning({"lightning": {"count_total": 0, "distance_km": None, "last_strike_epoch": 1700000000}}, now)
        self.assertEqual(ae.last_lightning_count, 0)
        # First strike of the new day
        with patch.object(notifier, "send_alert") as mock_l_alert:
            ae._check_lightning({"lightning": {"count_total": 1, "distance_km": 12.0, "last_strike_epoch": 1700000000}}, now + 60)
            self.assertEqual(ae.last_lightning_count, 1)
            mock_l_alert.assert_called_once()

        # 4. Test Ecowitt parser supports both "lightning" and "lightning_num"
        raw_p1 = {"PASSKEY": "MOCK", "lightning": "8", "lightning_distance": "14", "dateutc": "2026-08-25 10:00:00"}
        p1 = parse_ecowitt_payload(raw_p1)
        self.assertEqual(p1["lightning"]["count_total"], 8)
        self.assertEqual(p1["lightning"]["distance_km"], 14.0)

        raw_p2 = {"PASSKEY": "MOCK", "lightning_num": "12", "lightning_distance": "6", "dateutc": "2026-08-25 10:00:00"}
        p2 = parse_ecowitt_payload(raw_p2)
        self.assertEqual(p2["lightning"]["count_total"], 12)

        # 5. Test quiet hours bypass for manual test alerts
        with patch.object(settings, "is_in_quiet_hours", return_value=True), \
             patch.object(notifier, "_send_web_push") as mock_wp:
            # Ordinary test alert without force should be silenced
            NotificationService.send_alert(
                notifier,
                alert_type="record",
                title="Test Silenced",
                message="Msg",
                priority="normal",
                force=False
            )
            mock_wp.assert_not_called()

            # Test alert with force=True should bypass quiet hours
            NotificationService.send_alert(
                notifier,
                alert_type="record",
                title="Test Forced",
                message="Msg",
                priority="high",
                force=True
            )
            mock_wp.assert_called_once()

    def test_centralized_helpers_and_devices_catalog(self):
        from backend.helpers import (
            safe_float, safe_int, f_to_c, c_to_f, inch_to_mm, mm_to_inch,
            mph_to_kmh, kmh_to_mph, inhg_to_hpa, hpa_to_inhg, wm2_to_lux, lux_to_wm2,
            get_month_name, get_weekday_name, to_local_datetime_str, ITALIAN_MONTHS, ITALIAN_WEEKDAYS
        )
        from backend.devices_catalog import build_devices_catalog
        from backend.homeassistant.parsers.appliances import WASHER_STATE_MAP, DISHWASHER_STATE_MAP

        # 1. Conversions & Safe Parsing
        self.assertEqual(safe_float("12.5"), 12.5)
        self.assertEqual(safe_float(None, 0.0), 0.0)
        self.assertEqual(safe_float("", 5.5), 5.5)
        self.assertEqual(safe_float("bad", 9.9), 9.9)

        self.assertEqual(safe_int("42"), 42)
        self.assertEqual(safe_int(None, 0), 0)
        self.assertEqual(safe_int("", 7), 7)
        self.assertEqual(safe_int("bad", -1), -1)

        self.assertEqual(f_to_c(32.0), 0.0)
        self.assertEqual(c_to_f(0.0), 32.0)
        self.assertEqual(inch_to_mm(1.0), 25.4)
        self.assertEqual(mm_to_inch(25.4), 1.0)
        self.assertEqual(mph_to_kmh(10.0), 16.1)
        self.assertEqual(kmh_to_mph(16.0934), 10.0)
        self.assertEqual(inhg_to_hpa(29.92), 1013.2)
        self.assertEqual(hpa_to_inhg(1013.2), 29.92)
        self.assertEqual(wm2_to_lux(10.0), 1267.0)
        self.assertEqual(lux_to_wm2(1267.0), 10.0)

        # 2. Date Localization
        self.assertEqual(get_month_name(1), "Gennaio")
        self.assertEqual(get_month_name(8), "Agosto")
        self.assertEqual(get_weekday_name(0), "Lunedì")
        self.assertEqual(get_weekday_name(6), "Domenica")
        self.assertIn("2026-07-15", to_local_datetime_str("2026-07-15T12:00:00Z"))

        # 3. Appliance State Maps
        self.assertIn("weightSensing", WASHER_STATE_MAP)
        self.assertIn("delay_wash", WASHER_STATE_MAP)
        self.assertIn("delayStart", DISHWASHER_STATE_MAP)
        self.assertIn("pre_wash", DISHWASHER_STATE_MAP)

        # 4. Devices Catalog Aggregator
        catalog = build_devices_catalog()
        self.assertIn("devices", catalog)
        self.assertIn("active_schedules", catalog)
        self.assertIn("stats", catalog)
        self.assertIsInstance(catalog["devices"], list)
        self.assertGreaterEqual(len(catalog["devices"]), 1)

    def test_health_sync_and_steps_metadata(self):
        """Testa la presenza dei metadati di aggiornamento passi e del trigger sensori mobile."""
        import asyncio
        from backend.homeassistant.parsers.health import parse_health_data
        from backend.homeassistant_service import homeassistant_service

        mock_entities = {
            "sensor.samsung_s26_daily_steps": {
                "entity_id": "sensor.samsung_s26_daily_steps",
                "state": "8450",
                "last_updated": "2026-09-05T18:30:00Z",
                "attributes": {
                    "sources": ["com.sec.android.app.shealth"],
                    "unit_of_measurement": "steps",
                    "friendly_name": "Samsung S26 Daily Steps"
                }
            }
        }
        res = parse_health_data(mock_entities)
        self.assertTrue(res["is_available"])
        self.assertEqual(res["steps"]["daily"], 8450)
        self.assertEqual(res["steps"]["source_entity"], "sensor.samsung_s26_daily_steps")
        self.assertIn("com.sec.android.app.shealth", res["steps"]["sources"])
        self.assertIsNotNone(res["steps"]["last_updated_formatted"])

        # Verifica che il metodo request_mobile_sensor_update esista e sia invocabile
        self.assertTrue(hasattr(homeassistant_service, "request_mobile_sensor_update"))

    def test_temp_change_and_solar_filter(self):
        """Testa la soglia di sbalzo termico (5.5°C) e il filtro intelligente ciclo solare (alba/tramonto)."""
        import time
        from datetime import datetime, timedelta, timezone
        from backend.database import get_temp_1h_change, get_connection
        from backend.alert_engine import AlertEngine
        from unittest.mock import patch

        now_utc = datetime.now(timezone.utc)
        t_1h_ago = (now_utc - timedelta(minutes=60)).isoformat()

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM weather_records")
        cursor.execute("""
            INSERT INTO weather_records (timestamp, temp_c, humidity, pressure_rel_hpa, wind_speed_kmh, wind_gust_kmh, daily_rain_mm, rain_rate_mm_hr, solar_radiation)
            VALUES (?, ?, 50, 1013.2, 5.0, 8.0, 0.0, 0.0, 0.0)
        """, (t_1h_ago, 20.0))
        conn.commit()
        conn.close()

        # 1. Variazione di +4.5°C (non deve scattare con soglia a 5.5°C)
        diff, is_plunge, is_spike = get_temp_1h_change(24.5)
        self.assertEqual(diff, 4.5)
        self.assertFalse(is_spike)
        self.assertFalse(is_plunge)

        # 2. Variazione di +5.8°C (supera la soglia 5.5°C)
        diff, is_plunge, is_spike = get_temp_1h_change(25.8)
        self.assertEqual(diff, 5.8)
        self.assertTrue(is_spike)

        # 3. Test AlertEngine: impennata all'alba con sole viene filtrata (fisiologica)
        engine = AlertEngine()
        sent_alerts = []
        with patch("backend.alert_engine.notifier.send_alert", side_effect=lambda **kw: sent_alerts.append(kw)), \
             patch("backend.config.settings.now_local", return_value=datetime(2026, 9, 8, 7, 30, tzinfo=timezone.utc)), \
             patch("backend.analytics.calc_sun_ephemeris", return_value={"sunrise": "07:00", "sunset": "19:30"}):
            
            # Dati con sole mattutino e +5.8°C
            engine._check_anomalies({
                "temp_c": 25.8,
                "solar_radiation": 250.0,
                "rain_rate_mm_hr": 0.0,
                "wind_gust_kmh": 10.0
            }, now=time.time())
            
            # Deve essere filtrato: nessun allarme inviato
            self.assertEqual(len(sent_alerts), 0)

        # 4. Test AlertEngine: crollo al tramonto senza pioggia/vento viene filtrato
        with patch("backend.alert_engine.notifier.send_alert", side_effect=lambda **kw: sent_alerts.append(kw)), \
             patch("backend.database.get_temp_1h_change", return_value=(-5.8, True, False)), \
             patch("backend.config.settings.now_local", return_value=datetime(2026, 9, 8, 19, 45, tzinfo=timezone.utc)), \
             patch("backend.analytics.calc_sun_ephemeris", return_value={"sunrise": "07:00", "sunset": "19:30"}):
            
            engine.last_temp_plunge_alert = 0.0
            engine._check_anomalies({
                "temp_c": 14.2,
                "solar_radiation": 5.0,
                "rain_rate_mm_hr": 0.0,
                "wind_gust_kmh": 12.0
            }, now=time.time())
            
            # Deve essere filtrato
            self.assertEqual(len(sent_alerts), 0)

        # 5. Test AlertEngine: crollo violento con pioggia / nubifragio (NON deve essere filtrato)
        with patch("backend.alert_engine.notifier.send_alert", side_effect=lambda **kw: sent_alerts.append(kw)), \
             patch("backend.database.get_temp_1h_change", return_value=(-6.0, True, False)), \
             patch("backend.config.settings.now_local", return_value=datetime(2026, 9, 8, 19, 45, tzinfo=timezone.utc)), \
             patch("backend.analytics.calc_sun_ephemeris", return_value={"sunrise": "07:00", "sunset": "19:30"}):
            
            engine.last_temp_plunge_alert = 0.0
            engine._check_anomalies({
                "temp_c": 14.0,
                "solar_radiation": 0.0,
                "rain_rate_mm_hr": 15.0, # Pioggia attiva!
                "wind_gust_kmh": 42.0   # Raffiche!
            }, now=time.time())
            
            # L'allarme per vero fronte meteo deve essere inviato
            anomaly_alerts = [a for a in sent_alerts if a.get("alert_type") == "anomaly"]
            self.assertEqual(len(anomaly_alerts), 1)

    def test_lightning_sensor_and_trend_intelligence(self):
        """Testa l'elaborazione del sensore WH57: formattazione data/ora italiana, trend avvicinamento/allontanamento e nowcasting."""
        from datetime import datetime, timezone, timedelta
        from backend.helpers import format_lightning_time_italian
        from backend.analytics import analyze_lightning_activity, calc_current_weather_condition, generate_now_highlights
        from backend.database import save_reading, get_recent_lightning_events, get_lightning_stats
        from backend.forecast_service import forecast_service

        # 1. Test formattazione orario italiano
        self.assertEqual(format_lightning_time_italian(None), "Nessuna recente")
        self.assertEqual(format_lightning_time_italian(""), "Nessuna recente")
        self.assertEqual(format_lightning_time_italian("null"), "Nessuna recente")

        now_utc = datetime.now(timezone.utc)
        fmt_now = format_lightning_time_italian(now_utc.isoformat())
        self.assertIn("Oggi alle", fmt_now)
        self.assertIn("min fa", fmt_now)

        yesterday_utc = now_utc - timedelta(days=1)
        fmt_yesterday = format_lightning_time_italian(yesterday_utc.isoformat())
        self.assertIn("Ieri alle", fmt_yesterday)

        past_date = datetime(2026, 8, 10, 15, 30, tzinfo=timezone.utc)
        fmt_past = format_lightning_time_italian(past_date.isoformat())
        self.assertIn("10 Ago alle", fmt_past)

        # 2. Test calcolo trend (Avvicinamento)
        events_approaching = [
            {"distance_km": 11.0, "strike_time": now_utc.isoformat()},
            {"distance_km": 20.0, "strike_time": (now_utc - timedelta(minutes=10)).isoformat()}
        ]
        res_appr = analyze_lightning_activity(
            latest_reading={"lightning_distance_km": 11.0, "lightning_last_time": now_utc.isoformat()},
            recent_events=events_approaching
        )
        self.assertEqual(res_appr["trend"], "approaching")
        self.assertIn("In avvicinamento", res_appr["trend_label"])
        self.assertEqual(res_appr["trend_badge"], "badge-danger")
        self.assertEqual(res_appr["trend_arrow"], "↘️")
        self.assertTrue(res_appr["is_storm_active"])

        # 3. Test calcolo trend (Allontanamento)
        events_moving_away = [
            {"distance_km": 22.0, "strike_time": now_utc.isoformat()},
            {"distance_km": 10.0, "strike_time": (now_utc - timedelta(minutes=15)).isoformat()}
        ]
        res_away = analyze_lightning_activity(
            latest_reading={"lightning_distance_km": 22.0, "lightning_last_time": now_utc.isoformat()},
            recent_events=events_moving_away
        )
        self.assertEqual(res_away["trend"], "moving_away")
        self.assertIn("In allontanamento", res_away["trend_label"])
        self.assertEqual(res_away["trend_badge"], "badge-info")
        self.assertEqual(res_away["trend_arrow"], "↗️")

        # 4. Test Livello di Rischio Critico (<6 km)
        res_crit = analyze_lightning_activity(
            latest_reading={"lightning_distance_km": 4.5, "lightning_last_time": now_utc.isoformat()},
            recent_events=[{"distance_km": 4.5, "strike_time": now_utc.isoformat()}]
        )
        self.assertEqual(res_crit["threat_level"], "critical")
        self.assertEqual(res_crit["threat_label"], "PERICOLO IMMINENTE")

        # 5. Test Integrazione Nowcasting Pioggia
        nowcast = forecast_service.build_rain_nowcasting_summary(
            current_reading={"rain_rate_mm_hr": 0.0},
            lightning_info=res_appr
        )
        self.assertIn("Cella temporalesca", nowcast["headline"])
        self.assertEqual(nowcast["icon"], "⛈️")
        self.assertGreaterEqual(nowcast["prob_next_6h"], 80)

        # 6. Test Highlights "Cosa devo sapere ora" con allerta fulmini
        ctx_test = {"comfort": {}, "lightning": res_appr}
        highlights = generate_now_highlights(
            latest={"temp_c": 25.0},
            analytics_ctx=ctx_test
        )
        self.assertEqual(highlights[0]["category"], "lightning_alert")
        self.assertIn("Temporale", highlights[0]["title"])
        self.assertIn("In avvicinamento", highlights[0]["title"])

        # 7. Test persistenza su DB: save_reading registra in lightning_events
        strike_ts = (now_utc - timedelta(minutes=2)).isoformat()
        save_reading({
            "temp_c": 22.0,
            "humidity": 70.0,
            "lightning_distance_km": 8.5,
            "lightning_count": 12,
            "lightning_last_time": strike_ts,
            "lightning": {
                "count_total": 12,
                "distance_km": 8.5,
                "last_strike_epoch": int(now_utc.timestamp()),
                "last_strike_time": strike_ts
            }
        })
        rec_events = get_recent_lightning_events(limit=5)
        self.assertTrue(len(rec_events) > 0)
        first_ev = rec_events[0]
        self.assertEqual(first_ev["distance_km"], 8.5)

        stats = get_lightning_stats()
        self.assertIsNotNone(stats["closest_km_today"])
        self.assertLessEqual(stats["closest_km_today"], 8.5)

class TestHourlyForecast(unittest.TestCase):
    """Previsione oraria: finestra relativa all'ora corrente, multi-modello, stazione."""

    def _raw(self, start_dt, hours=60, icon_rain=0.0, ecmwf_rain=0.0, icon_prob=0, ecmwf_prob=0):
        times = [(start_dt + timedelta(hours=k)).strftime("%Y-%m-%dT%H:%M") for k in range(hours)]
        hourly = {"time": times}
        for m, rain, prob in (("icon_seamless", icon_rain, icon_prob), ("ecmwf_ifs025", ecmwf_rain, ecmwf_prob)):
            hourly[f"temperature_2m_{m}"] = [15.0] * hours
            hourly[f"precipitation_{m}"] = [rain] * hours
            hourly[f"precipitation_probability_{m}"] = [prob] * hours
            hourly[f"weathercode_{m}"] = [63 if rain >= 0.2 else 3] * hours
            hourly[f"is_day_{m}"] = [1] * hours
        hourly["precipitation_ecmwf_ifs025"][2] = None  # valore nullo: l'ora non deve sparire
        return {"hourly": hourly, "daily": {"time": []}}

    def setUp(self):
        from backend.forecast_service import ForecastService
        self.fs = ForecastService.__new__(ForecastService)
        self.fs._last_success_time = time.time()
        self.now = settings.now_local().replace(tzinfo=None)

    def test_window_starts_at_current_hour_even_with_old_payload(self):
        old_start = self.now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=10)
        res = self.fs._process_open_meteo_payload(self._raw(old_start))
        first = datetime.strptime(res["hourly_next_36h"][0]["iso_time"], "%Y-%m-%dT%H:%M")
        self.assertEqual(first, self.now.replace(minute=0, second=0, microsecond=0))

    def test_three_models_use_median_so_one_wet_model_is_not_enough(self):
        from backend.forecast_service import ForecastService
        models = ["a", "b", "c"]
        section = {"time": ["t0", "t1"],
                   "precipitation_a": [0.0, 2.0], "precipitation_b": [0.0, 3.0], "precipitation_c": [6.0, 0.0],
                   "precipitation_probability_a": [5, 80], "precipitation_probability_b": [10, 90], "precipitation_probability_c": [95, 20],
                   "weathercode_a": [3, 61], "weathercode_b": [2, 63], "weathercode_c": [65, 3],
                   "temperature_2m_a": [10.0, 10.0], "temperature_2m_b": [11.0, 11.0], "temperature_2m_c": [15.0, None]}
        m = ForecastService._merge_models(section, ["precipitation", "precipitation_probability", "weathercode", "temperature_2m"],
                                          models, "precipitation", ["precipitation_probability"])
        self.assertEqual(m["precipitation"], [0.0, 2.0])          # un solo modello piovoso non basta
        self.assertEqual(m["precipitation_probability"], [10, 80])
        self.assertEqual(m["weathercode"], [3, 61])               # codice del modello "mediano"
        self.assertEqual(m["temperature_2m"], [12.0, 10.5])       # media dei disponibili
        self.assertEqual(m["precipitation_max"], [6.0, 3.0])

    def test_temperature_calibration_shifts_hourly_and_daily(self):
        start = (self.now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        raw = self._raw(start, hours=24)
        day = start.strftime("%Y-%m-%d")
        raw["daily"] = {"time": [day], "temperature_2m_max_icon_seamless": [15.4], "temperature_2m_max_ecmwf_ifs025": [15.2],
                        "temperature_2m_min_icon_seamless": [14.8], "temperature_2m_min_ecmwf_ifs025": [14.6]}
        # Modelli più freddi della stazione: ICON di 1 °C sempre, ECMWF di 3 °C alle 13
        bias = {"icon_seamless": {h: -1.0 for h in range(24)}, "ecmwf_ifs025": {13: -3.0}}
        with patch("backend.forecast_calibration.forecast_calibration.get_bias", return_value=bias):
            res = self.fs._process_open_meteo_payload(raw)
        self.assertTrue(res["temp_calibrated"])
        by_hour = {h["hour_label"]: h["temp_c"] for h in res["hourly_all"]}
        self.assertEqual(by_hour["10:00"], 15.5)                  # (16 + 15) / 2
        self.assertEqual(by_hour["13:00"], 17.0)                  # (16 + 18) / 2
        d = res["daily"][0]
        self.assertEqual(d["temp_max"], 17.3)                     # 15.3 dei modelli + 2.0 di spostamento
        self.assertEqual(d["temp_min"], 14.7)                     # la minima non viene spostata
        with patch("backend.forecast_calibration.forecast_calibration.get_bias", return_value={}):
            self.assertFalse(self.fs._process_open_meteo_payload(raw)["temp_calibrated"])

    def test_hourly_bias_needs_enough_samples_and_is_clamped(self):
        from backend.forecast_calibration import compute_hourly_bias, MIN_SAMPLES_PER_HOUR
        tz = settings.get_tz()
        times, model, station = [], [], {}
        for d in range(MIN_SAMPLES_PER_HOUR):
            for hour, delta in ((6, -1.5), (12, -9.0)):
                t = datetime(2026, 11, 1 + d, hour, tzinfo=timezone.utc)
                times.append(t.strftime("%Y-%m-%dT%H:%M")); model.append(10.0); station[t] = 10.0 - delta
        t = datetime(2026, 11, 1, 20, tzinfo=timezone.utc)      # una sola misura: ora non corretta
        times.append(t.strftime("%Y-%m-%dT%H:%M")); model.append(10.0); station[t] = 12.0
        bias = compute_hourly_bias(times, model, station, tz)
        self.assertEqual(bias[datetime(2026, 11, 1, 6, tzinfo=timezone.utc).astimezone(tz).hour], -1.5)
        self.assertEqual(bias[datetime(2026, 11, 1, 12, tzinfo=timezone.utc).astimezone(tz).hour], -4.0)
        self.assertEqual(len(bias), 2)

    def test_two_models_rain_and_probability_are_averaged(self):
        start = self.now.replace(minute=0, second=0, microsecond=0)
        with patch("backend.forecast_calibration.forecast_calibration.get_bias", return_value={}):
            res = self.fs._process_open_meteo_payload(self._raw(start, icon_rain=0.0, ecmwf_rain=1.8, icon_prob=5, ecmwf_prob=90))
        h = res["hourly_next_36h"][1]
        self.assertEqual(h["rain_prob_pct"], 47)
        self.assertEqual(h["rain_mm"], 0.9)
        self.assertEqual(h["rain_mm_max"], 1.8)
        self.assertTrue(h["models_disagree"])
        self.assertEqual(h["weather_code"], 63)
        self.assertGreater(res["rain_24h_sum"], 10.0)
        self.assertEqual(len(res["hourly_next_36h"]), 49)

    def test_station_rain_overrides_model(self):
        start = self.now.replace(minute=0, second=0, microsecond=0)
        res = self.fs._process_open_meteo_payload(self._raw(start))
        reading = {"rain_rate_mm_hr": 6.0, "timestamp": datetime.now(timezone.utc).isoformat()}
        res = self.fs.apply_station_observation(res, reading)
        self.assertEqual(res["hourly_next_36h"][0]["rain_prob_pct"], 100)
        self.assertTrue(res["hourly_next_36h"][0]["observed_rain"])
        stale = {"rain_rate_mm_hr": 6.0, "timestamp": "2020-01-01T00:00:00+00:00"}
        res2 = self.fs._process_open_meteo_payload(self._raw(start))
        self.assertEqual(self.fs.apply_station_observation(res2, stale)["hourly_next_36h"][0]["rain_prob_pct"], 0)

    def test_station_refines_now_and_temperature(self):
        start = self.now.replace(minute=0, second=0, microsecond=0)
        res = self.fs._process_open_meteo_payload(self._raw(start, icon_rain=1.0, ecmwf_rain=1.0, icon_prob=90, ecmwf_prob=90))
        reading = {"rain_rate_mm_hr": 0.0, "temp_c": 18.0, "humidity": 70,
                   "timestamp": datetime.now(timezone.utc).isoformat()}
        res = self.fs.apply_station_observation(res, reading)
        hours = res["hourly_next_36h"]
        # "Ora": misurato (asciutto, 18°C) anche se il modello dice pioggia
        self.assertTrue(hours[0]["observed_dry"])
        self.assertEqual(hours[0]["rain_prob_pct"], 0)
        self.assertEqual(hours[0]["temp_c"], 18.0)
        # Ore successive: restano previsione, temperatura corretta con scarto che si attenua
        self.assertEqual(hours[1]["rain_prob_pct"], 90)
        self.assertEqual(res["temp_bias_c"], 3.0)
        self.assertGreater(hours[1]["temp_c"], 17.0)
        self.assertLess(hours[24]["temp_c"], 15.2)
        self.assertGreater(hours[1]["temp_c"], hours[6]["temp_c"])

    def test_sky_tracks_sun_and_moon(self):
        from zoneinfo import ZoneInfo
        from backend.analytics import calc_sky_tracks, calc_sun_ephemeris
        tz = ZoneInfo("Europe/Rome")
        lat, lon = 39.623928, 16.504933
        # 24/11/2026 luna piena: sorge circa al tramonto del sole
        dt = datetime(2026, 11, 24, 12, 0, tzinfo=tz)
        t = calc_sky_tracks(lat, lon, current_dt=dt)
        sunset = calc_sun_ephemeris(lat, lon, current_dt=dt)["sunset"]
        to_min = lambda hhmm: int(hhmm[:2]) * 60 + int(hhmm[3:])
        self.assertLess(abs(to_min(t["moonrise"]) - to_min(sunset)), 60)
        # Culmine del sole a metà novembre: 90 - lat - 18.6° ~ 31.8°
        t2 = calc_sky_tracks(lat, lon, current_dt=datetime(2026, 11, 15, 12, 0, tzinfo=tz))
        self.assertAlmostEqual(t2["sun_max_alt"], 31.8, delta=0.6)
        self.assertTrue(t2["sun_path"].startswith("M"))
        self.assertEqual(t2["grid"][-1]["label"], "45°")

    def test_wind_names_and_rose(self):
        from backend.analytics import wind_name, calc_wind_rose
        self.assertEqual(wind_name(0, 10)["name"], "Tramontana")
        self.assertEqual(wind_name(350, 10)["name"], "Tramontana")
        self.assertEqual(wind_name(135, 10)["name"], "Scirocco")
        self.assertEqual(wind_name(225, 10)["name"], "Libeccio")
        self.assertEqual(wind_name(281, 10)["name"], "Ponente")
        self.assertEqual(wind_name(315, 10)["name"], "Maestrale")
        self.assertTrue(wind_name(200, 0.3)["calm"])
        now = datetime.now(timezone.utc)
        samples = [
            {"timestamp": (now - timedelta(minutes=k)).isoformat(), "wind_dir_deg": 225, "wind_speed_kmh": 20, "wind_gust_kmh": 35}
            for k in range(0, 30, 5)
        ] + [{"timestamp": now.isoformat(), "wind_dir_deg": 90, "wind_speed_kmh": 0.2, "wind_gust_kmh": 1}]
        rose = calc_wind_rose(samples, now_utc=now)
        self.assertEqual(rose["dominant"]["name"], "Libeccio")
        self.assertEqual(rose["sectors"][10]["rel"], 1.0)
        self.assertAlmostEqual(rose["calm_pct"], 14.3, delta=0.1)
        self.assertEqual(len(rose["trail"]), 6)

    def test_marine_service(self):
        from backend.marine_service import MarineService, douglas_state, sea_advice
        self.assertEqual(douglas_state(0.05)["label"], "Quasi calmo")
        self.assertEqual(douglas_state(0.34)["label"], "Poco mosso")
        self.assertEqual(douglas_state(1.0)["label"], "Mosso")
        self.assertEqual(douglas_state(2.0)["label"], "Molto mosso")
        self.assertEqual(douglas_state(3.0)["label"], "Agitato")
        self.assertEqual(sea_advice(1.5, 10, 15, 20)["boat_level"], "no")
        self.assertEqual(sea_advice(0.2, 5, 8, 22)["swim_level"], "ok")
        self.assertEqual(sea_advice(0.2, 5, 8, 15)["swim_level"], "freddo")

        now = settings.now_local().replace(tzinfo=None, minute=0, second=0, microsecond=0)
        times = [(now + timedelta(hours=k)).strftime("%Y-%m-%dT%H:%M") for k in range(80)]
        n = len(times)
        raw = {"latitude": 39.65, "longitude": 16.6, "hourly": {
            "time": times,
            # EWAM fino a 60 h, poi solo il modello di riserva
            "wave_height_ewam": [0.3] * 10 + [1.4] * 50 + [None] * (n - 60),
            "wave_height_marine_best_match": [0.9] * n,
            "wave_direction_ewam": [135] * 60 + [None] * (n - 60),
            "wave_direction_marine_best_match": [270] * n,
            "wave_period_ewam": [4.0] * n,
            "swell_wave_height_ewam": [0.1] * n,
            "swell_wave_direction_ewam": [180] * n,
            "sea_surface_temperature_ewam": [None] * n,
            "sea_surface_temperature_marine_best_match": [20.4] * n,
        }}
        ms = MarineService.__new__(MarineService)
        ms._last_success = time.time()
        out = ms.process(raw, {"wind_speed_kmh": 5, "wind_gust_kmh": 9, "wind_dir_deg": 330}, now_dt=now)
        self.assertEqual(out["current"]["wave_m"], 0.3)
        self.assertEqual(out["current"]["wave_from"], "Scirocco")
        self.assertEqual(out["current"]["sst_c"], 20.4)
        self.assertEqual(out["peak"]["wave_m"], 1.4)
        self.assertEqual(out["hourly"][65]["wave_m"], 0.9)      # oltre EWAM: riserva
        self.assertEqual(len(out["hourly"]), 73)
        self.assertEqual(out["station_wind"]["name"], "Maestrale")
        self.assertTrue(out["spark_line"].startswith("M0"))

    def test_tv_media_players(self):
        from backend.homeassistant.media import is_cast_duplicate, display_name, tv_fields, find_wake_button, supports_turn_on
        webos = {"state": "playing", "attributes": {"friendly_name": "TV", "device_class": "tv", "source": "Netflix",
                                                     "source_list": ["Netflix", "YouTube"], "volume_level": 0.14,
                                                     "is_volume_muted": False, "supported_features": 24381}}
        cast = {"state": "off", "attributes": {"friendly_name": "[LG] webOS TV OLED55G64LW", "supported_features": 152461}}
        ents = {"media_player.soggiorno_tv": webos, "media_player.oled55g64lw_x": cast}
        self.assertTrue(is_cast_duplicate("media_player.oled55g64lw_x", cast, ents))
        self.assertFalse(is_cast_duplicate("media_player.soggiorno_tv", webos, ents))
        self.assertFalse(is_cast_duplicate("media_player.oled55g64lw_x", cast, {"media_player.oled55g64lw_x": cast}))
        self.assertEqual(display_name("media_player.soggiorno_tv", "TV"), "Soggiorno TV")
        f = tv_fields("media_player.soggiorno_tv", webos, ents)
        self.assertEqual((f["source"], f["volume_pct"], f["full_control"]), ("Netflix", 14, True))
        self.assertFalse(supports_turn_on(webos))
        self.assertFalse(f["can_turn_on"])
        ents["button.wake_on_lan_d0_cd_bf_c6_55_b1"] = {"state": "unknown", "attributes": {"friendly_name": "Wake on LAN d0:cd:bf:c6:55:b1"}}
        self.assertEqual(find_wake_button(ents), "button.wake_on_lan_d0_cd_bf_c6_55_b1")
        self.assertTrue(tv_fields("media_player.soggiorno_tv", webos, ents)["can_turn_on"])
        ents["button.accendi_tv_wol"] = {"state": "unknown", "attributes": {"friendly_name": "Accendi TV"}}
        self.assertEqual(find_wake_button(ents), "button.accendi_tv_wol")

    def test_eaqi_scale_conversion(self):
        from backend.forecast_service import ForecastService
        self.assertEqual(ForecastService._eaqi_class(27), 2)
        self.assertEqual(ForecastService._eaqi_class(10), 1)
        self.assertEqual(ForecastService._eaqi_class(95), 5)

    def test_day_detail_hours_and_summary(self):
        from unittest.mock import patch
        day0 = self.now.replace(hour=0, minute=0, second=0, microsecond=0)
        raw = self._raw(day0, hours=72, icon_rain=0.0, ecmwf_rain=1.0, icon_prob=10, ecmwf_prob=80)
        raw["daily"] = {"time": [(day0 + timedelta(days=k)).strftime("%Y-%m-%d") for k in range(3)]}
        processed = self.fs._process_open_meteo_payload(raw)
        self.assertEqual(len(processed["hourly_all"]), 72)
        tomorrow = (day0 + timedelta(days=1)).strftime("%Y-%m-%d")
        with patch.object(self.fs, "fetch_open_meteo", return_value=processed):
            d = self.fs.get_day_detail(tomorrow, {})
            today = self.fs.get_day_detail(None, {})
        self.assertEqual(len(d["hours"]), 24)
        self.assertFalse(any(h["past"] for h in d["hours"]))
        self.assertEqual(d["stats"]["rain_total_mm"], 12.0)
        self.assertIn("tra le", d["summary"])
        self.assertEqual(len(d["days"]), 3)
        self.assertEqual(sum(1 for h in today["hours"] if h["is_now"]), 1)

    def test_air_quality_failure_falls_back(self):
        from unittest.mock import patch
        from backend.forecast_service import ForecastService
        fs = ForecastService.__new__(ForecastService)
        fs.cache_ttl = 3600
        fs._cached_aqi = None
        fs._last_aqi_fetch = 0.0
        with patch("backend.forecast_service.requests.get", side_effect=RuntimeError("offline")):
            res = fs.fetch_air_quality(force=True)
        self.assertEqual(res["source"], "Stima Locale")


    def test_night_rules_and_kiosk(self):
        from backend.notifier import wakes_at_night
        self.assertTrue(wakes_at_night("rain", "urgent"))       # nubifragio: sveglia
        self.assertFalse(wakes_at_night("rain", "normal"))      # pioggia intensa: al mattino
        self.assertFalse(wakes_at_night("offline", "urgent"))   # stazione offline: al mattino
        self.assertTrue(wakes_at_night("freeze", "high"))
        from backend.alert_catalog import build_alert_catalog
        keys = [a["key"] for g in build_alert_catalog() for a in g["items"]]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertIn("fridge_door_open", keys)
        from backend.main import app
        from fastapi.testclient import TestClient
        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN} if settings.AUTH_TOKEN else {})
        page = client.get("/kiosk")
        self.assertEqual(page.status_code, 200)
        self.assertNotIn("temp_min.val", page.text)
        self.assertIn('id="kiosk-next-hours"', page.text)
        self.assertIn("style.css?v=", page.text)

    def test_tv_remote_button_endpoint(self):
        from unittest.mock import AsyncMock, patch
        from backend.main import app
        from backend.homeassistant_service import homeassistant_service
        from fastapi.testclient import TestClient
        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN} if settings.AUTH_TOKEN else {})
        url = "/api/homeassistant/tv/button"
        self.assertEqual(client.post(url, json={"entity_id": "media_player.tv", "button": "REBOOT"}).status_code, 400)
        self.assertEqual(client.post(url, json={"entity_id": "switch.presa", "button": "UP"}).status_code, 400)
        with patch.object(homeassistant_service, "call_service", new=AsyncMock(return_value={"success": True})) as m:
            r = client.post(url, json={"entity_id": "media_player.soggiorno_tv", "button": "up"})
            self.assertEqual(r.status_code, 200)
            m.assert_awaited_once_with("webostv", "button", "media_player.soggiorno_tv", {"button": "UP"}, refresh=False)

    def test_climate_normals_and_comparison(self):
        from datetime import date, timedelta, datetime as _dt
        from unittest.mock import patch
        from backend.climate_service import compute_normals, ClimateService, _doy
        # Due anni sintetici: massima 20, minima 10, 1 mm al giorno
        days = [date(2001, 1, 1) + timedelta(days=i) for i in range(730)]
        daily = {"time": [d.isoformat() for d in days], "temperature_2m_max": [20.0] * 730,
                 "temperature_2m_min": [10.0] * 730, "precipitation_sum": [1.0] * 730}
        n = compute_normals(daily)
        self.assertEqual(n["tmax"][_doy(date(2026, 11, 18))], 20.0)
        self.assertEqual(n["rain_month"][11], 30.0)
        self.assertEqual(n["rain_year"], 365.0)
        self.assertEqual(_doy(date(2024, 2, 29)), _doy(date(2024, 2, 28)))
        svc = ClimateService()
        with patch.object(svc, "get_normals", return_value=n):
            c = svc.build_comparison({"temp_max": 21.0, "temp_min": 9.0}, {"temp_max": 23.0, "temp_min": 11.0},
                                     [{"day": "2026-11-01", "max_t": 22.0, "min_t": 12.0},
                                      {"day": "2026-11-18", "max_t": 30.0, "min_t": 0.0}],  # oggi non conta
                                     9.0, 200.0, date(2026, 3, 1), now=_dt(2026, 11, 18, 12, 0))
        self.assertEqual(c["today"]["max"], 23.0)        # prevista più alta della misurata
        self.assertTrue(c["today"]["max_is_forecast"])
        self.assertEqual(c["today"]["diff_max"], 3.0)
        self.assertEqual(c["today"]["diff_min"], -1.0)   # dopo le 9 vale la minima misurata
        self.assertEqual(c["month_temp"], {"diff": 2.0, "days": 1})
        self.assertEqual(c["rain_month"]["normal_to_date"], 18.0)
        self.assertEqual(c["rain_month"]["pct"], 50)
        self.assertNotIn("rain_year", c)                 # dati solo da marzo: totale annuo incompleto
        self.assertIn("+3,0°", c["headline"])

    def test_ensemble_reliability(self):
        from backend.ensemble_service import summarize_day, summarize_payload
        dry = summarize_day([20.0] * 50, [10.0] * 50, [0.0] * 50)
        self.assertEqual((dry["level"], dry["rain_pct"], dry["rain_text"]), ("alta", 0, "Asciutto quasi certo"))
        split = summarize_day([20.0] * 50, [10.0] * 50, [0.0] * 25 + [5.0] * 25)
        self.assertEqual((split["level"], split["rain_pct"]), ("bassa", 50))
        wide = summarize_day([15.0 + i * 0.2 for i in range(50)], [10.0] * 50, [0.0] * 50)
        self.assertEqual(wide["level"], "bassa")         # forbice delle massime oltre 6°
        self.assertIsNone(summarize_day([20.0] * 5, [10.0] * 5, [0.0] * 5))
        raw = {"daily": {"time": ["2026-11-18"],
                         "temperature_2m_max_icon_seamless_eps": [20.0], **{f"temperature_2m_max_member{i:02d}_icon_seamless_eps": [20.0] for i in range(1, 20)},
                         "temperature_2m_min_icon_seamless_eps": [10.0], **{f"temperature_2m_min_member{i:02d}_icon_seamless_eps": [10.0] for i in range(1, 20)},
                         "precipitation_sum_icon_seamless_eps": [3.0], **{f"precipitation_sum_member{i:02d}_icon_seamless_eps": [3.0] for i in range(1, 20)}}}
        days = summarize_payload(raw)
        self.assertEqual(days["2026-11-18"]["members"], 20)
        self.assertEqual(days["2026-11-18"]["rain_text"], "Pioggia quasi certa")

    def test_weather_guide(self):
        from backend.weather_guide import build_weather_guide
        from backend.analytics import WIND_NAMES
        from jinja2 import Environment, FileSystemLoader
        g = build_weather_guide()
        self.assertEqual([w["name"] for w in g["winds"]], [w["name"] for w in WIND_NAMES])
        self.assertTrue(all(w["character"] and w["sea"] and w["origin"] for w in g["winds"]))
        self.assertEqual([b["grade"] for b in g["beaufort"]], list(range(13)))
        self.assertEqual(g["beaufort"][4]["label"], "Vento moderato")
        labels = [s["label"] for s in g["sea"]]
        self.assertEqual(labels[:7], ["Calmo", "Quasi calmo", "Poco mosso", "Mosso", "Molto mosso", "Agitato", "Molto agitato"])
        self.assertLess(labels.index("Molto mosso"), labels.index("Agitato"))
        self.assertEqual(g["sea"][5]["range"], "2,5–4 m")
        env = Environment(loader=FileSystemLoader(os.path.join(os.path.dirname(__file__), "backend", "templates")))
        html = env.get_template("_weather_guide.html").render(weather_guide=g)
        self.assertIn('data-wind="Grecale"', html)
        self.assertIn('data-sea-grade="5"', html)
        self.assertIn("agitato è peggio di molto mosso", html)

    def test_light_colour_service_validation(self):
        from unittest.mock import AsyncMock, patch
        from backend.main import app
        from backend.homeassistant_service import homeassistant_service
        from fastapi.testclient import TestClient
        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN} if settings.AUTH_TOKEN else {})
        url = "/api/homeassistant/service"
        body = lambda data, domain="light", eid="light.floor_lamp": {"domain": domain, "service": "turn_on", "entity_id": eid, "data": data}
        for bad in ({"hs_color": [400, 50]}, {"hs_color": [10]}, {"hs_color": "rosso"}, {"white": 999}, {"white": "si"},
                    {"color_temp_kelvin": 50}, {"rgb_color": [255, 0, 0]}):
            self.assertIn(client.post(url, json=body(bad)).status_code, (400,), bad)
        self.assertEqual(client.post(url, json=body({"hs_color": [10, 50]}, "switch", "switch.presa")).status_code, 400)
        with patch.object(homeassistant_service, "call_service", new=AsyncMock(return_value={"success": True})) as m:
            for good in ({"hs_color": [230, 100]}, {"white": 255}, {"white": True}, {"color_temp_kelvin": 3000}, {"brightness": 128}):
                self.assertEqual(client.post(url, json=body(good)).status_code, 200, good)
            m.assert_any_await("light", "turn_on", "light.floor_lamp", {"hs_color": [230, 100]})

    def test_remote_page_and_app_name(self):
        import json as _json
        from backend.main import app
        from fastapi.testclient import TestClient
        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN} if settings.AUTH_TOKEN else {})
        page = client.get("/telecomando")
        self.assertEqual(page.status_code, 200)
        self.assertIn('id="remote-root"', page.text)
        self.assertIn("/static/js/tv-remote.js", page.text)
        self.assertIn("<title>Telecomando • Domus</title>", page.text)
        # Il codice del telecomando sta in un file condiviso, non più dentro la pagina Casa
        casa = client.get("/devices").text
        self.assertIn("/static/js/tv-remote.js", casa)
        self.assertNotIn("function renderTvRemote", casa)
        js = client.get("/static/js/tv-remote.js").text
        for fn in ("function renderTvDetail", "function renderTvRemote", "function tvKey", "function tvPower", "function tvService"):
            self.assertIn(fn, js)
        manifest = _json.loads(client.get("/manifest.json").text)
        self.assertEqual(manifest["name"], "Domus")
        self.assertEqual(manifest["shortcuts"][0]["url"], "/telecomando")

    def test_device_favorites_and_casa_page(self):
        from backend.main import app
        from fastapi.testclient import TestClient
        client = TestClient(app, cookies={settings.AUTH_COOKIE_NAME: settings.AUTH_TOKEN} if settings.AUTH_TOKEN else {})
        self.assertEqual(client.post("/api/devices/favorites", json={}).status_code, 400)
        r = client.post("/api/devices/favorites", json={"device_id": "hass_media_player.soggiorno_tv", "favorite": True})
        self.assertEqual(r.json()["favorites"], ["hass_media_player.soggiorno_tv"])
        client.post("/api/devices/favorites", json={"device_id": "tuya_presa1", "favorite": True})
        client.post("/api/devices/favorites", json={"device_id": "tuya_presa1", "favorite": True})  # idempotente
        self.assertEqual(client.get("/api/devices/favorites").json()["favorites"],
                         ["hass_media_player.soggiorno_tv", "tuya_presa1"])
        r = client.post("/api/devices/favorites", json={"device_id": "hass_media_player.soggiorno_tv", "favorite": False})
        self.assertEqual(r.json()["favorites"], ["tuya_presa1"])
        page = client.get("/devices")
        self.assertEqual(page.status_code, 200)
        self.assertIn('id="devices-search-input"', page.text)
        self.assertIn('data-filter="favorites"', page.text)
        self.assertNotIn("Centrale di controllo domotica", page.text)
        self.assertIn('let deviceFavorites = ["tuya_presa1"]', page.text)
        client.post("/api/devices/favorites", json={"device_id": "tuya_presa1", "favorite": False})


    def test_fridge_door_stale_open(self):
        from backend.homeassistant.parsers.appliances import fridge_door_state, parse_fridge_data
        now = datetime(2026, 11, 15, 18, 40, tzinfo=timezone.utc)
        fresh = {"state": "on", "last_changed": "2026-11-15T18:35:00+00:00"}
        stale = {"state": "on", "last_changed": "2026-11-15T17:46:52.864527+00:00"}
        self.assertEqual(fridge_door_state(fresh, now)["state"], "open")
        st = fridge_door_state(stale, now)
        self.assertEqual(st["state"], "unknown")
        self.assertIn("18:46", st["note"])          # ora locale (Europe/Rome)
        self.assertEqual(fridge_door_state({"state": "off"}, now)["state"], "closed")
        self.assertEqual(fridge_door_state({"state": "unavailable"}, now)["state"], "unknown")
        fr = parse_fridge_data({"binary_sensor.frigorifero_porta": dict(stale, attributes={})})
        self.assertFalse(fr["door_open"])
        self.assertIn("non confermata", fr["status_text"])


if __name__ == "__main__":
    unittest.main()


def test_alert_labels_are_readable():
    from backend.alert_labels import alert_icon, alert_label
    assert alert_label("climate_comfort_warning") == "Comfort in casa"
    assert alert_label("tipo_nuovo_sconosciuto") == "Tipo nuovo sconosciuto"
    assert alert_label(None) == "Notifica"
    assert alert_icon("rain_start") == "🌧️"
    assert alert_icon("tipo_nuovo_sconosciuto") == "🔔"


def test_alert_days_grouping():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from backend.alert_labels import alert_category, build_alert_days, clean_alert_title
    tz = ZoneInfo("Europe/Rome")
    now = datetime(2026, 11, 19, 22, 0, tzinfo=tz)
    alerts = [
        {"id": 5, "timestamp": "2026-11-19T20:31:00+00:00", "alert_type": "wind_spike", "title": "💨 Raffica!", "message": "46 km/h", "is_read": 0},
        {"id": 4, "timestamp": "2026-11-19T16:35:00+00:00", "alert_type": "wind_spike", "title": "💨 Raffica!", "message": "56 km/h", "is_read": 1},
        {"id": 3, "timestamp": "2026-11-19T10:00:00+00:00", "alert_type": "irrigation_skip_wind", "title": "Irrigazione rinviata", "message": "", "is_read": 1},
        # 23:30 UTC del 17 = 00:30 locali del 18: deve finire in "Ieri"
        {"id": 2, "timestamp": "2026-11-17T23:30:00+00:00", "alert_type": "rain_start", "title": "🌧️ Piove", "message": "", "is_read": 1},
        {"id": 1, "timestamp": "2026-11-10T08:00:00+00:00", "alert_type": "offline", "title": "Offline", "message": "", "is_read": 1},
    ]
    days = build_alert_days(alerts, tz, now=now)
    assert [d["name"] for d in days] == ["Oggi", "Ieri", "Martedì"]
    today = days[0]
    assert today["count"] == 3 and today["unread"] == 1
    wind = today["entries"][0]
    assert wind["type"] == "wind_spike" and wind["count"] == 2 and wind["ids"] == [5, 4]
    assert wind["latest"]["time"] == "21:31" and wind["latest"]["title"] == "Raffica!"
    assert days[1]["entries"][0]["latest"]["time"] == "00:30"
    assert days[2]["date_label"] == "10 novembre"
    # senza notifiche oggi, "Oggi" compare comunque (vuoto)
    empty = build_alert_days(alerts[3:], tz, now=now)
    assert empty[0]["name"] == "Oggi" and empty[0]["entries"] == []
    assert alert_category("irrigation_skip_wind") == "giardino" and alert_category("rain") == "meteo"
    assert clean_alert_title("🏆 Record!") == "Record!"


def test_radar_lightning_tab_is_not_nested_in_rain_tab():
    import re
    s = open("backend/templates/radar.html", encoding="utf-8").read()
    seg = s[s.index('id="radar-view-rain"'):s.index('id="radar-view-lightning"')]
    # la scheda Pioggia si chiude prima che inizi quella Fulmini
    assert len(re.findall(r"<div\b", seg)) == len(re.findall(r"</div>", seg))
    assert 'id="lightning-map-iframe" src=' not in s
    assert "iframe.getAttribute('src')" in s


def test_records_view_summary():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from backend.records_view import build_records_view, format_direction
    tz = ZoneInfo("Europe/Rome")
    now = datetime(2026, 11, 22, 10, 0, tzinfo=tz)
    records = [
        {"record_key": "temp_max", "category": "temperature", "title": "Temperatura Massima", "value": 45.3, "unit": "°C", "timestamp": "2026-08-29T12:23:20+00:00", "details": {}},
        {"record_key": "wind_gust_max", "category": "wind", "title": "Raffica", "value": 108.0, "unit": "km/h", "timestamp": "2026-11-19T12:59:52+00:00", "details": {"dir": "280° (W)"}},
        {"record_key": "rain_daily_max", "category": "rain", "title": "Pioggia", "value": 93.2, "unit": "mm", "timestamp": "2026-03-17T23:59:54+00:00", "details": {"date": "2026-03-17"}},
        {"record_key": "solar_max", "category": "solar", "title": "Sole", "value": 1064.0, "unit": "W/m²", "timestamp": "2023-05-04T10:59:44+00:00", "details": {}},
        {"record_key": "lightning_closest", "category": "lightning", "title": "Fulmine", "value": None, "unit": "km", "timestamp": None, "details": {}},
    ]
    history = [{"record_key": "wind_gust_max", "title": "Raffica", "new_value": 108.0, "unit": "km/h", "timestamp": "2026-11-19T12:59:52+00:00"},
               {"record_key": "temp_max", "new_value": 44.0, "unit": "°C", "timestamp": "2026-08-01T10:00:00+00:00"}]
    v = build_records_view(records, history, tz, now=now)
    cards = {c["key"]: c for c in v["cards"]}
    assert cards["temp_max"]["when"] == "29 ago 2026 · 14:23" and cards["temp_max"]["age"] == "2 mesi fa"
    assert cards["temp_max"]["beaten"] == 1 and not cards["temp_max"]["is_new"]
    assert cards["wind_gust_max"]["is_new"] and cards["wind_gust_max"]["direction"] == "da Ovest · 280°"
    assert cards["rain_daily_max"]["when"] == "17 mar 2026"          # giorno del record, non l'ora di salvataggio
    assert cards["solar_max"]["value"] == "1064"
    assert cards["lightning_closest"]["value"] == "--" and not cards["lightning_closest"]["has_value"]
    assert [h["key"] for h in v["highlights"]] == ["temp_max", "wind_gust_max", "rain_daily_max"]
    assert v["new_count"] == 1 and v["latest"]["title"] == "Raffica più forte" and v["latest"]["age"] == "3 giorni fa"
    assert [f["key"] for f in v["filters"]] == ["temperature", "wind", "rain", "solar", "lightning"]
    assert format_direction("284° (WNW)") == "da Ovest-Nord-Ovest · 284°"


def test_lightning_distance_comes_from_lightning_field():
    from backend.ecowitt_parser import parse_ecowitt_payload
    d = parse_ecowitt_payload({"tempf": "60", "lightning_num": "6", "lightning": "5", "lightning_time": "1794742769"})
    assert d["lightning"]["count_total"] == 6
    assert d["lightning"]["distance_km"] == 5.0
    assert d["lightning"]["last_strike_epoch"] == 1794742769
    empty = parse_ecowitt_payload({"tempf": "60", "lightning_num": "0", "lightning": "", "lightning_time": ""})
    assert empty["lightning"]["distance_km"] is None and empty["lightning"]["count_total"] == 0


def test_record_not_logged_when_history_already_better():
    import sqlite3
    from backend import database as db
    db.init_db()
    conn = db.get_connection(); cur = conn.cursor()
    cur.execute("DELETE FROM weather_extremes WHERE record_key IN ('temp_min','temp_max')")
    cur.execute("DELETE FROM records_history WHERE record_key IN ('temp_min','temp_max')")
    # storico: minima di 1.0 nel 2025, ma il record salvato dice 20.0 (storico non ancora importato)
    cur.execute("INSERT INTO weather_records (timestamp, temp_c) VALUES ('2025-01-10T06:00:00+00:00', 1.0)")
    cur.execute("INSERT INTO weather_extremes (record_key, category, title, value, unit, timestamp, details_json) VALUES ('temp_min','temperature','Temperatura Minima',20.0,'°C','2026-08-15T10:00:00+00:00','{}')")
    conn.commit(); conn.close()
    out = db.check_and_update_records({"timestamp": "2026-08-15T18:00:00+00:00", "temp_c": 18.0})
    assert not any(r["key"] == "temp_min" for r in out)
    conn = db.get_connection(); cur = conn.cursor()
    v = cur.execute("SELECT value FROM weather_extremes WHERE record_key='temp_min'").fetchone()[0]
    n = cur.execute("SELECT COUNT(*) FROM records_history WHERE record_key='temp_min'").fetchone()[0]
    conn.close()
    assert v == 1.0 and n == 0



def test_routines_seed_run_and_schedule():
    import asyncio
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from backend import routines as R

    class FakeHass:
        def __init__(self):
            self.calls = []
        def get_catalog_devices(self):
            return [
                {"raw_id": "light.como", "name": "Comò", "is_on": False, "is_online": True, "can_toggle": True},
                {"raw_id": "light.tavolo", "name": "Tavolo", "is_on": None, "is_online": False, "can_toggle": True},
                {"raw_id": "light.floor", "name": "Floor", "is_on": True, "is_online": True, "can_toggle": True},
                {"raw_id": "switch.cisterna", "name": "Cisterna", "is_on": False, "is_online": True, "can_toggle": True},
            ]
        async def toggle_device(self, eid, state):
            self.calls.append(("toggle", eid, state)); return {"success": True}
        async def call_service(self, domain, service, eid=None, data=None):
            self.calls.append((domain, service, eid)); return {"success": True}

    class FakeNotifier:
        def __init__(self): self.sent = []
        def send_alert(self, **kw): self.sent.append(kw)

    R.init_routines_table()
    conn = R.get_connection(); conn.execute("DELETE FROM routines"); conn.commit(); conn.close()
    R.seed_default_routines(); R.seed_default_routines()
    names = [r["name"] for r in R.list_routines()]
    assert names == ["Buongiorno", "Buonanotte"]
    assert not any(r["enabled"] for r in R.list_routines())

    hass, notif = FakeHass(), FakeNotifier()
    runner = R.RoutineRunner(hass=hass, notifier=notif)
    morning = R.get_routine("buongiorno")
    morning["actions"][1]["travel_sec"] = 3
    R.HALF_MARGIN_SEC = 0
    res = asyncio.run(runner.run(morning))
    assert res["ok"]
    # solo la luce spenta e raggiungibile, niente prese; persiana chiusa tutta, riaperta e fermata a metà
    assert hass.calls == [("toggle", "light.como", True), ("cover", "close_cover", "cover.persiana_tenda"),
                          ("cover", "open_cover", "cover.persiana_tenda"), ("cover", "stop_cover", "cover.persiana_tenda")]
    assert notif.sent == []  # avvio a mano riuscito: nessuna notifica

    # orario: parte una volta sola alle 23:00 e non dopo la finestra di ritardo
    night = R.get_routine("buonanotte"); night["enabled"] = True; R.save_routine(night)
    tz = ZoneInfo("Europe/Rome")
    assert [r["id"] for r in runner.due(datetime(2026, 11, 23, 23, 0, 30, tzinfo=tz))] == ["buonanotte"]
    assert runner.due(datetime(2026, 11, 23, 22, 59, tzinfo=tz)) == []
    assert runner.due(datetime(2026, 11, 23, 23, 15, tzinfo=tz)) == []
    assert R._claim_day("buonanotte", "2026-11-23") and not R._claim_day("buonanotte", "2026-11-23")
    assert runner.due(datetime(2026, 11, 23, 23, 1, tzinfo=tz)) == []
    assert R.describe_when(R.get_routine("buonanotte")) == "Ogni giorno alle 23:00"

    # senza orario non può essere automatica
    try:
        R.save_routine({"name": "Vuota", "actions": []}); assert False
    except ValueError:
        pass
    r = R.save_routine({"name": "Sera", "time": "", "days": [0], "enabled": True, "actions": [{"type": "lights", "state": "off"}]})
    assert r["enabled"] is False
    R.delete_routine(r["id"])

    # Buonanotte lascia uno spiraglio; il vecchio formato "half" con una sola persiana è ancora capito
    assert R.describe_action(R.get_routine("buonanotte")["actions"][2]) == "Lascia la persiana socchiusa (15%)"
    old = R._clean_actions([{"type": "cover", "entity_id": "cover.x", "mode": "half"}])[0]
    assert old["entities"] == ["cover.x"] and old["mode"] == "position" and old["pct"] == 50
    assert R._clean_actions([{"type": "cover", "entities": ["cover.x"], "mode": "position", "pct": 0}])[0]["mode"] == "close"

    # luci escluse e persiane scelte a mano
    hass.calls.clear()
    excl = {"id": "t", "name": "T", "actions": [
        {"type": "lights", "state": "on", "exclude": ["light.como"]},
        {"type": "cover", "entities": [], "mode": "close"}]}
    excl["actions"] = R._clean_actions(excl["actions"])
    assert R.describe_action(excl["actions"][0]) == "Accende le luci (tranne 1)"
    assert asyncio.run(runner.run({**excl, "id": "buongiorno"}))["ok"]
    assert hass.calls == []  # luce comò esclusa, floor già accesa, nessuna persiana

    # TV: spegne solo quelle accese e raggiungibili, non gli altoparlanti né le escluse
    class TvHass(FakeHass):
        def get_catalog_devices(self):
            return [
                {"raw_id": "media_player.soggiorno_tv", "name": "Soggiorno TV", "is_on": True, "is_online": True, "can_toggle": True},
                {"raw_id": "media_player.salotto_tv_samsung", "name": "TV Samsung", "is_on": None, "is_online": False, "can_toggle": True},
                {"raw_id": "media_player.camera_tv", "name": "Camera", "is_on": True, "is_online": True, "can_toggle": True},
                {"raw_id": "media_player.nestcasa", "name": "NestCasa", "is_on": True, "is_online": True, "can_toggle": True},
            ]
    th = TvHass()
    tvr = R.RoutineRunner(hass=th, notifier=notif)
    acts = R._clean_actions([{"type": "tv", "state": "off", "exclude": ["media_player.camera_tv"]}])
    assert R.describe_action(acts[0]) == "Spegne la TV (tranne 1)"
    assert asyncio.run(tvr.run({"id": "buongiorno", "name": "T", "actions": acts}))["ok"]
    assert th.calls == [("toggle", "media_player.soggiorno_tv", False)]
    assert [a["type"] for a in R.DEFAULT_ROUTINES[1]["actions"]] == ["lights", "tv", "cover"]


def test_vmc_automation_modes_and_manual_pause():
    import asyncio
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    from backend import vmc_automation as V

    tz = ZoneInfo("Europe/Rome")
    cfg = dict(V.DEFAULTS, enabled=True)
    presets = ["boost", "night", "free_cooling"]
    base = {"raw_id": "fan.test_vmc", "is_vmc": True, "is_online": True, "is_on": True,
            "fan_speed_level": 2, "preset_mode": None, "preset_modes": presets,
            "humidity": 55.0, "temp_indoor": 21.0, "temp_outdoor": 12.0}
    day, night = datetime(2026, 11, 27, 15, 0, tzinfo=tz), datetime(2026, 11, 27, 23, 30, tzinfo=tz)

    assert V.desired_mode(base, cfg, day, False)[0] == "speed:2"
    assert V.desired_mode(base, cfg, night, False)[0] == "preset:night"
    assert V.in_night(datetime(2026, 11, 27, 6, 59, tzinfo=tz), "22:30", "07:00")
    assert not V.in_night(datetime(2026, 11, 27, 7, 0, tzinfo=tz), "22:30", "07:00")
    # umidità: sopra 65% velocità alta (più bassa di notte), resta finché non scende sotto 58%
    humid = dict(base, humidity=67.0)
    assert V.desired_mode(humid, cfg, day, False)[:1] == ("speed:4",)
    assert V.desired_mode(humid, cfg, night, False)[0] == "speed:2"
    # spinta prima (21:30-22:30) e dopo (07:00-08:00) la notte
    at = lambda h, m: datetime(2026, 11, 27, h, m, tzinfo=tz)
    assert V.desired_mode(base, cfg, at(21, 29), False)[0] == "speed:2"
    assert V.desired_mode(base, cfg, at(21, 30), False)[0] == "speed:3"
    assert V.desired_mode(base, cfg, at(22, 29), False)[0] == "speed:3"
    assert V.desired_mode(base, cfg, at(22, 30), False)[0] == "preset:night"
    assert V.desired_mode(base, cfg, at(7, 0), False)[1].endswith("08:00")
    assert V.desired_mode(base, cfg, at(8, 0), False)[0] == "speed:2"
    assert V.desired_mode(base, cfg, at(8, 0), False)[1].endswith("21:30")
    assert V.desired_mode(base, dict(cfg, night_start="00:30"), at(23, 45), False)[0] == "speed:3"
    assert V.desired_mode(base, dict(cfg, pre_night_min=0), at(22, 0), False)[0] == "speed:2"
    assert V.desired_mode(dict(base, humidity=63.0), cfg, day, True)[0] == "speed:4"
    assert V.desired_mode(dict(base, humidity=61.0), cfg, day, True)[0] == "speed:2"
    # niente spinta se fuori l'aria è altrettanto umida (dentro 21°C/67% -> rugiada ~14.6°C)
    assert V.desired_mode(humid, cfg, day, False, outdoor_dew=10.0)[0] == "speed:4"
    m, why, h = V.desired_mode(humid, cfg, day, False, outdoor_dew=14.0)
    assert (m, h) == ("speed:2", False) and "altrettanto umida" in why
    assert V.desired_mode(humid, cfg, night, False, outdoor_dew=14.0)[0] == "preset:night"
    assert V.desired_mode(humid, cfg, day, False, humid_blocked=True)[0] == "speed:2"
    # free cooling: dentro caldo e fuori più fresco, ma non se l'umidità è alta
    hot = dict(base, temp_indoor=26.0, temp_outdoor=22.0)
    assert V.desired_mode(hot, cfg, night, False)[0] == "preset:free_cooling"
    assert V.desired_mode(dict(hot, temp_outdoor=25.0), cfg, day, False)[0] == "speed:2"
    assert V.desired_mode(dict(hot, humidity=70.0), cfg, day, False)[0] == "speed:4"

    # la spinta che non fa scendere l'umidità viene abbandonata dopo humid_check_min
    auto0 = V.VmcAutomation(hass=None)
    st0 = auto0._st("fan.x")
    # finché la VMC non esegue la spinta (ferma a velocità 2) il conto non parte e non ci si arrende
    stuck = dict(humid, raw_id="fan.x")
    for minutes in (0, 60, 121, 300):
        assert auto0._humidity_mode(stuck, cfg, st0, day - timedelta(minutes=301 - minutes), None)[0] == "speed:4"
    assert st0["humid_since"] is None and st0["humid_giveup"] is None
    dev_h = dict(humid, raw_id="fan.x", fan_speed_level=4)
    assert auto0._humidity_mode(dev_h, cfg, st0, day, None)[0] == "speed:4"
    assert auto0._humidity_mode(dev_h, cfg, st0, day + timedelta(minutes=60), None)[0] == "speed:4"
    m, why = auto0._humidity_mode(dev_h, cfg, st0, day + timedelta(minutes=121), None)
    assert m == "speed:2" and "non la faceva scendere" in why and st0["humid_giveup"]
    assert auto0._humidity_mode(dev_h, cfg, st0, day + timedelta(hours=5, minutes=5), None)[0] == "speed:4"
    # se invece scende, continua
    st1 = auto0._st("fan.y")
    auto0._humidity_mode(dict(dev_h, raw_id="fan.y"), cfg, st1, day, None)
    assert auto0._humidity_mode(dict(dev_h, raw_id="fan.y", humidity=64.5), cfg, st1, day + timedelta(minutes=121), None)[0] == "speed:4"

    class FakeHass:
        def __init__(self): self.dev, self.calls = dict(base, fan_speed_level=4), []
        def get_catalog_devices(self): return [dict(self.dev)]
        async def call_service(self, domain, service, eid=None, data=None, refresh=True):
            self.calls.append((domain, service, data)); return {"success": True}

    V.init_table()
    conn = V.get_connection(); conn.execute("DELETE FROM vmc_automation"); conn.commit(); conn.close()
    hass = FakeHass()
    auto = V.VmcAutomation(hass=hass)
    assert asyncio.run(auto.tick(day)) == []  # spenta di default: non tocca nulla
    V.save_config("fan.test_vmc", {"enabled": True, "night_start": "21:00", "day_speed": 9})
    assert V.get_config("fan.test_vmc")["day_speed"] == 4 and V.get_config("fan.test_vmc")["night_start"] == "21:00"
    V.save_config("fan.test_vmc", {"day_speed": 2})

    assert asyncio.run(auto.tick(day)) == ["fan.test_vmc"]
    assert hass.calls == [("fan", "set_percentage", {"percentage": 50})]
    hass.dev["fan_speed_level"] = 2
    assert asyncio.run(auto.tick(day + timedelta(minutes=1))) == []  # già giusta: nessun comando
    # qualcuno la mette a mano su Boost: pausa di 3 ore, poi torna da sola
    hass.dev.update(preset_mode="boost")
    assert asyncio.run(auto.tick(day + timedelta(minutes=20))) == []
    assert auto.status("fan.test_vmc", day + timedelta(minutes=20))["paused_until"] == "18:20"
    assert asyncio.run(auto.tick(day + timedelta(hours=2))) == []
    assert asyncio.run(auto.tick(day + timedelta(hours=3, minutes=21))) == ["fan.test_vmc"]
    # la sera passa da sola a Notte
    hass.dev.update(preset_mode=None, fan_speed_level=2)
    hass.calls.clear()
    assert asyncio.run(auto.tick(datetime(2026, 11, 27, 21, 5, tzinfo=tz))) == ["fan.test_vmc"]
    assert hass.calls == [("fan", "set_preset_mode", {"preset_mode": "night"})]
    # spenta a mano dall'app: non la riaccende mai da sola, nemmeno dopo ore
    hass.dev.update(is_on=False, preset_mode=None, fan_speed_level=None)
    hass.calls.clear()
    for h in (0, 1, 4, 12, 30):
        assert asyncio.run(auto.tick(datetime(2026, 11, 27, 21, 10, tzinfo=tz) + timedelta(hours=h))) == []
    assert hass.calls == []
    # riaccesa: riprende subito con la modalità giusta, senza pausa
    hass.dev.update(is_on=True, fan_speed_level=1)
    assert asyncio.run(auto.tick(datetime(2026, 11, 29, 15, 0, tzinfo=tz))) == ["fan.test_vmc"]
    conn = V.get_connection(); conn.execute("DELETE FROM vmc_automation"); conn.commit(); conn.close()


def test_vmc_automation_respects_manual_choices_and_does_not_flap(monkeypatch):
    import asyncio
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    from backend import vmc_automation as V

    monkeypatch.setattr(V, "get_config", lambda eid: dict(V.DEFAULTS, enabled=True))
    monkeypatch.setattr(V.VmcAutomation, "outdoor_dew", staticmethod(lambda now: 2.0))

    class Fan:
        def __init__(self, mode, refused=()): self.mode, self.t_in, self.calls, self.refused = mode, 20.0, [], refused
        def get_catalog_devices(self):
            kind, _, val = self.mode.partition(":")
            return [{"raw_id": "fan.sim", "name": "Sim", "is_vmc": True, "is_online": True, "is_on": self.mode != "off",
                     "fan_speed_level": int(val) if kind == "speed" else None,
                     "preset_mode": val if kind == "preset" else None,
                     "preset_modes": ["boost", "night", "free_cooling"],
                     "humidity": 55.0, "temp_indoor": self.t_in, "temp_outdoor": 10.0}]
        async def call_service(self, domain, service, eid=None, data=None, refresh=True):
            wanted = f"speed:{data['percentage'] // 25}" if "percentage" in data else f"preset:{data['preset_mode']}"
            self.calls.append(wanted)
            if wanted in self.refused:
                return {"success": False, "error": "HTTP 500"}
            self.mode = wanted
            return {"success": True}

    def simulate(start, mode, minutes, by_hand=None, t_in=None, refused=()):
        """Un giro al minuto; by_hand = {minuto: modalità scelta dalla persona}."""
        fan = Fan(mode, refused)
        auto = V.VmcAutomation(hass=fan)
        for m in range(minutes):
            fan.mode = (by_hand or {}).get(m, fan.mode)
            fan.t_in = t_in(m) if t_in else fan.t_in
            asyncio.run(auto.tick(start + timedelta(minutes=m)))
        return fan

    at = lambda h, m=0: datetime(2026, 12, 26, h, m, tzinfo=ZoneInfo("Europe/Rome"))
    # alle 08:00 il programma scende da 3 a 2; rimessa a mano a 3, ci resta per la pausa
    assert simulate(at(7, 50), "speed:3", 120, {60: "speed:3"}).mode == "speed:3"
    # riaccesa scegliendo Boost: rispettato; col tasto Accendi (velocità 1): torna al programma
    assert simulate(at(12), "speed:2", 60, {10: "off", 30: "preset:boost"}).mode == "preset:boost"
    assert simulate(at(12), "speed:2", 60, {10: "off", 30: "speed:1"}).mode == "speed:2"
    # temperatura che balla sui 24 °C: un solo cambio, poi si esce quando scende davvero
    assert simulate(at(15), "speed:2", 60, t_in=lambda m: 24.1 if m % 2 else 23.9).calls == ["preset:free_cooling"]
    assert simulate(at(15), "speed:2", 60, t_in=lambda m: 24.1 if m < 30 else 22.5).mode == "speed:2"
    # free cooling rifiutato dalla VMC: un solo tentativo, poi si segue il programma normale
    fan = simulate(at(21), "speed:2", 120, t_in=lambda m: 27.0, refused=("preset:free_cooling",))
    assert fan.calls == ["preset:free_cooling", "speed:3", "preset:night"]


def test_vmc_free_cooling_reminder_is_sent_once():
    import asyncio
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    from backend import vmc_automation as V

    ids = ("fan.test_fc_a", "fan.test_fc_b")
    warm = {"in": 19.0, "out": 10.0}

    class House:
        calls = []
        def get_catalog_devices(self):
            return [{"raw_id": i, "name": i, "is_vmc": True, "is_online": True, "is_on": True, "fan_speed_level": 2,
                     "preset_mode": None, "preset_modes": ["boost", "night", "free_cooling"],
                     "humidity": 50.0, "temp_indoor": warm["in"], "temp_outdoor": warm["out"]} for i in ids]
        async def call_service(self, domain, service, eid=None, data=None, refresh=True):
            self.calls.append(data); return {"success": True}

    def clean():
        conn = V.get_connection(); conn.execute("DELETE FROM vmc_automation"); conn.commit(); conn.close()

    def boot():  # nuova istanza = app riavviata
        auto = V.VmcAutomation(hass=House())
        auto._notify = lambda eid, kind, *rest: alerts.append(kind)
        return auto

    def run(auto, start, minutes):
        for m in range(minutes):
            asyncio.run(auto.tick(start + timedelta(minutes=m)))

    V.init_table(); clean()
    try:
        for i in ids:
            V.save_config(i, {"enabled": True, "free_cooling": False})
        at = lambda day, h: datetime(2027, 6, day, h, 0, tzinfo=ZoneInfo("Europe/Rome"))
        alerts, auto = [], boot()
        run(auto, at(1, 12), 40)                       # freddo: niente
        warm.update({"in": 26.0, "out": 30.0})
        run(auto, at(2, 12), 40)                       # caldo, ma fuori è peggio: niente
        warm.update({"in": 26.0, "out": 20.0})
        run(auto, at(3, 2), 40)                        # servirebbe, ma è notte: niente
        assert alerts == []
        run(auto, at(3, 12), 25)
        run(auto, at(3, 13), 40)
        run(boot(), at(4, 12), 40)                     # nemmeno dopo un riavvio, né per l'altra stanza
        assert alerts == ["vmc_free_cooling_reminder"]
        assert not any((d or {}).get("preset_mode") == "free_cooling" for d in House.calls)  # non accende niente da solo
        # riacceso e poi rispento: l'avviso può tornare
        for i in ids:
            V.save_config(i, {"free_cooling": True})
            V.save_config(i, {"free_cooling": False})
        run(boot(), at(5, 12), 40)
        assert alerts == ["vmc_free_cooling_reminder"] * 2
    finally:
        clean()


def test_vmc_automation_backs_off_when_commands_are_refused():
    import asyncio
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    from backend import vmc_automation as V

    tz = ZoneInfo("Europe/Rome")
    day = datetime(2026, 12, 12, 10, 0, tzinfo=tz)
    eid = "fan.test_vmc_refuse"

    class RefusingHass:
        def __init__(self):
            self.dev = {"raw_id": eid, "name": "Camera ", "is_vmc": True, "is_online": True, "is_on": True,
                        "fan_speed_level": None, "preset_mode": "night", "preset_modes": ["boost", "night"],
                        "humidity": 55.0, "temp_indoor": 19.0, "temp_outdoor": 12.0}
            self.calls, self.ok = [], False
        def get_catalog_devices(self): return [dict(self.dev)]
        async def call_service(self, domain, service, eid=None, data=None, refresh=True):
            self.calls.append((service, data))
            return {"success": True} if self.ok else {"success": False, "error": "HTTP 500"}

    V.init_table()
    V.save_config(eid, {"enabled": True, "day_speed": 2})
    hass = RefusingHass()
    auto = V.VmcAutomation(hass=hass)
    alerts = []
    auto._notify = lambda e, t, title, msg, prio: alerts.append(t)
    run = lambda minutes: asyncio.run(auto.tick(day + timedelta(minutes=minutes)))

    # una volta al minuto per 4 ore: i tentativi si diradano (0, 5, 20, 50, 110, 230 minuti)
    for m in range(0, 240):
        run(m)
    assert len(hass.calls) == 6, hass.calls
    assert alerts == ["vmc_command_failed"]  # una sola notifica, al terzo rifiuto
    assert auto.status(eid, day + timedelta(minutes=240))["retry_at"] == "15:50"

    # la notte il programma vuole proprio la modalità in cui è bloccata: non è guarita, nessun avviso
    night_at, calls_before = 13 * 60, len(hass.calls)  # 23:00
    assert run(night_at) == [] and run(night_at + 60) == []
    assert len(hass.calls) == calls_before and alerts == ["vmc_command_failed"]
    # la mattina dopo rifiuta ancora: un tentativo, ma l'avviso non si ripete
    run(24 * 60)
    assert len(hass.calls) == calls_before + 1 and alerts == ["vmc_command_failed"]
    day += timedelta(days=1)

    # qualcuno la mette in boost dall'app Helty: risponde di nuovo, automazione in pausa
    hass.dev.update(preset_mode="boost")
    assert run(241) == []
    assert alerts == ["vmc_command_failed", "vmc_command_recovered"]
    st = auto.status(eid, day + timedelta(minutes=241))
    assert st["retry_at"] is None and st["error"] is None and st["paused_until"] == "17:01"

    # finita la pausa il comando parte subito e va a buon fine
    hass.ok = True
    calls_before = len(hass.calls)
    assert run(241 + 3 * 60) == [eid]
    assert len(hass.calls) == calls_before + 1
    conn = V.get_connection(); conn.execute("DELETE FROM vmc_automation"); conn.commit(); conn.close()
