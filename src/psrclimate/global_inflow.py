import numpy as np
import pandas as pd
from .exceptions import PSRClimateError

_list_stations:list = None
_data_inflow:pd.DataFrame = None
_data_inflow_inc:pd.DataFrame = None
_ip_variables:list = None
_ip_regressors:list = None
_models_lasso:dict = None
_mN_to_I:np.ndarray = None

def set_global_inflow(list_stations:list, data_inflow:pd.DataFrame, data_inflow_inc:pd.DataFrame, ip_variables:list, ip_regressors:list, models_lasso,mN_to_I:np.ndarray):
    global _list_stations, _data_inflow, _data_inflow_inc, _ip_variables, _ip_regressors, _models_lasso, _mN_to_I
    _list_stations = list_stations
    _data_inflow = data_inflow
    _data_inflow_inc = data_inflow_inc
    _ip_variables = ip_variables
    _ip_regressors = ip_regressors
    _models_lasso = models_lasso
    _mN_to_I = mN_to_I

def get_global_inflow():
    if _list_stations is None:
        raise PSRClimateError(
            "ARp variables not set. Call psrclimate.prepare_arp() first."
        )

    return _list_stations, _data_inflow, _data_inflow_inc, _ip_variables, _ip_regressors, _models_lasso, _mN_to_I
