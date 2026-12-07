import csv
from pathlib import Path

# Dades d'entrada verificades (Fase 1)
n_lluminaries = 1250
p_inicial_w = 60.0
p_final_w = 18.0
hores_anuals = 4000  # Valor de referència simulat per a zones comunes d'hotel (TER030 Anexo II)
preu_cae_eur_mwh = 115.0  # Valoració econòmica orientativa (€/MWh)

# Càlculs deterministes
p_inicial_kw = (n_lluminaries * p_inicial_w) / 1000.0
p_final_kw = (n_lluminaries * p_final_w) / 1000.0
delta_p_kw = p_inicial_kw - p_final_kw

estalvi_kwh_any = delta_p_kw * hores_anuals
estalvi_mwh_any = estalvi_kwh_any / 1000.0
valoracio_eur = estalvi_mwh_any * preu_cae_eur_mwh

out_path = Path(r"C:\Users\usuario\.gemini\antigravity\scratch\oficina-tecnica-caes\03-outputs\calcul-estalvi-TER030.csv")
out_path.parent.mkdir(parents=True, exist_ok=True)

rows = [
    ["SECCIÓ", "CONCEPTE", "VALOR", "UNITATS", "FONT DOCUMENTAL"],
    ["1. Dades d'entrada", "Nombre de lluminàries", n_lluminaries, "u", "inventari_inicial.xlsx / factura_instaladora.pdf, pàg. 2"],
    ["1. Dades d'entrada", "Potència unitària inicial", p_inicial_w, "W", "inventari_inicial.xlsx, full 1"],
    ["1. Dades d'entrada", "Potència unitària final", p_final_w, "W", "datasheet_EcoLed_Pro_18W.pdf, pàg. 1"],
    ["2. Coeficients MITECO", "Hores anuals funcionament (simulat TER030)", hores_anuals, "h/any", "Ficha TER030_Anexo II.pdf"],
    ["3. Resultats", "Potència total inicial (Pi)", f"{p_inicial_kw:.2f}", "kW", "Calculat"],
    ["3. Resultats", "Potència total final (Pf)", f"{p_final_kw:.2f}", "kW", "Calculat"],
    ["3. Resultats", "Reducció de potència (Delta P)", f"{delta_p_kw:.2f}", "kW", "Calculat"],
    ["3. Resultats", "Estalvi energètic anual", f"{estalvi_kwh_any:.2f}", "kWh/any", "Calculat"],
    ["3. Resultats", "Estalvi energètic anual", f"{estalvi_mwh_any:.2f}", "MWh/any", "Calculat"],
    ["4. Valoració econòmica", "Preu orientatiu CAE", f"{preu_cae_eur_mwh:.2f}", "EUR/MWh", "Referència mercat"],
    ["4. Valoració econòmica", "Valoració total estimada", f"{valoracio_eur:.2f}", "EUR", "Calculat"],
]

with out_path.open("w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f, delimiter=";")
    writer.writerows(rows)

print(f"Pi={p_inicial_kw:.2f} kW | Pf={p_final_kw:.2f} kW | DeltaP={delta_p_kw:.2f} kW | Estalvi={estalvi_kwh_any:.2f} kWh/any ({estalvi_mwh_any:.2f} MWh/any) | Valoració={valoracio_eur:.2f} EUR")
