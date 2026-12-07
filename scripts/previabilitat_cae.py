import argparse

def avaluar_rendibilitat(
    estalvi_kwh_any: float,
    preu_eur_mwh: float = 115.0,
    cost_enginyeria: float = 1200.0,
    cost_verificador_enac: float = 1500.0,
    comissio_delegat_pct: float = 15.0,
) -> dict:
    """Calcula la rendibilitat neta d'un expedient CAE en fase de pre-viabilitat."""
    mwh_any = estalvi_kwh_any / 1000.0
    valor_brut = mwh_any * preu_eur_mwh
    comissio_delegat = valor_brut * (comissio_delegat_pct / 100.0)
    costos_totals = cost_enginyeria + cost_verificador_enac + comissio_delegat
    benefici_net = valor_brut - costos_totals
    marge_pct = (benefici_net / valor_brut * 100.0) if valor_brut > 0 else 0.0

    if benefici_net <= 0:
        veredicte = "NO-GO (NO RENDIBLE)"
    elif marge_pct < 20.0:
        veredicte = "REVISAR (MARGE JUST)"
    else:
        veredicte = "GO (RENDIBLE)"

    return {
        "mwh_any": mwh_any,
        "valor_brut": valor_brut,
        "costos_totals": costos_totals,
        "benefici_net": benefici_net,
        "marge_pct": marge_pct,
        "veredicte": veredicte,
    }

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Avaluació de pre-viabilitat i rendibilitat CAE (Pas 1)")
    parser.add_argument("--kwh", type=float, required=True, help="Estalvi estimat en kWh/any")
    parser.add_argument("--preu", type=float, default=115.0, help="Preu mercat CAE en EUR/MWh")
    parser.add_argument("--eng", type=float, default=1200.0, help="Cost enginyeria en EUR")
    parser.add_argument("--enac", type=float, default=1500.0, help="Cost verificador ENAC en EUR")
    parser.add_argument("--delegat", type=float, default=15.0, help="Comissió Subjecte Delegat en percentatge")
    args = parser.parse_args()

    res = avaluar_rendibilitat(args.kwh, args.preu, args.eng, args.enac, args.delegat)
    print(f"Estalvi: {res['mwh_any']:.2f} MWh/any")
    print(f"Valor Brut CAE: {res['valor_brut']:.2f} EUR")
    print(f"Costos Totals (Enginyeria + ENAC + Delegat): {res['costos_totals']:.2f} EUR")
    print(f"Benefici Net estimat: {res['benefici_net']:.2f} EUR ({res['marge_pct']:.1f}%)")
    print(f"VEREDICTE: {res['veredicte']}")
