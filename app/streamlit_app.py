"""Application Streamlit française du prototype Smart Mobility AI V'Lille."""

from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from smart_mobility.config import settings
from smart_mobility.features import add_calendar_features
from smart_mobility.ingestion import collect_current_status
from smart_mobility.predict import load_local_artifact, predict_departures
from smart_mobility.sources.weather import WeatherClient
from smart_mobility.storage import SQLiteStore

st.set_page_config(page_title="Smart Mobility AI — V'Lille", page_icon="🚲", layout="wide")


@st.cache_data(ttl=60)
def load_dataset() -> pd.DataFrame:
    path = settings.processed_dir / "hourly_departures.parquet"
    return pd.read_parquet(path) if path.exists() else pd.DataFrame()


@st.cache_data(ttl=300)
def load_pilots() -> pd.DataFrame:
    path = settings.processed_dir / "pilot_stations.csv"
    return pd.read_csv(path, dtype={"station_id": str}) if path.exists() else pd.DataFrame()


@st.cache_data(ttl=60)
def load_status() -> pd.DataFrame:
    if not settings.database_path.exists():
        return pd.DataFrame()
    return SQLiteStore(settings.database_path).latest_status()


@st.cache_data(ttl=60)
def load_metrics() -> dict:
    path = settings.reports_dir / "metrics.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


@st.cache_data(ttl=900)
def load_forecast() -> pd.DataFrame:
    forecast, _ = WeatherClient().fetch_forecast(7)
    return forecast


def station_label(row: pd.Series) -> str:
    return f"{row.get('name', 'Station')} (ID {row['station_id']})"


def status_badge(status: pd.DataFrame) -> tuple[str, str]:
    if status.empty or status["collected_at_utc"].isna().all():
        return "Indisponible", "Aucun instantané GBFS local"
    latest = status["collected_at_utc"].max()
    age = pd.Timestamp.now(tz="UTC") - latest
    if age <= pd.Timedelta(minutes=5):
        return "À jour", f"Collecté il y a {int(age.total_seconds() // 60)} min"
    return "Dernière donnée connue", f"Instantané vieux de {age.total_seconds() / 60:.0f} min"


st.title("🚲 Smart Mobility AI — V'Lille")
st.caption("Prototype académique · prévision du nombre d'emprunts par station et par heure")

dataset = load_dataset()
pilots = load_pilots()
status = load_status()
metrics = load_metrics()

with st.sidebar:
    st.subheader("Données")
    label, detail = status_badge(status)
    st.write(f"**Disponibilité : {label}**")
    st.caption(detail)
    if st.button("Actualiser les données GBFS", width="stretch"):
        try:
            with st.spinner("Interrogation réelle du flux officiel…"):
                frame, changes = collect_current_status()
                frame.to_parquet(settings.raw_dir / "stations_latest.parquet", index=False)
                load_status.clear()
                st.success(f"{len(frame)} stations reçues, {changes} lignes archivées.")
                st.rerun()
        except Exception as exc:
            st.error(f"Actualisation impossible : {type(exc).__name__}: {exc}")
    st.info("La disponibilité est un instantané. Elle n'est pas la prévision des emprunts.")

tabs = st.tabs(
    [
        "Accueil",
        "Carte des stations",
        "Explorer les données",
        "Prévisions",
        "Évaluation du ML",
        "À propos",
    ]
)

with tabs[0]:
    st.subheader("Ce que le projet prédit")
    st.write(
        "Pour une station pilote et une heure donnée, le modèle estime le **nombre d'emprunts "
        "qui commenceront pendant cette heure**. Il ne prédit pas automatiquement le nombre de vélos disponibles."
    )
    if dataset.empty:
        st.warning(
            "Aucun dataset réel traité n'est présent. Lancez successivement `fetch_history.py`, "
            "`collect_status.py`, `build_dataset.py` puis `train_models.py`. Aucun chiffre fictif n'est affiché."
        )
    else:
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Stations pilotes", dataset["station_id"].nunique())
        col2.metric("Heures-stations", f"{len(dataset):,}".replace(",", " "))
        col3.metric(
            "Emprunts agrégés", f"{int(dataset['departures_count'].sum()):,}".replace(",", " ")
        )
        col4.metric(
            "Dernière observation", dataset["target_hour_local"].max().strftime("%d/%m/%Y %H:%M")
        )
        st.caption(
            f"Période locale : {dataset['target_hour_local'].min():%d/%m/%Y %H:%M} → "
            f"{dataset['target_hour_local'].max():%d/%m/%Y %H:%M}."
        )
    st.warning(
        "Prototype académique évalué — non affilié à Ilévia ou à la MEL, sans garantie opérationnelle."
    )

with tabs[1]:
    st.subheader("Stations pilotes et dernière disponibilité connue")
    if pilots.empty:
        st.info(
            "La sélection réelle des stations sera créée par `python scripts/build_dataset.py`."
        )
    else:
        map_frame = pilots.copy()
        if not status.empty:
            map_frame = map_frame.merge(
                status, on="station_id", how="left", suffixes=("", "_status")
            )
        st.map(map_frame.rename(columns={"lat": "latitude", "lon": "longitude"}), size="capacity")
        display = [
            column
            for column in [
                "station_id",
                "name",
                "capacity",
                "num_bikes_available",
                "num_docks_available",
                "collected_at_utc",
            ]
            if column in map_frame
        ]
        st.dataframe(map_frame[display], width="stretch", hide_index=True)
        st.caption(
            "Une donnée périmée reste étiquetée « dernière donnée connue » ; elle n'est jamais présentée comme actuelle."
        )

with tabs[2]:
    st.subheader("Explorer les emprunts observés")
    if dataset.empty:
        st.info("Aucune donnée réelle traitée à explorer.")
    else:
        names = (
            pilots.set_index("station_id")["name"].to_dict()
            if not pilots.empty and "name" in pilots
            else {}
        )
        choices = sorted(dataset["station_id"].astype(str).unique())
        selected = st.multiselect(
            "Stations",
            choices,
            default=choices[: min(3, len(choices))],
            format_func=lambda value: f"{names.get(value, 'Station')} ({value})",
        )
        filtered = (
            dataset.loc[dataset["station_id"].astype(str).isin(selected)]
            if selected
            else dataset.iloc[0:0]
        )
        if filtered.empty:
            st.info("Sélectionnez au moins une station.")
        else:
            by_hour = filtered.groupby("hour", as_index=False)["departures_count"].mean()
            fig = px.bar(
                by_hour,
                x="hour",
                y="departures_count",
                labels={"hour": "Heure locale", "departures_count": "Emprunts moyens/heure"},
            )
            st.plotly_chart(fig, width="stretch")
            daily = (
                filtered.groupby(filtered["target_hour_local"].dt.date)["departures_count"]
                .sum()
                .reset_index()
            )
            fig_daily = px.line(
                daily,
                x="target_hour_local",
                y="departures_count",
                labels={"target_hour_local": "Date", "departures_count": "Emprunts observés"},
            )
            st.plotly_chart(fig_daily, width="stretch")
            st.caption(
                f"{len(filtered):,} heures-stations affichées. Les zéros ne sont ajoutés que dans l'intervalle d'extraction réputé contigu.".replace(
                    ",", " "
                )
            )

with tabs[3]:
    st.subheader("Prévision des emprunts pour une heure future")
    calendar_models = sorted(settings.models_dir.glob("*_calendar.joblib"))
    if pilots.empty or not calendar_models:
        st.warning(
            "Aucun modèle réel calendrier/météo n'est disponible. Lancez `python scripts/train_models.py`. "
            "Le projet n'invente pas de prévision de démonstration."
        )
    else:
        names = pilots.set_index("station_id")["name"].to_dict()
        selected_station = st.selectbox(
            "Station pilote",
            pilots["station_id"].astype(str).tolist(),
            format_func=lambda value: f"{names.get(value, 'Station')} ({value})",
        )
        tomorrow = date.today() + timedelta(days=1)
        col_date, col_hour = st.columns(2)
        selected_date = col_date.date_input(
            "Date",
            value=tomorrow,
            min_value=date.today(),
            max_value=date.today() + timedelta(days=7),
        )
        selected_hour = col_hour.selectbox(
            "Heure locale", list(range(24)), index=8, format_func=lambda value: f"{value:02d}:00"
        )
        model_path = st.selectbox("Modèle", calendar_models, format_func=lambda value: value.stem)
        if st.button("Calculer la prévision", type="primary"):
            try:
                local = pd.Timestamp(
                    datetime.combine(selected_date, time(selected_hour))
                ).tz_localize(settings.timezone, nonexistent="shift_forward", ambiguous=False)
                forecast = load_forecast()
                row = pd.DataFrame(
                    {
                        "station_id": [selected_station],
                        "target_hour_local": [local],
                        "target_hour_utc": [local.tz_convert("UTC")],
                    }
                )
                row = add_calendar_features(row)
                weather_row = forecast.loc[forecast["target_hour_utc"] == local.tz_convert("UTC")]
                weather_available = not weather_row.empty
                if weather_available:
                    row = row.merge(
                        weather_row.drop(columns=["target_hour_local"]),
                        on="target_hour_utc",
                        how="left",
                    )
                artifact = load_local_artifact(Path(model_path), settings.models_dir)
                value = float(predict_departures(artifact, row)[0])
                st.metric("Nombre prévu d'emprunts pendant cette heure", f"{value:.1f}")
                st.caption(
                    f"Affichage arrondi : {round(value)} emprunt(s) · mode calendrier/météo · modèle {Path(model_path).stem}"
                )
                if not weather_available:
                    st.warning(
                        "Prévision météo absente pour cette heure : le pipeline a utilisé son imputation apprise sur l'entraînement."
                    )
                st.info(
                    "Cette estimation de demande n'indique pas combien de vélos seront disponibles."
                )
            except Exception as exc:
                st.error(f"Prévision impossible : {type(exc).__name__}: {exc}")

with tabs[4]:
    st.subheader("Comparaison chronologique des modèles")
    if not metrics:
        st.info(
            "Aucun rapport de métriques réelles. Lancez l'entraînement après construction du dataset."
        )
    else:
        rows = []
        for name, values in metrics.get("models", {}).items():
            rows.append(
                {
                    "Modèle": name,
                    "Mode": values.get("mode"),
                    "MAE (emprunts/heure)": values.get("mae"),
                    "RMSE (emprunts/heure)": values.get("rmse"),
                }
            )
        table = pd.DataFrame(rows).sort_values("MAE (emprunts/heure)")
        st.dataframe(table, width="stretch", hide_index=True)
        intervals = metrics.get("intervals", {})
        st.caption(
            f"Test tenu à l'écart : {intervals.get('test_start')} → {intervals.get('test_end')} · version dataset {metrics.get('dataset_version')}"
        )
        predictions_path = settings.reports_dir / "test_predictions.parquet"
        if predictions_path.exists():
            predictions = pd.read_parquet(predictions_path)
            model_columns = [
                column
                for column in predictions.columns
                if column not in {"station_id", "target_hour_utc", "departures_count"}
            ]
            if model_columns:
                chosen = st.selectbox("Courbe du modèle", model_columns)
                plot = predictions.dropna(subset=[chosen]).sort_values("target_hour_utc").tail(300)
                long = plot.melt(
                    id_vars=["target_hour_utc"],
                    value_vars=["departures_count", chosen],
                    var_name="Série",
                    value_name="Emprunts/heure",
                )
                st.plotly_chart(
                    px.line(long, x="target_hour_utc", y="Emprunts/heure", color="Série"),
                    width="stretch",
                )
        st.write(
            "La séparation est strictement temporelle. Les moyennes et encodages sont appris uniquement sur l'entraînement ; les moyennes glissantes sont calculées après un décalage d'une heure."
        )

with tabs[5]:
    st.subheader("Méthodologie et limites")
    st.markdown(
        """
        - **Cible principale :** départs de vélos comptés par station et par heure, horizon MVP +1 h.
        - **Sources :** emprunts MEL/Ilévia (OGC API Features), disponibilité Ilévia (GBFS 2.3), météo Open-Meteo.
        - **Disponibilité à +1 h :** non activée tant que plusieurs semaines d'instantanés GBFS fiables ne sont pas collectées.
        - La météo historique est réanalysée ; elle ne reproduit pas parfaitement ce qu'une prévision météo passée aurait indiqué.
        - Les redistributions opérateur et les pannes de station empêchent d'inférer la disponibilité depuis les seuls emprunts.
        """
    )
    st.caption(
        "Données V'Lille : Ilévia / Métropole Européenne de Lille, Licence Ouverte 2.0. Météo : Open-Meteo. Carte : composant Streamlit."
    )
