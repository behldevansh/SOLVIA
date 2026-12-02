from dotenv import load_dotenv
import os
load_dotenv()
# config = dotenv_values(".env")

# MONGO_DB_URI = config.get("MONGO_DB_URI")
# MONGO_DB_NAME = config.get("MONGO_DB_NAME")

MONGO_DB_URI = os.getenv("MONGO_DB_URI")
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME")


SCALER_URL = os.getenv("SCALER_URL")
MODEL_URL = os.getenv("MODEL_URL")
PREVIOUS_DATA_URL = os.getenv("PREVIOUS_DATA_URL")



DUST_MODEL_URL = os.getenv("DUST_MODEL_URL")
LOCAL_MODEL_PATH = os.getenv("LOCAL_MODEL_PATH", "./models/ML/random_forest_model.pkl")
LOCAL_SCALER_PATH = os.getenv("LOCAL_SCALER_PATH", "./models/ML/scaler_model.pkl")
LOCAL_DUST_MODEL_PATH = os.getenv("LOCAL_DUST_MODEL_PATH", "./models/ML/dust_model.pkl")
LOCAL_PREVIOUS_DATA_PATH = os.getenv("LOCAL_PREVIOUS_DATA_PATH", "./data/merged.csv")
OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY", "")


ENVIRONMENT = os.getenv("ENV", "development")

print(f"LOCAL_MODEL_PATH: {LOCAL_MODEL_PATH}")
print(f"LOCAL_PREVIOUS_DATA_PATH: {LOCAL_PREVIOUS_DATA_PATH}")
# print(f"SCALER_URL: {SCALER_URL}")
print(f"MongoDB URI: {MONGO_DB_URI}")
print(f"MongoDB Name: {MONGO_DB_NAME}")


COSNT_TEMPRATURE = 25
COSNT_SOLAR_RADIATION = 500
COSNT_PM2_5 = 35
COSNT_WIND_SPEED = 5
COSNT_PM10 = 50
COSNT_NO2 = 40
COSNT_AC_CURRENT = 10
COSNT_AC_VOLTAGE = 220