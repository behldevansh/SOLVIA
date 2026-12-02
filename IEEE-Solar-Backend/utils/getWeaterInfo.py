import requests
from datetime import datetime, date, timedelta
import pandas as pd
from math import sin, pi
from models import ml_models  # Historical data module
from config import OPENWEATHER_API_KEY


def get_combined_data(api_key, lat, lon, start_date=None, end_date=None):
    """Fetch combined weather, air-pollution, and historical electrical features.

    Uses OpenWeatherMap when a valid api_key is configured; otherwise (or on failure)
    automatically falls back to Open-Meteo (free, zero API key required).
    """
    start_timestamp = int(datetime.strptime(start_date, "%Y-%m-%d").timestamp()) if start_date else None
    end_timestamp = int(datetime.strptime(end_date, "%Y-%m-%d").timestamp()) if end_date else None

    combined_data = []

    if api_key:
        weather_data = get_weather_data(api_key, lat, lon)
        pollution_data = get_air_pollution_data(api_key, lat, lon, start_timestamp, end_timestamp)

        for item in weather_data.get('list', []):
            timestamp = item['dt']
            dt_obj = datetime.fromtimestamp(timestamp)

            try:
                matching_pollution = find_matching_data(pollution_data.get('list', []), timestamp)
            except Exception as e:
                print(f"[WARN] Pollution matching failed at {dt_obj}: {e}")
                matching_pollution = None

            clouds = item.get('clouds', {}).get('all', 0)
            simulated_sr = estimate_solar_radiation(clouds, timestamp)

            pm25 = matching_pollution['components'].get('pm2_5', 0) if matching_pollution else 0
            pm10 = matching_pollution['components'].get('pm10', 0) if matching_pollution else 0
            no2 = matching_pollution['components'].get('no2', 0) if matching_pollution else 0

            hist_current, hist_voltage, hist_sr = get_historical_power_data(dt_obj)

            combined_data.append({
                "temp_3 (Â°C)": kelvin_to_celsius(item['main']['temp']),
                "SR (W/mt2)": hist_sr if hist_sr is not None else simulated_sr,
                "PM2.5 (Âµg/mÂ³)": pm25,
                "WS (m/s)": item['wind']['speed'],
                "PM10 (Âµg/mÂ³)": pm10,
                "NO2 (Âµg/mÂ³)": no2,
                "AC CURRENT-1 (A)": hist_current,
                "AC VOLTAGE-3 (V)": hist_voltage,
                "metric_date": dt_obj.strftime("%Y-%m-%d %H:%M:%S")
            })

    if not combined_data:
        combined_data = get_open_meteo_combined_data(lat, lon, start_date, end_date)

    df = pd.DataFrame(combined_data) if combined_data else pd.DataFrame()
    if not df.empty:
        df = df.ffill().bfill().fillna(0)
    print("Combined Data Sample:")
    print(df.head())
    return df


def get_open_meteo_combined_data(lat, lon, start_date=None, end_date=None):
    """Keyless fallback using Open-Meteo Forecast/Archive + Air Quality APIs."""
    today = date.today()
    s_date = start_date or today.strftime("%Y-%m-%d")
    e_date = end_date or (today + timedelta(days=5)).strftime("%Y-%m-%d")

    start_d = datetime.strptime(s_date, "%Y-%m-%d").date()
    end_d = datetime.strptime(e_date, "%Y-%m-%d").date()

    # Open-Meteo archive handles older historical ranges (>60 days ago); forecast handles recent + future
    use_archive = end_d < (today - timedelta(days=60))
    weather_url = (
        "https://archive-api.open-meteo.com/v1/archive"
        if use_archive
        else "https://api.open-meteo.com/v1/forecast"
    )

    weather_params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m,wind_speed_10m,cloud_cover,shortwave_radiation",
        "wind_speed_unit": "ms",
        "start_date": s_date,
        "end_date": e_date,
        "timezone": "auto",
    }

    try:
        w_resp = requests.get(weather_url, params=weather_params, timeout=15)
        w_resp.raise_for_status()
        w_hourly = w_resp.json().get("hourly", {})
    except requests.exceptions.RequestException as e:
        print(f"[ERROR] Open-Meteo weather fetch failed: {e}")
        return []

    aq_map = {}
    try:
        aq_resp = requests.get(
            "https://air-quality-api.open-meteo.com/v1/air-quality",
            params={
                "latitude": lat,
                "longitude": lon,
                "hourly": "pm10,pm2_5,nitrogen_dioxide",
                "start_date": s_date,
                "end_date": e_date,
                "timezone": "auto",
            },
            timeout=15,
        )
        aq_resp.raise_for_status()
        aq_hourly = aq_resp.json().get("hourly", {})
        aq_times = aq_hourly.get("time", [])
        aq_pm25 = aq_hourly.get("pm2_5", [])
        aq_pm10 = aq_hourly.get("pm10", [])
        aq_no2 = aq_hourly.get("nitrogen_dioxide", [])
        for idx, t in enumerate(aq_times):
            aq_map[t] = (
                aq_pm25[idx] if idx < len(aq_pm25) and aq_pm25[idx] is not None else 0,
                aq_pm10[idx] if idx < len(aq_pm10) and aq_pm10[idx] is not None else 0,
                aq_no2[idx] if idx < len(aq_no2) and aq_no2[idx] is not None else 0,
            )
    except requests.exceptions.RequestException as e:
        print(f"[WARN] Open-Meteo air quality fetch failed: {e}")

    times = w_hourly.get("time", [])
    temps = w_hourly.get("temperature_2m", [])
    winds = w_hourly.get("wind_speed_10m", [])
    clouds_list = w_hourly.get("cloud_cover", [])
    sr_list = w_hourly.get("shortwave_radiation", [])

    rows = []
    for i, t_str in enumerate(times):
        dt_obj = datetime.fromisoformat(t_str)
        temp_val = temps[i] if i < len(temps) and temps[i] is not None else 25.0
        ws_val = winds[i] if i < len(winds) and winds[i] is not None else 0.0
        clouds = clouds_list[i] if i < len(clouds_list) and clouds_list[i] is not None else 0.0
        om_sr = sr_list[i] if i < len(sr_list) and sr_list[i] is not None else None
        pm25, pm10, no2 = aq_map.get(t_str, (0, 0, 0))

        hist_current, hist_voltage, hist_sr = get_historical_power_data(dt_obj)
        fallback_sr = om_sr if om_sr is not None else estimate_solar_radiation(clouds, int(dt_obj.timestamp()))

        rows.append({
            "temp_3 (Â°C)": round(float(temp_val), 2),
            "SR (W/mt2)": hist_sr if hist_sr is not None else round(float(fallback_sr), 2),
            "PM2.5 (Âµg/mÂ³)": round(float(pm25), 2),
            "WS (m/s)": round(float(ws_val), 2),
            "PM10 (Âµg/mÂ³)": round(float(pm10), 2),
            "NO2 (Âµg/mÂ³)": round(float(no2), 2),
            "AC CURRENT-1 (A)": hist_current,
            "AC VOLTAGE-3 (V)": hist_voltage,
            "metric_date": dt_obj.strftime("%Y-%m-%d %H:%M:%S")
        })

    return rows

def get_weather_data(api_key, lat, lon):
    url = "https://api.openweathermap.org/data/2.5/forecast"
    params = {'lat': lat, 'lon': lon, 'appid': api_key, 'units': 'standard'}

    try:
        response = requests.get(url, params=params)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"[ERROR] Weather data fetch failed: {e}")
        return {'list': []}

def get_air_pollution_data(api_key, lat, lon, start_timestamp=None, end_timestamp=None):
    url = "https://api.openweathermap.org/data/2.5/air_pollution/history" if start_timestamp and end_timestamp else "https://api.openweathermap.org/data/2.5/air_pollution/forecast"
    params = {'lat': lat, 'lon': lon, 'appid': api_key}
    if start_timestamp and end_timestamp:
        params.update({'start': start_timestamp, 'end': end_timestamp})

    try:
        response = requests.get(url, params=params)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"[ERROR] Pollution data fetch failed: {e}")
        return {'list': []}

def find_matching_data(data_list, timestamp):
    return min(data_list, key=lambda x: abs(x.get('dt', 0) - timestamp), default=None) if data_list else None

def kelvin_to_celsius(kelvin):
    return round(kelvin - 273.15, 2)

def estimate_solar_radiation(clouds, timestamp):
    max_radiation = 1000
    hour = datetime.fromtimestamp(timestamp).hour
    solar_angle = pi * (hour - 6) / 12
    if 6 <= hour <= 18:
        sin_angle = sin(solar_angle)
        cloud_factor = 1 - (clouds / 100.0)
        return round(max_radiation * sin_angle * cloud_factor, 2)
    else:
        return 0

def get_historical_power_data(dt_obj):
    try:
        if ml_models.previous_data is None:
            ml_models.load_previous_data()

        prev_df = ml_models.previous_data.copy()

        # Clean column names
        prev_df.columns = [col.strip() for col in prev_df.columns]

        if "metric_date" not in prev_df.columns:
            raise KeyError(f"'metric_date' column not found. Columns available: {prev_df.columns.tolist()}")

        if not pd.api.types.is_datetime64_any_dtype(prev_df["metric_date"]):
            try:
                prev_df["metric_date"] = pd.to_datetime(prev_df["metric_date"], format="%d-%m-%y %H:%M")
            except Exception as e:
                print(f"[WARN] Failed strict datetime parsing. Using fallback. Error: {e}")
                prev_df["metric_date"] = pd.to_datetime(prev_df["metric_date"], errors='coerce')

        mask = (
            (prev_df['metric_date'].dt.day == dt_obj.day) &
            (prev_df['metric_date'].dt.month == dt_obj.month) &
            (prev_df['metric_date'].dt.hour == dt_obj.hour)
        )
        filtered = prev_df[mask]

        if not filtered.empty:
            avg_current = filtered["AC CURRENT-1 (A)"].mean()
            avg_voltage = filtered["AC VOLTAGE-3 (V)"].mean()
            avg_sr = filtered["SR (W/mt2)"].mean()
            return round(avg_current, 2), round(avg_voltage, 2), round(avg_sr, 2)
        else:
            print(f"[INFO] No historical match for {dt_obj.strftime('%Y-%m-%d %H:%M')}")
            return 0, 0, None

    except Exception as e:
        print(f"[ERROR] get_historical_power_data failed at {dt_obj}. Details: {e}")
        return 0, 0, None

if __name__ == "__main__":
    # api_key = 'f074a590d32963feb94eba89ff93756b'  # Legacy OpenWeatherMap key (commented out)
    api_key = OPENWEATHER_API_KEY
    lat, lon = 28.6139, 77.2090
    start_date, end_date = '2025-03-31', '2025-04-10'

    df = get_combined_data(api_key, lat, lon, start_date, end_date)

    if not df.empty:
        df.to_csv('combined_weather_pollution_data.csv', index=False)
        print("[✅] Data saved to combined_weather_pollution_data.csv")
    else:
        print("[⚠️] No data to save.")
