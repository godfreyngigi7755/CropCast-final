import os
import joblib
import pandas as pd
import numpy as np
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import r2_score, mean_squared_error

from models.db import init_db, seed_from_csv, SessionLocal, PriceRecord

DATA_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "sample_prices.csv")
SECONDARY_DATA_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "secondary_prices.csv")
EXTENDED_DATA_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "extended_prices.csv")
RECENT_DATA_FILE   = os.path.join(os.path.dirname(__file__), "..", "data", "recent_prices.csv")
MODEL_FILE = os.path.join(os.path.dirname(__file__), "..", "models", "crop_model.joblib")

class PredictionPipeline:
    def __init__(self):
        self.models = {}
        self.df = pd.DataFrame()
        self.load_or_train_models()

    def load_or_train_models(self):
        init_db()
        seed_from_csv(DATA_FILE)
        if os.path.exists(SECONDARY_DATA_FILE):
            seed_from_csv(SECONDARY_DATA_FILE)
        if os.path.exists(EXTENDED_DATA_FILE):
            seed_from_csv(EXTENDED_DATA_FILE)
        if os.path.exists(RECENT_DATA_FILE):
            seed_from_csv(RECENT_DATA_FILE)
        self.df = self.load_training_data()
        if os.path.exists(MODEL_FILE):
            self.models = joblib.load(MODEL_FILE)
            return
        self.train_models()

    def load_training_data(self):
        with SessionLocal() as session:
            records = session.query(PriceRecord).all()
            if not records:
                return pd.DataFrame()
            data = [
                {
                    "date": row.date,
                    "crop": row.crop,
                    "price": row.price,
                    "supply_volume": row.supply_volume,
                }
                for row in records
            ]
            df = pd.DataFrame(data)
            df["date"] = pd.to_datetime(df["date"])
            return df

    def add_price_record(self, crop, date_string, price, supply_volume):
        from db import CROP_UNITS
        units = CROP_UNITS.get(crop, {})
        with SessionLocal() as session:
            record = PriceRecord(
                date=pd.to_datetime(date_string).date(),
                crop=crop,
                price=float(price),
                price_unit=units.get("price_unit"),
                supply_volume=float(supply_volume),
                supply_unit=units.get("supply_unit"),
            )
            session.add(record)
            session.commit()

    def train_models(self):
        self.df = self.load_training_data()
        if self.df.empty:
            self.models = {}
            return

        df = self.prepare_features(self.df)
        crops = df["crop"].unique()
        self.models = {}

        for crop in crops:
            crop_df = df[df["crop"] == crop]
            X = crop_df[["month", "lag_price", "rolling_avg_price", "supply_volume", "season_flag"]]
            y = crop_df["price"]
            if len(crop_df) < 6:
                continue
            X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
            model = LinearRegression()
            model.fit(X_train, y_train)
            y_pred = model.predict(X_test)
            r2 = r2_score(y_test, y_pred)
            rmse = np.sqrt(mean_squared_error(y_test, y_pred))
            print(f"{crop}: R² = {r2:.3f}, RMSE = {rmse:.2f}")
            self.models[crop] = model

        os.makedirs(os.path.dirname(MODEL_FILE), exist_ok=True)
        joblib.dump(self.models, MODEL_FILE)

    def prepare_features(self, df):
        df = df.sort_values(["crop", "date"])
        df["month"] = df["date"].dt.month
        df["lag_price"] = df.groupby("crop")["price"].shift(1)
        df["rolling_avg_price"] = df.groupby("crop")["price"].rolling(window=3, min_periods=1).mean().reset_index(level=0, drop=True)
        df["season_flag"] = df["month"].apply(lambda m: 1 if m in [3, 4, 5, 6] else 0)
        df["supply_volume"] = df["supply_volume"].fillna(df.groupby("crop")["supply_volume"].transform("median"))
        return df.dropna()

    def _get_forecast_features(self, crop, weeks_ahead):
        if self.df.empty:
            return None

        crop_df = self.df[self.df["crop"] == crop].sort_values("date")
        if crop_df.empty:
            return None

        latest = crop_df.iloc[-1]
        month_delta = max(1, (weeks_ahead + 3) // 4)
        forecast_month = ((latest["date"].month - 1 + month_delta) % 12) + 1
        lag_price = latest["price"]
        rolling_avg_price = crop_df["price"].tail(3).mean()
        supply_volume = float(latest["supply_volume"]) if pd.notna(latest["supply_volume"]) else float(crop_df["supply_volume"].median())
        season_flag = 1 if forecast_month in [3, 4, 5, 6] else 0

        return {
            "month": forecast_month,
            "lag_price": lag_price,
            "rolling_avg_price": rolling_avg_price,
            "supply_volume": supply_volume,
            "season_flag": season_flag,
        }

    def predict_price(self, crop, weeks_ahead):
        model = self.models.get(crop)
        if model is None:
            return None

        features = self._get_forecast_features(crop, weeks_ahead)
        if features is None:
            return None

        X = pd.DataFrame([[
            features["month"],
            features["lag_price"],
            features["rolling_avg_price"],
            features["supply_volume"],
            features["season_flag"],
        ]], columns=["month", "lag_price", "rolling_avg_price", "supply_volume", "season_flag"])
        return float(model.predict(X)[0])

    def get_crop_ranking(self, weeks_ahead=4):
        rankings = []
        for crop in self.models.keys():
            pred_price = self.predict_price(crop, weeks_ahead)
            if pred_price is not None:
                # Assume breakeven costs (in KES per unit) - can be made configurable later
                breakeven_costs = {
                    "maize": 1800,
                    "tomatoes": 800,
                    "kale": 15,
                    "potatoes": 1200,
                    "beans": 4500,
                    "sweet_potatoes": 700,
                }
                cost = breakeven_costs.get(crop, 1000)
                profit_margin = pred_price - cost
                rankings.append({
                    "crop": crop,
                    "predicted_price": pred_price,
                    "breakeven_cost": cost,
                    "profit_margin": profit_margin,
                })
        rankings.sort(key=lambda x: x["profit_margin"], reverse=True)
        return rankings

    def get_model_metrics(self):
        metrics = {}
        df = self.load_training_data()
        if df.empty:
            return metrics
        for crop, model in self.models.items():
            crop_df = df[df["crop"] == crop].copy()
            if len(crop_df) < 2:
                metrics[crop] = {"r2": None, "rmse": None}
                continue
            crop_df = self.prepare_features(crop_df)
            if len(crop_df) == 0:
                metrics[crop] = {"r2": None, "rmse": None}
                continue
            X = crop_df[["month", "lag_price", "rolling_avg_price", "supply_volume", "season_flag"]]
            y = crop_df["price"]
            y_pred = model.predict(X)
            r2 = r2_score(y, y_pred)
            mse = mean_squared_error(y, y_pred)
            rmse = np.sqrt(mse)
            metrics[crop] = {"r2": round(r2, 3), "rmse": round(rmse, 2)}
        return metrics

    def get_analytics_summary(self, weeks_ahead=4):
        df = self.load_training_data()
        if df.empty:
            return {
                "model_count": 0,
                "average_historical_price": 0,
                "top_crops": [],
                "price_changes": [],
            }

        historical_avg = df.groupby("crop")["price"].mean().to_dict()
        rankings = self.get_crop_ranking(weeks_ahead)
        price_changes = []

        for item in rankings:
            crop = item["crop"]
            avg_price = historical_avg.get(crop, 0)
            change = round(item["predicted_price"] - avg_price, 2)
            price_changes.append({
                "crop": crop,
                "predicted_price": round(item["predicted_price"], 2),
                "average_price": round(avg_price, 2),
                "price_change": change,
                "profit_margin": round(item["profit_margin"], 2),
            })

        top_crops = sorted(price_changes, key=lambda x: x["profit_margin"], reverse=True)[:3]
        average_historical_price = round(float(np.mean(list(historical_avg.values()))), 2) if historical_avg else 0

        return {
            "model_count": len(self.models),
            "average_historical_price": average_historical_price,
            "top_crops": top_crops,
            "price_changes": price_changes,
        }

