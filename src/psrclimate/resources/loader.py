import os
import re
import json
import pandas as pd
import numpy as np
from importlib import resources

def _load_json(filename: str):
    with resources.files("psrclimate.resources").joinpath(filename).open("r", encoding="utf-8") as f:
        return json.load(f)

def get_available_models():
    return _load_json("models.json")

def get_available_scenarios():
    return _load_json("scenarios.json")

def get_available_horizons():
    return _load_json("horizons.json")

def get_available_inflow_stations(horizon):
    directory = resources.files("psrclimate.resources").joinpath(f'{horizon}/inflow/')
    pattern = re.compile(r"inflow_station_SSP245_(\d+)\.csv$")
    codes = []
    for filename in os.listdir(directory):
        match = pattern.match(filename)
        if match:
            code = int(match.group(1))
            df_ref = pd.read_csv(f'{directory}/{filename}')
            value_ref = df_ref.mean(axis=None)
            if not np.isnan(value_ref):
                codes.append(code)
    return sorted(codes)

def get_inflow_station(horizon,scenario,code):
    filename = resources.files("psrclimate.resources").joinpath(f'{horizon}/inflow/inflow_station_{scenario}_{code}.csv')        
    df_scenario = pd.read_csv(filename)
    return df_scenario

def get_markov_prob(model_id, horizon):
    filename = resources.files("psrclimate.resources").joinpath(f'{horizon}/markov/markov_models_prob.csv')
    df_markov_prob = pd.read_csv(filename,skipinitialspace=True)
    df_markov_model = df_markov_prob[df_markov_prob['model_id'] == model_id]
    P = df_markov_model['prob_transition'].values.reshape(3,3)
    return P

def get_demand(model_id, horizon):
    filename = resources.files("psrclimate.resources").joinpath(f'{horizon}/demand/scen_demand_variation_systems.csv')
    scen_dem_var = pd.read_csv(filename)
    scen_dem_var = scen_dem_var[scen_dem_var['model']==model_id]
    return scen_dem_var

def get_renewable_profile(horizon):
    filename_solar = resources.files("psrclimate.resources").joinpath(f'{horizon}/vre/solar_hist_profile.csv')
    filename_wind = resources.files("psrclimate.resources").joinpath(f'{horizon}/vre/wind_hist_profile.csv')
    solar_hist_profile = pd.read_csv(filename_solar)
    wind_hist_profile = pd.read_csv(filename_wind)
    return solar_hist_profile, wind_hist_profile

def get_renewable_scenario(plant_type,model_id,horizon,scen,name_vre):
    filename = resources.files("psrclimate.resources").joinpath(f'{horizon}/vre/{plant_type}_{scen}_{name_vre}.csv')
    plant_scen = pd.read_csv(filename)[model_id].values    
    return plant_scen