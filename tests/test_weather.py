from smart_mobility.sources.weather import parse_hourly_weather


def test_weather_timezone_and_fields():
    payload = {
        "hourly": {
            "time": ["2025-03-30T01:00", "2025-03-30T02:00", "2025-03-30T03:00"],
            "temperature_2m": [3, 4, 5],
            "precipitation": [0, 0.2, 0],
            "wind_speed_10m": [10, 11, 12],
        }
    }
    frame = parse_hourly_weather(payload, "historique réanalysé")
    assert str(frame["target_hour_local"].dt.tz) == "Europe/Paris"
    assert frame["target_hour_utc"].notna().all()
    assert set(frame["weather_nature"]) == {"historique réanalysé"}
