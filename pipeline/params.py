"""Technology & policy parameters. Costs: PyPSA technology-data (DEA/Lazard/ATB-derived), EUR(2025)->USD at FX below.
Lifecycle GHG: IPCC AR5 WGIII Annex III medians (gCO2e/kWh); Li-ion battery cradle-to-gate 60-120 kgCO2e/kWh (Kallitsis et al. 2024)."""
import pandas as pd, os
D=os.path.expanduser("~/data")
FX=1.10   # USD per EUR (assumption, stated in methodology)
DISCOUNT=0.07  # real discount rate (assumption; sensitivity in UI)
def costs(year):
  c=pd.read_csv(f"{D}/costs_{year}.csv")
  return lambda t,p: float(c[(c.technology==t)&(c.parameter==p)].value.iloc[0])
def crf(r,n): return r/(1-(1+r)**-n)
GAS_USD_MMBTU=3.15   # ERCOT weighted delivered gas cost 2025, EIA-923 via PUDL
COAL_USD_MMBTU=1.93
MMBTU_PER_MWH=3.412142
LCA_G_PER_KWH={'solar':48,'wind':11,'nuclear':12,'CCGT':490,'coal':820}   # IPCC AR5 medians
GAS_COMBUSTION_T_PER_MWHTH=0.198   # PyPSA technology-data stoichiometric
COAL_COMBUSTION_T_PER_MWHTH=0.3361
BATTERY_KG_PER_KWH=90   # midpoint of 60-120 (Kallitsis et al. 2024, J. Cleaner Production 449)
def tech(year, r=DISCOUNT):
  g=costs(year); T={}
  def ann(inv,fom_pct,life): return inv*FX*1000*(crf(r,life)+fom_pct/100)   # USD/MW-yr
  gas_th=GAS_USD_MMBTU*MMBTU_PER_MWH
  # upstream gas-supply-chain emissions implied by IPCC NGCC 490 g/kWh minus combustion at 58% efficiency
  ccgt_direct=GAS_COMBUSTION_T_PER_MWHTH/0.58
  upstream_per_mwhth=(0.490-ccgt_direct)*0.58
  for k,(name,cf_key) in {'solar':('solar-utility','solar'),'wind':('onwind','wind')}.items():
    T[k]=dict(fixed=ann(g(name,'investment'),g(name,'FOM'),g(name,'lifetime')),capex=g(name,'investment')*FX*1000,life=g(name,'lifetime'),vom=1.0,
              direct=0,upstream=0)
  for k in ['CCGT','OCGT']:
    eff=g(k,'efficiency')
    T[k]=dict(fixed=ann(g(k,'investment'),g(k,'FOM'),g(k,'lifetime')),capex=g(k,'investment')*FX*1000,life=g(k,'lifetime'),
              vom=g(k,'VOM')*FX+gas_th/eff,direct=GAS_COMBUSTION_T_PER_MWHTH/eff,upstream=upstream_per_mwhth/eff,eff=eff)
  eff=g('nuclear','efficiency')
  T['nuclear']=dict(fixed=ann(g('nuclear','investment'),g('nuclear','FOM'),g('nuclear','lifetime')),capex=g('nuclear','investment')*FX*1000,life=g('nuclear','lifetime'),
                    vom=g('nuclear','VOM')*FX+g('nuclear','fuel')*FX/eff,direct=0,upstream=LCA_G_PER_KWH['nuclear']/1000)
  T['bat_P']=dict(fixed=ann(g('battery inverter','investment'),g('battery inverter','FOM'),g('battery inverter','lifetime')),capex=g('battery inverter','investment')*FX*1000,life=g('battery inverter','lifetime'))
  T['bat_E']=dict(fixed=ann(g('battery storage','investment'),0,g('battery storage','lifetime')),capex=g('battery storage','investment')*FX*1000,life=g('battery storage','lifetime'))
  T['bat_eff']=g('battery inverter','efficiency')
  # existing-fleet variable costs
  T['coal']=dict(vom=g('coal','VOM')*FX+COAL_USD_MMBTU*MMBTU_PER_MWH/g('coal','efficiency'),direct=COAL_COMBUSTION_T_PER_MWHTH/g('coal','efficiency'),
                 upstream=max(0.820-COAL_COMBUSTION_T_PER_MWHTH/g('coal','efficiency'),0),fom=g('coal','FOM')/100*g('coal','investment')*FX*1000)
  T['gas_steam']=dict(vom=6*FX+gas_th/0.33,direct=GAS_COMBUSTION_T_PER_MWHTH/0.33,upstream=upstream_per_mwhth/0.33)
  # embodied carbon (tCO2e per MW for gen; per MWh for battery energy)
  CF_REF={'solar':0.29,'wind':0.34}   # ERCOT observed 2023-2025 average CFs (this pipeline)
  for k in ['solar','wind']:
    T[k]['embodied_t_per_mw']=LCA_G_PER_KWH[k]/1e6*1000*8760*CF_REF[k]*T[k]['life']*1000/1000
  T['bat_E']['embodied_t_per_mwh']=BATTERY_KG_PER_KWH
  T['CCGT']['embodied_t_per_mw']=0; T['OCGT']['embodied_t_per_mw']=0; T['nuclear']['embodied_t_per_mw']=0
  # demand-side
  T['DR_fixed']=0.4*T['OCGT']['fixed']   # Brattle 2023: VPP net cost ~40% of a gas peaker's
  T['EE_cost_per_mwh']=50.0   # LBNL 2018 program-admin cost 25 $/MWh x2 for participant cost (assumption)
  return T
if __name__=='__main__':
  import json; print(json.dumps(tech(2030),indent=1))
