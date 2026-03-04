from .config import get_casebasepath
from .resources.loader import get_markov_prob, get_demand, get_renewable_profile, get_renewable_scenario
from .exceptions import PSRClimateError
import os
import pandas as pd
import numpy as np
import math
MAX_ORDER = 6

def get_casebase_horizon():
    #--- Carrega sddp.dat para obter parametros ---
    INITIAL_STAGE = 0
    INITIAL_YEAR = 0
    NUMBER_STAGES = 0
    NUMBER_FORWARD = 0
    NUMBER_BACKWARD = 0
    with open(f'{get_casebasepath()}/sddp.dat', 'r') as f:
        for i, linha in enumerate(f):
            if i == 12:
                INITIAL_STAGE = int(linha.strip()[26:])
            if i == 13:
                INITIAL_YEAR = int(linha.strip()[26:])
            if i == 14:
                NUMBER_STAGES = int(linha.strip()[26:])
            if i == 18:
                NUMBER_FORWARD = int(linha.strip()[26:])
            if i == 19:
                NUMBER_BACKWARD = int(linha.strip()[26:])
    
    return INITIAL_STAGE, INITIAL_YEAR, NUMBER_STAGES, NUMBER_FORWARD, NUMBER_BACKWARD
def get_basecase_systems():
    #--- sistem.dat ---   
    colspecs = [
        (0, 5),    # NUM
        (5, 26),   # NOME
        (26, 29),  # ID
        (29, 33)   # UnM
    ]
    df_system = pd.read_fwf(f'{get_casebasepath()}/sistem.dat',colspecs=colspecs)
    df_system.columns = ['code','name','id','unm']
    return df_system['id'].unique()

def get_month_tables():
    table_months = np.array([31,28,31,30,31,30,31,31,30,31,30,31])*24
    month_initial = np.zeros((13),int)
    for i in range(1,12):
        month_initial[i] = table_months[i-1]+ month_initial[i-1]
    month_initial[12] = 8760
    return table_months, month_initial

def build_transitions(model_id:str, horizon:str, output_path):
    if not os.path.exists(get_casebasepath()):
        raise PSRClimateError(f'The path to the base case could not be accessed')
    
    try:
        os.makedirs(f'{output_path}/',exist_ok=True)
    except Exception as e:
        raise PSRClimateError(f'Could not create the output path {output_path}')         

    files_required = [f'{get_casebasepath()}/sddp.dat']
    for file in files_required:
        if not os.path.exists(file):
            raise PSRClimateError(f'Required file not found {file}')     

    #--- Transicoes P(linha,coluna) = P(linha)->P(coluna) ---
    P = get_markov_prob(model_id,horizon)

    eigvals, eigvecs = np.linalg.eig(P.T)
    stationary = eigvecs[:, np.isclose(eigvals, 1.0)].flatten().real
    stationary = stationary / stationary.sum()

    #--- Carrega horizonte ---
    INITIAL_STAGE, INITIAL_YEAR, NUMBER_STAGES, NUMBER_FORWARD, NUMBER_BACKWARD = get_casebase_horizon()

    cluster_scen = np.full((NUMBER_STAGES,NUMBER_FORWARD),-1)
    #--- Inicializa primeiro ano de forma aleatoria, a partir das probabilidade estacionarias ---
    cluster_scen[0] = np.random.choice(a=[0,1,2], p=stationary,size=NUMBER_FORWARD)
    cluster_scen[1:12] = cluster_scen[0:1] 

    #--- Simula clusters ---
    for istage in range(12,NUMBER_STAGES,12):
        for iscen in range(NUMBER_FORWARD):
            cluster_cur = cluster_scen[istage-1,iscen]
            cluster_next = np.random.choice(a=[0,1,2], p=P[cluster_cur],size=1)
            cluster_scen[istage:min(istage+12,NUMBER_STAGES),iscen] = cluster_next

    #--- Arquivo de saida ---
    fcluster = open(f'{output_path}/clusterme.dat', "wb") 
    #--- Dummy ---
    np.array(4).astype(np.int32).tofile(fcluster)
    #--- Version ---
    np.array(2).astype(np.int32).tofile(fcluster)
    #--- Dummy ---
    np.array(4).astype(np.int32).tofile(fcluster)
    #--- Dummy ---
    np.array(51).astype(np.int32).tofile(fcluster)
    #--- Initial stage ---
    np.array(1).astype(np.int32).tofile(fcluster)
    np.array(NUMBER_STAGES).astype(np.int32).tofile(fcluster)
    np.array(NUMBER_FORWARD).astype(np.int32).tofile(fcluster)
    np.array(1).astype(np.int32).tofile(fcluster)
    #--- Varia por serie ---
    np.array(1).astype(np.int32).tofile(fcluster)
    #--- Varia por patamar ---
    np.array(0).astype(np.int32).tofile(fcluster)
    #--- Varia por hora ---
    np.array(0).astype(np.int32).tofile(fcluster)
    #--- Tipo de estagio ---
    np.array(2).astype(np.int32).tofile(fcluster)
    #--- Mes inicial ---
    np.array(INITIAL_STAGE).astype(np.int32).tofile(fcluster)
    #--- Ano inicial ---
    np.array(INITIAL_YEAR).astype(np.int32).tofile(fcluster)
    #--- Unidade --
    #--- MAXNAME = 12 --
    fcluster.write(b"cluster".ljust(7, b" ")) 
    np.array(12).astype(np.int32).tofile(fcluster)
    #------------------------------------------------
    #--- Preenche mapeamento de horas por estagio ---
    #------------------------------------------------
    np.array(51).astype(np.int32).tofile(fcluster)
    np.array((NUMBER_STAGES - 1 + 2) * 4).astype(np.int32).tofile(fcluster)
    np.array(0).astype(np.int32).tofile(fcluster)
    offset_stage = 1
    lst_offset = [0]
    for istage in range(1,NUMBER_STAGES):
        lst_offset.append(int(offset_stage))
        np.array(offset_stage).astype(np.int32).tofile(fcluster)
        offset_stage += 1
    lst_offset.append(int(offset_stage))
    np.array(offset_stage).astype(np.int32).tofile(fcluster)
    np.array((NUMBER_STAGES - 1 + 2) * 4).astype(np.int32).tofile(fcluster)

    #------------------------
    #--- Preenche agentes ---
    #------------------------
    for iag in range(1):
        np.array(12).astype(np.int32).tofile(fcluster)
        fcluster.write('cluster'.encode().ljust(12, b" ")) 
        np.array(12).astype(np.int32).tofile(fcluster)

    #--- Preenche valores ---
    (cluster_scen+1).reshape(-1).astype(np.float32).tofile(fcluster)
    fcluster.close()
    
    #--- Clona sddp.dat modificando para representar o markov
    with open(f'{get_casebasepath()}/sddp.dat', "r", encoding="iso-8859-1") as f:
        lines = f.readlines()
    
    #--- Muda opcao de vazoes ---
    lines[5] = 'CAUDALES                     4  0=LECT; 1=ARP; 2=HIST; 3=FORW&BACK\n'

    #--- Remove opcoes que serao escritas ---
    lines = [line for line in lines if not line.startswith("INFM")]        
    lines = [line for line in lines if not line.startswith("NCLU")]        
    lines = [line for line in lines if not line.startswith("----------------------------EOF")]        
    lines.append("INFM 3 \n")
    lines.append("NCLU 3 \n")
    lines.append("----------------------------EOF----------------------------\n")
    # 3) Salvar no novo arquivo com o mesmo encoding
    with open(f'{output_path}/sddp.dat', "w", encoding="iso-8859-1") as f:
        f.writelines(lines)

    return cluster_scen
           
def build_inflow(model_id:str, horizon:str, output_path:str, cluster_scen:np.ndarray):
    #--- Carrega horizonte ---
    INITIAL_STAGE, INITIAL_YEAR, NUMBER_STAGES, NUMBER_FORWARD, NUMBER_BACKWARD = get_casebase_horizon()

    #--- Obtem lista de estacoes do caso ---    
    col_widths = [5, 10, 35, 10]
    df_topol = pd.read_fwf(f'{get_casebasepath()}/htopol.dat', widths=col_widths, header=None)
    df_topol.columns = ['seq','code','name','downstream']
    df_topol["name"] = df_topol["name"].str.strip()
    list_stations = df_topol.iloc[:,1].values
    NUMBER_STATIONS = len(list_stations)

    #--- Carrega parametros dos modelos ARp ---
    dict_hparam = {'':'hparam.dat','c1':'hparam1.dat','c2':'hparam2.dat','c3':'hparam3.dat'}
    param_avg = np.zeros((4,12,len(list_stations)))
    param_sd = np.zeros((4,12,len(list_stations)))
    for iscen, scen in enumerate(['','c1','c2','c3']):
        if iscen == 0:
            path_hparam = f'{get_casebasepath()}/'
        else:
            path_hparam = f'{output_path}/'

        filename = f'{path_hparam}{dict_hparam[scen]}'
        if not os.path.exists(filename):
            raise PSRClimateError(f'Required file not found {filename}')        
            
        with open(filename, "rb") as f:
            for istation, code_station in enumerate(list_stations):
                mu_values = np.fromfile(f, dtype=np.float32, count=12)
                std_values = np.fromfile(f, dtype=np.float32, count=12)        
                extra_values = np.fromfile(f, dtype=np.float32, count= (MAX_ORDER + 2)*12)
                muln_values = np.fromfile(f, dtype=np.float32, count=12)
                stdln_values = np.fromfile(f, dtype=np.float32, count=12)

                param_avg[iscen,:,istation] = mu_values
                param_sd[iscen,:,istation] = std_values
    if not os.path.exists(f'{get_casebasepath()}/forw.psr'):
        raise PSRClimateError(f'Required file not found {get_casebasepath()}/forw.psr')        

    fforw_model = open(f'{output_path}/forw.dat', "wb") 
    with open(f'{get_casebasepath()}/forw.psr','rb') as fforw:
        header = np.fromfile(fforw, dtype=np.int32, count=NUMBER_STATIONS*2)
        header.tofile(fforw_model)

        param_sd[param_sd<1e-6] = 1e-6

        for stage in range(-5,NUMBER_STAGES+1):
            iperiod = (stage-INITIAL_STAGE) % 12
            forw_stage = np.fromfile(fforw, dtype=np.float64, count=NUMBER_FORWARD*NUMBER_STATIONS)
            forw_stage = forw_stage.reshape(NUMBER_FORWARD,NUMBER_STATIONS)

            if stage > 0:
                forw_stage = (forw_stage-param_avg[0,iperiod:iperiod+1])/param_sd[0,iperiod:iperiod+1]
                forw_stage = forw_stage*param_sd[cluster_scen[stage-1]+1,iperiod] + param_avg[cluster_scen[stage-1]+1,iperiod]  

                #--- Corrige vazoes negativas ---
                mask_is_zero = forw_stage<0.0
                forw_stage[mask_is_zero] = (param_avg[cluster_scen[stage-1]+1,iperiod]*0.025)[mask_is_zero]

            forw_stage.tofile(fforw_model)
    fforw_model.close()

def build_demand(model_id:str, horizon:str, output_path:str, cluster_scen:np.ndarray):
    #--- Carrega horizonte ---
    INITIAL_STAGE, INITIAL_YEAR, NUMBER_STAGES, NUMBER_FORWARD, NUMBER_BACKWARD = get_casebase_horizon()

    data_factor_demand = np.zeros((3,5,12))
    scen_dem_var = get_demand(model_id, horizon)
    systems = get_basecase_systems()

    available_systems = scen_dem_var['sys'].unique()

    lst_hrload = []
    #--- Ponteiro da demanda para o sistema ---
    ip_demand_sys = []
    for isys, sys in enumerate(systems):
        hrload = pd.read_csv(f'{get_casebasepath()}/hrload{sys}.dat',skiprows=1,skipinitialspace=True)
        hrload = hrload[hrload['!Year']>=INITIAL_YEAR]
        if isys == 0:
            lst_hrload.append(hrload)
        else:
            lst_hrload.append(hrload.iloc[:,3:])
        
        ip_demand_sys += np.repeat(isys,hrload.shape[1]-3).tolist()
        if sys.upper() in available_systems:
            scen_dem_var_sys = scen_dem_var[scen_dem_var['sys']==sys.upper()]
            data_factor_demand[:,isys,:] = 1.0+scen_dem_var_sys.iloc[2:,3:].values
        else:
            data_factor_demand[:,isys,:] = 1.0

    #--- Demanda horaria com todos os agentes ---
    hrload = pd.concat(lst_hrload,axis=1)    
    total_loads = len(hrload.columns[3:])

    #--- Edita cloads ---
    for isys, sys in enumerate(systems):
        with open(f'{get_casebasepath()}/cloads{sys}.dat', "r", encoding="iso-8859-1") as f:
            lines = f.readlines()
        
        #--- Modifica tipos das demandas ---
        for i in np.arange(1,len(lines)):
            if len(lines[i]) > 35:
                line = lines[i]
                lines[i] = line[:34] + '5' + line[35:]

        with open(f'{output_path}/cloads{sys}.dat', "w", encoding="iso-8859-1") as f:            
            f.writelines(lines)
    
    table_months, _= get_month_tables()

    fload_model = open(f'{output_path}/hrloadsce.dat', "wb") 
    #--- Dummy ---
    np.array(4).astype(np.int32).tofile(fload_model)
    #--- Version ---
    np.array(2).astype(np.int32).tofile(fload_model)
    #--- Dummy ---
    np.array(4).astype(np.int32).tofile(fload_model)
    #--- Dummy ---
    np.array(51).astype(np.int32).tofile(fload_model)
    #--- Initial stage ---
    np.array(1).astype(np.int32).tofile(fload_model)
    np.array(NUMBER_STAGES).astype(np.int32).tofile(fload_model)
    np.array(NUMBER_FORWARD).astype(np.int32).tofile(fload_model)
    np.array(total_loads).astype(np.int32).tofile(fload_model)
    #--- Varia por serie ---
    np.array(1).astype(np.int32).tofile(fload_model)
    #--- Varia por patamar ---
    np.array(1).astype(np.int32).tofile(fload_model)
    #--- Varia por hora ---
    np.array(1).astype(np.int32).tofile(fload_model)
    #--- Tipo de estagio ---
    np.array(2).astype(np.int32).tofile(fload_model)
    #--- Mes inicial ---
    np.array(1).astype(np.int32).tofile(fload_model)
    #--- Ano inicial ---
    np.array(INITIAL_YEAR).astype(np.int32).tofile(fload_model)
    #--- Unidade --
    #--- MAXNAME = 12 --
    fload_model.write(b"MW".ljust(7, b" ")) 
    np.array(12).astype(np.int32).tofile(fload_model)
    #------------------------------------------------
    #--- Preenche mapeamento de horas por estagio ---
    #------------------------------------------------
    np.array(51).astype(np.int32).tofile(fload_model)
    np.array((NUMBER_STAGES - 1 + 2) * 4).astype(np.int32).tofile(fload_model)
    np.array(0).astype(np.int32).tofile(fload_model)
    offset_stage = 744
    lst_offset = [0]
    for istage in range(1,NUMBER_STAGES):
        lst_offset.append(int(offset_stage))
        np.array(offset_stage).astype(np.int32).tofile(fload_model)
        offset_stage += table_months[istage % 12]
    lst_offset.append(int(offset_stage))
    np.array(offset_stage).astype(np.int32).tofile(fload_model)
    np.array((NUMBER_STAGES - 1 + 2) * 4).astype(np.int32).tofile(fload_model)

    #------------------------
    #--- Preenche agentes ---
    #------------------------
    for iag in range(total_loads):
        agent = hrload.columns[3+iag]
        np.array(12).astype(np.int32).tofile(fload_model)
        fload_model.write(agent.encode().ljust(12, b" ")) 
        np.array(12).astype(np.int32).tofile(fload_model)

    #--- Preenche valores ---
    for istage in range(NUMBER_STAGES):
        iperiod = (istage+1-INITIAL_STAGE) % 12
        range_stage = slice(lst_offset[istage], lst_offset[istage+1])
        hr_stage = hrload.iloc[range_stage,3:].values
        for iscen in range(NUMBER_FORWARD):
            cluster_cur = cluster_scen[istage,iscen]
            factor_stage = data_factor_demand[cluster_cur,ip_demand_sys,iperiod]
            (hr_stage*factor_stage).astype(np.float32).tofile(fload_model)

    fload_model.close()

def build_renewable(model_id:str, horizon:str, output_path:str, cluster_scen:np.ndarray):
    #--- Carrega horizonte ---
    INITIAL_STAGE, INITIAL_YEAR, NUMBER_STAGES, NUMBER_FORWARD, NUMBER_BACKWARD = get_casebase_horizon()
    #--- Carrega metadata de VRE ---
    with open(f'{get_casebasepath()}/gndheader.dat', "rb") as f:
        number_vre = np.fromfile(f, dtype=np.int32, count=1)[0]
        total_stages = np.fromfile(f, dtype=np.int32, count=1)[0]
        total_scenarios = np.fromfile(f, dtype=np.int32, count=1)[0]
        total_openings = np.fromfile(f, dtype=np.int32, count=1)[0]
        total_blocks = np.fromfile(f, dtype=np.int32, count=1)[0]
        initial_period = np.fromfile(f, dtype=np.int32, count=1)[0]
        #np.fromfile(f, dtype=np.int32, count=5)
        
        code_vre = np.fromfile(f, dtype=np.int32, count=number_vre)    
    #--- Carrega header do hgndhr ---
    df_vre_header = pd.read_csv(f'{get_casebasepath()}/hgndhr.dat',nrows=2,header=None)     
    code_vre_hist = df_vre_header.iloc[0,1:].astype(int).values
    name_vre_hist = df_vre_header.iloc[1,1:].values
    
    #--- Calcula perfil historico para referencia ---
    solar_hist_profile, wind_hist_profile = get_renewable_profile(horizon)

    list_solar_profile = solar_hist_profile.columns
    list_wind_profile = wind_hist_profile.columns
    param_vre_factor = np.full((3,12,number_vre),1.0)
    for ivre, name_vre in enumerate(name_vre_hist):
        i_in_gndforh = np.where(code_vre==code_vre_hist[ivre])[0]
        if len(i_in_gndforh) == 0:
            continue
        i_in_gndforh = i_in_gndforh[0]

        if name_vre in list_solar_profile:
            vre_profile = solar_hist_profile[name_vre].values
            for iscen, scen in enumerate(['C1','C2','C3']):
                vre_scen = get_renewable_scenario("solar",model_id,horizon,scen,name_vre)
                if len(np.where(np.isnan(vre_scen))[0]) == 0:
                    vre_factor = vre_scen/vre_profile
                else:
                    vre_factor = np.repeat(1.0,12)            
                param_vre_factor[iscen,:,i_in_gndforh] = vre_factor
        elif name_vre in list_wind_profile:
            vre_profile = wind_hist_profile[name_vre].values
            for iscen, scen in enumerate(['C1','C2','C3']):
                vre_scen = get_renewable_scenario("wind",model_id,horizon,scen,name_vre)
                if len(np.where(np.isnan(vre_scen))[0]) == 0:
                    vre_factor = vre_scen/vre_profile
                    #--- Ajusta fatores negativos ---
                    if np.min(vre_factor) < 0.001:
                        vre_factor[vre_factor<0.001] = np.nan
                        vre_factor[np.isnan(vre_factor)] = np.nanmin(vre_factor)
                        #--- Se todos forem nan, seta default ---
                        vre_factor[np.isnan(vre_factor)] = 1.0
                else:
                    vre_factor = np.repeat(1.0,12)            
                param_vre_factor[iscen,:,i_in_gndforh] = vre_factor

    _, month_initial = get_month_tables()

    #--- Aplica distorcao aos cenarios de renovaveis ---
    number_full_years = math.ceil(NUMBER_STAGES/12)
    fgnd_model = open(f'{output_path}/gndforh.dat', "wb") 
    with open(f'{get_casebasepath()}/gndforh.dat','rb') as fgnd:
        for iyear in range(0,number_full_years):
            istage = iyear*12
            for iscen in range(NUMBER_FORWARD):
                renew = np.fromfile(fgnd, dtype=np.float32, count=8760*number_vre).reshape(8760,number_vre)
                cluster_cur = cluster_scen[istage,iscen]
                for iperiod in range(12):
                    range_per = slice(month_initial[iperiod], month_initial[iperiod + 1])
                    renew[range_per] = renew[range_per] * param_vre_factor[cluster_cur:cluster_cur+1,iperiod]            
                renew.tofile(fgnd_model)              

    fgnd_model.close()
