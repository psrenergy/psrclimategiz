from .config import get_casebasepath
from .resources.loader import get_available_inflow_stations, get_inflow_station
from .global_inflow import set_global_inflow, get_global_inflow
from .exceptions import PSRClimateError
import os
import pandas as pd
import numpy as np
import warnings
from sklearn.linear_model import LassoCV
from sklearn.metrics import mean_squared_error

def propagate_incidences(matrix):
    N = len(matrix)    
    def dfs(source, target):
        if matrix[source, target] == 1:
            return
        matrix[source, target] = 1
        for i in range(N):
            if matrix[target, i] == 1:
                dfs(source, i)
    for i in range(N):
        for j in range(N):
            if matrix[i, j] == 1:
                for k in range(N):
                    if matrix[k, i] == 1:
                        dfs(k, j)
    return matrix

def apply_distortion(output_path, scen_id, list_stations, data_factors):
    MAX_ORDER = 6
    dict_hparam = {'C1':'hparam1.dat','C2':'hparam2.dat','C3':'hparam3.dat'}

    fparam = open(f'{output_path}/{dict_hparam[scen_id]}', "wb") 
    with open(f'{get_casebasepath()}/hparam.dat', "rb") as f:
        for istation, code_station in enumerate(list_stations):
            mu_values = np.fromfile(f, dtype=np.float32, count=12)
            std_values = np.fromfile(f, dtype=np.float32, count=12)        
            extra_values = np.fromfile(f, dtype=np.float32, count= (MAX_ORDER + 2)*12)
            muln_values = np.fromfile(f, dtype=np.float32, count=12)
            stdln_values = np.fromfile(f, dtype=np.float32, count=12)
            mu_values = (mu_values*data_factors[:,istation]).astype(np.float32)
            std_values = (std_values*data_factors[:,istation]).astype(np.float32)

            mu_values.tofile(fparam)
            std_values.tofile(fparam)
            extra_values.tofile(fparam)
            muln_values.tofile(fparam)
            stdln_values.tofile(fparam)

    fparam.close()

def inflow_regression(data, ip_variables, ip_regressors):
    results = {}
    warnings.filterwarnings("ignore", category=UserWarning)
    X = data[:, ip_regressors]    
    for var_idx in ip_variables:
            y = data[:, var_idx]
            lasso = LassoCV(cv=5, random_state=0,max_iter=1500,fit_intercept=False).fit(X, y)
            results[var_idx] = lasso
    warnings.filterwarnings("default", category=UserWarning)
    return results


def prepare_arp(horizon:str):
    if not os.path.exists(get_casebasepath()):
        raise PSRClimateError(f'The path to the base case could not be accessed')

    files_required = [f'{get_casebasepath()}/sddp.dat',f'{get_casebasepath()}/hparam.dat',f'{get_casebasepath()}/hinflw.dat',f'{get_casebasepath()}/htopol.dat',f'{get_casebasepath()}/sistem.dat']
    for file in files_required:
        if not os.path.exists(file):
            raise PSRClimateError(f'Required file not found {file}')        
    
    #--- sistem.dat ---   
    colspecs = [
        (0, 5),    # NUM
        (5, 26),   # NOME
        (26, 29),  # ID
        (29, 33)   # UnM
    ]
    df_system = pd.read_fwf(f'{get_casebasepath()}/sistem.dat',colspecs=colspecs)
    df_system.columns = ['code','name','id','unm']
    df_system["name"] = df_system["name"].str.strip()

    #--- htopol.dat ---    
    col_widths = [5, 10, 35, 10]
    df_topol = pd.read_fwf(f'{get_casebasepath()}/htopol.dat', widths=col_widths, header=None)
    df_topol.columns = ['seq','code','name','downstream']
    df_topol["name"] = df_topol["name"].str.strip()
    codes_stations = df_topol.iloc[:,1].values
    codes_jus = df_topol.iloc[:,3].values
    ip_station_down = np.full((df_topol.shape[0]),-1)

    nstations = df_topol.shape[0]
    for istation, code_jus in enumerate(codes_jus):
        if code_jus > 0:
            ind_mon = np.where(codes_stations==code_jus)[0][0]
            ip_station_down[istation] = ind_mon

    mI_to_N= np.zeros((nstations,nstations)).astype(int)
    mI_to_N[np.arange(nstations),np.arange(nstations)] = 1
    mI_to_N[np.where(ip_station_down>=0),ip_station_down[np.where(ip_station_down>=0)]] = 1
    mI_to_N = propagate_incidences(mI_to_N)
    mN_to_I = np.linalg.inv(mI_to_N)

    #--- chidro ---
    colspecs = [
        (0, 4),    # NUM
        (5, 17),   # NOME
        (18, 22)   # PV
    ]
    for sys in df_system['id'].values:
        filename = f'{get_casebasepath()}/chidro{sys}.dat'
        if os.path.exists(filename):
            df_hydro = pd.read_fwf(filename,colspecs=colspecs)    
            df_hydro.columns = ['code','name','station']
            df_hydro["name"] = df_hydro["name"].str.strip()
            df_hydro["system"] = sys.upper()

    #--- hinflw.dat
    filename = f'{get_casebasepath()}/hinflw.dat'
    with open(filename, "r") as f:
        first_line = f.readline()
    line_len = len(first_line.rstrip("\n"))
    # Primeira coluna: 7 caracteres (data)
    colspecs = [(0, 7)]
    # Demais colunas: blocos de 7 caracteres
    initial_col = 7
    while initial_col < line_len:
        colspecs.append((initial_col, initial_col + 7))
        initial_col += 7
    # Ler arquivo
    df_hinflw = pd.read_fwf(
        filename,
        colspecs=colspecs
    )
    dt = pd.to_datetime(df_hinflw.iloc[:, 0], format="%m/%Y")
    df_hinflw = df_hinflw[(dt.dt.year>=1981) & (dt.dt.year<=2014)]
    df_hinflw = df_hinflw.iloc[:,1:]    
    list_stations = df_hinflw.columns.astype(int)

    #--- Verifica estacoes que nao estao representadas diretamente no GCM --
    ip_variables = []
    ip_regressors = []
    list_stations_gcm = get_available_inflow_stations(horizon)    
    for istation, code_station in enumerate(list_stations):
        if code_station not in list_stations_gcm:
            ip_variables.append(istation)
        else:    
            ip_regressors.append(istation)

    #--- Obtem incremental ---
    data_inflow = df_hinflw.to_numpy()
    data_inflow_inc = data_inflow @ mN_to_I
    #--- Remove sazonalidade ---
    data_avg = np.mean(data_inflow,axis=0,keepdims=True)
    data_std = np.std(data_inflow,axis=0,keepdims=True)
    data_std[data_std<1e-6] = 1.0
    data_inflow_norm = (data_inflow-data_avg)/data_std
    
    models_lasso = inflow_regression(data_inflow_norm, ip_variables, ip_regressors)
    
    #--- Armazena globais para uso posterior ---
    set_global_inflow(list_stations, data_inflow, data_inflow_inc,ip_variables,ip_regressors,models_lasso,mN_to_I)

def build_arp(model_id:str, horizon:str, output_path):
    try:
        os.makedirs(f'{output_path}/',exist_ok=True)
    except Exception as e:
        raise PSRClimateError(f'Could not create the output path {output_path}')         

    list_stations, data_inflow, data_inflow_inc, ip_variables, ip_regressors, models_lasso, mN_to_I = get_global_inflow()        

    number_years = data_inflow.shape[0]//12
    data_scenarios = np.zeros((5,12,data_inflow.shape[1]))
    for istation,code_station in enumerate(list_stations):
        if istation in ip_regressors:
            df_ssp245 = get_inflow_station(horizon, "SSP245", code_station)
            df_ssp585 =  get_inflow_station(horizon, "SSP585", code_station)
            df_C1 =  get_inflow_station(horizon, "C1", code_station)
            df_C2 =  get_inflow_station(horizon, "C2", code_station)
            df_C3 =  get_inflow_station(horizon, "C3", code_station)
            data_scenarios[0,:,istation] = df_ssp245[model_id].values
            data_scenarios[1,:,istation] = df_ssp585[model_id].values
            data_scenarios[2,:,istation] = df_C1[model_id].values
            data_scenarios[3,:,istation] = df_C2[model_id].values
            data_scenarios[4,:,istation] = df_C3[model_id].values

    #--- Calcula cenarios das variaveis ---
    for istation in ip_variables:
        for iscen in range(5):
            X = data_scenarios[iscen]
            X = X[:,ip_regressors]
            Y = models_lasso[istation].predict(X)
            data_scenarios[iscen,:,istation] = Y    

    scen_labels = ['SSP245','SSP585','C1','C2','C3']
    data_avg_inc = np.mean(data_inflow_inc.reshape(-1,12,data_inflow_inc.shape[1]),axis=0)
    data_avg_year_inc = np.mean(data_inflow_inc,axis=0)
    for iscen in range(2,5):  
        data_scen_inflow = np.tile( data_scenarios[iscen],reps=(number_years,1))*data_inflow
        data_scen_inflow = data_scen_inflow @ mN_to_I
        data_avg_scen = np.mean(data_scen_inflow.reshape(-1,12,data_scen_inflow.shape[1]),axis=0)
        data_avg_scen = np.divide(data_avg_scen,data_avg_inc, out=np.zeros_like(data_avg_scen),where=data_avg_inc != 0)

        data_avg_year_scen = np.mean(data_scen_inflow,axis=0)
        data_avg_year_scen = np.divide(data_avg_year_scen,data_avg_year_inc, out=np.zeros_like(data_avg_year_scen),where=data_avg_year_inc != 0)

        #--- Identifica postos com variacoes consideradas invalidas ---
        ind_invalid = np.where((data_avg_year_scen<0.20) | (data_avg_year_scen>1.80))[0]
        data_avg_year_scen[ind_invalid] = 1.0

        #--- Identifica postos com fatores por periodo invalido ---
        ind_invalid = np.where((np.min(data_avg_scen,axis=0) < 0.2) | (np.max(data_avg_scen,axis=0) > 1.8))[0]
        data_avg_scen[:,ind_invalid] = data_avg_year_scen[ind_invalid].reshape(1,-1)

        data_avg_scen[np.isnan(data_avg_scen)] = 1.0
        apply_distortion(output_path,scen_labels[iscen], list_stations, data_avg_scen)

    