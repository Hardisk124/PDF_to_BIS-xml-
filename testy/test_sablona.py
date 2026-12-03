"""Test citania faktury podla pevneho vzoru nad skutocnymi PDF.

Beha nad suborami v priecinku vstup/. Ked tam ziadne nie su, test sa preskoci.
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from faktury.config import Config, Nastavenia, Peppol
from faktury.pipeline import spracuj_subor
from faktury.sablona import _psc_a_mesto, precitaj
from faktury.ubl import cislo

CFG = Config(
    peppol=Peppol(moj_endpoint_scheme="0158", odberatel_endpoint_scheme="0158"),
    nastavenia=Nastavenia(),
)

# Co musi sediet na kazdej fakture tohto vzoru, nezavisle od konkretneho dokladu.
POVINNE_POLIA = [
    "cislo_faktury", "datum_vystavenia", "datum_splatnosti", "datum_dodania",
    "iban", "bic", "sposob_uhrady", "suma_bez_dph", "suma_dph", "suma_s_dph", "na_uhradu",
]
POVINNE_DODAVATEL = ["nazov", "ico", "dic", "ic_dph", "ulica", "mesto", "psc", "krajina"]
# ICO nie je povinne, zahranicny odberatel ho nema (faktura 781). Kde ma byt, overi ho OCAKAVANE.
POVINNE_ODBERATEL = ["nazov", "ic_dph", "ulica", "mesto", "psc", "krajina"]

# Presne hodnoty odpisane z papierovych faktur. Kontrola vnutornej konzistencie
# by nezachytila, keby sa napriklad ulica a mesto prehodili, preto su tu aj tieto.
OCAKAVANE = {
    "fa0%.pdf": {
        "cislo_faktury": "V26/0049",
        "datum_vystavenia": "30.01.2026",
        "datum_splatnosti": "01.03.2026",
        "datum_dodania": "29.01.2026",
        "iban": "SK0575000000004005114339",
        "bic": "CEKOSKBX",
        "sposob_uhrady": "PP",
        "suma_bez_dph": "6724.80",
        "suma_dph": "0.00",
        "na_uhradu": "6724.80",
        "pocet_riadkov": 10,
        "dodavatel": ("GRIMMEL, s.r.o.", "36787965", "SK2022389633", "Obuvnícka 3", "Prievidza", "97101", "SK"),
        "odberatel": ("Dopcon s.r.o", "27966283", "CZ27966283", "Chebská 53", "Sokolov", "35601", "CZ"),
        "prvy_riadok": ("25.502", "t", "20.00", "510.04", "0"),
    },
    "fa23%.pdf": {
        "cislo_faktury": "V25/0770",
        "datum_vystavenia": "14.08.2025",
        "datum_splatnosti": "13.09.2025",
        "datum_dodania": "14.08.2025",
        "iban": "SK0575000000004005114339",
        "bic": "CEKOSKBX",
        "sposob_uhrady": "PP",
        "suma_bez_dph": "6344.64",
        "suma_dph": "1459.27",
        "na_uhradu": "7803.91",
        "pocet_riadkov": 11,
        "dodavatel": ("GRIMMEL, s.r.o.", "36787965", "SK2022389633", "Obuvnícka 3", "Prievidza", "97101", "SK"),
        "odberatel": ("ARIMEX Bratislava spol. s r.o.", "31325076", "SK2020335581",
                      "Vajnorská 100/A", "Bratislava", "83104", "SK"),
        "prvy_riadok": ("25.040", "t", "21.00", "525.84", "23"),
    },
    # Zahranicny odberatel: nazov na dvoch riadkoch, stvorciferne madarske PSC, bez ICO.
    "781.pdf": {
        "cislo_faktury": "V26/0781",
        "datum_vystavenia": "21.10.2026",
        "datum_splatnosti": "05.12.2026",
        "datum_dodania": "16.10.2026",
        "iban": "SK0575000000004005114339",
        "bic": "CEKOSKBX",
        "sposob_uhrady": "PP",
        "suma_bez_dph": "2570.92",
        "suma_dph": "0.00",
        "na_uhradu": "2570.92",
        "pocet_riadkov": 3,
        "dodavatel": ("GRIMMEL, s.r.o.", "36787965", "SK2022389633", "Obuvnícka 3", "Prievidza", "97101", "SK"),
        "odberatel": ("TECHNO-DRUCK Fuvarozó és Fuvarzervezö Kft.", None, "HU10577965",
                      "Vásárhelyi út. 74", "OROSHÁZA", "5900", "HU"),
        "prvy_riadok": ("23.280", "t", "39.50", "919.56", "0"),
    },
    # Preprava bez mnozstva a jednotkovej ceny (len suma 1 970.00) a palivovy priplatok
    # 1 970.00 x 0.080% = 157.60. Tisice su oddelene medzerou, "1" presahuje do stlpca popisu.
    "0959.pdf": {
        "cislo_faktury": "V26/0959",
        "datum_vystavenia": "26.11.2026",
        "datum_splatnosti": "26.12.2026",
        "datum_dodania": "26.11.2026",
        "iban": "SK0575000000004005114339",
        "bic": "CEKOSKBX",
        "sposob_uhrady": "PP",
        "suma_bez_dph": "2127.60",
        "suma_dph": "489.35",
        "na_uhradu": "2616.95",
        "pocet_riadkov": 2,
        "dodavatel": ("GRIMMEL, s.r.o.", "36787965", "SK2022389633", "Obuvnícka 3", "Prievidza", "97101", "SK"),
        "odberatel": ("ZEOCEM s.r.o.", "36457728", "SK2020000785", "Prešovská 282/1", "Bystré", "09434", "SK"),
        "prvy_riadok": ("1", None, "1970.00", "1970.00", "23"),
        "druhy_riadok": ("0.080", "%", "1970.00", "157.60", "23"),
        "nazvy": ("Bystré /SK/ - Kruft /DE/ voz. RZ878FR dňa 24.11.2026 , obj. č. VO 2022603444",
                  "palivovy priplatok"),
    },
}
POLIA_STRANY = ("nazov", "ico", "ic_dph", "ulica", "mesto", "psc", "krajina")
POLIA_RIADKU = ("mnozstvo", "jednotka", "jednotkova_cena", "suma_bez_dph", "sadzba_dph")


def skontroluj_golden(cesta: Path, fa) -> list[str]:
    """Porovna precitane hodnoty s tym, co je na papierovej fakture."""
    ocakavane = OCAKAVANE.get(cesta.name)
    if not ocakavane:
        return []

    chyby = []
    for pole in ("cislo_faktury", "datum_vystavenia", "datum_splatnosti", "datum_dodania",
                 "iban", "bic", "sposob_uhrady", "suma_bez_dph", "suma_dph", "na_uhradu"):
        skutocne = getattr(fa, pole)
        if skutocne != ocakavane[pole]:
            chyby.append(f"{pole}: precitane {skutocne!r}, ocakavane {ocakavane[pole]!r}")

    if len(fa.riadky) != ocakavane["pocet_riadkov"]:
        chyby.append(f"pocet riadkov {len(fa.riadky)}, ocakavany {ocakavane['pocet_riadkov']}")

    for kto, ocakavana_strana in (("dodavatel", ocakavane["dodavatel"]),
                                  ("odberatel", ocakavane["odberatel"])):
        strana = getattr(fa, kto)
        for pole, hodnota in zip(POLIA_STRANY, ocakavana_strana):
            if getattr(strana, pole) != hodnota:
                chyby.append(f"{kto}.{pole}: precitane {getattr(strana, pole)!r}, ocakavane {hodnota!r}")

    for index, kluc in enumerate(("prvy_riadok", "druhy_riadok")):
        if kluc not in ocakavane or len(fa.riadky) <= index:
            continue
        for pole, hodnota in zip(POLIA_RIADKU, ocakavane[kluc]):
            if getattr(fa.riadky[index], pole) != hodnota:
                chyby.append(f"riadok {index + 1} {pole}: precitane {getattr(fa.riadky[index], pole)!r}, "
                             f"ocakavane {hodnota!r}")
    for index, nazov in enumerate(ocakavane.get("nazvy", ())):
        if index < len(fa.riadky) and fa.riadky[index].nazov != nazov:
            chyby.append(f"riadok {index + 1} nazov: precitane {fa.riadky[index].nazov!r}, ocakavane {nazov!r}")

    return chyby


def skontroluj_fakturu(cesta: Path) -> list[str]:
    fa = precitaj(cesta)
    chyby: list[str] = skontroluj_golden(cesta, fa)

    for pole in POVINNE_POLIA:
        if not getattr(fa, pole):
            chyby.append(f"chyba pole {pole}")
    for pole in POVINNE_DODAVATEL:
        if not getattr(fa.dodavatel, pole):
            chyby.append(f"dodavatel nema {pole}")
    for pole in POVINNE_ODBERATEL:
        if not getattr(fa.odberatel, pole):
            chyby.append(f"odberatel nema {pole}")

    if not fa.riadky:
        chyby.append("ziadne riadky")
        return chyby

    # Sucet riadkov sa musi presne rovnat zakladu dane uvedenemu na fakture.
    sucet = sum((cislo(r.suma_bez_dph) or Decimal(0)) for r in fa.riadky)
    zaklad = cislo(fa.suma_bez_dph) or Decimal(0)
    if abs(sucet - zaklad) > Decimal("0.01"):
        chyby.append(f"sucet riadkov {sucet} sa nerovna zakladu dane {zaklad}")

    # Kazdy riadok musi mat mnozstvo, cenu aj sumu a musia si navzajom zodpovedat.
    for r in fa.riadky:
        mnozstvo, cena, suma = cislo(r.mnozstvo), cislo(r.jednotkova_cena), cislo(r.suma_bez_dph)
        if mnozstvo is None or cena is None or suma is None:
            chyby.append(f"riadok {r.poradie} ma nekompletne cisla")
            continue
        if abs(mnozstvo * cena - suma) > Decimal("0.01"):
            chyby.append(f"riadok {r.poradie}: {mnozstvo} x {cena} nie je {suma}")
        if not r.nazov:
            chyby.append(f"riadok {r.poradie} nema nazov")

    # Rekapitulacia DPH musi sediet so suhrnom.
    zaklady = sum((cislo(s.zaklad) or Decimal(0)) for s in fa.rekapitulacia_dph)
    if abs(zaklady - zaklad) > Decimal("0.01"):
        chyby.append(f"rekapitulacia {zaklady} sa nerovna zakladu {zaklad}")

    dane = sum((cislo(s.dph) or Decimal(0)) for s in fa.rekapitulacia_dph)
    uvedena = cislo(fa.suma_dph) or Decimal(0)
    if abs(dane - uvedena) > Decimal("0.01"):
        chyby.append(f"DPH v rekapitulacii {dane} sa nerovna uvedenej {uvedena}")

    return chyby


def skontroluj_psc() -> list[str]:
    chyby = []
    for text, ocakavane in [("971 01 Prievidza", ("97101", "Prievidza")), ("5900 OROSHÁZA", ("5900", "OROSHÁZA")),
                            ("12345 Berlin", ("12345", "Berlin")), ("00-950 Warszawa", ("00-950", "Warszawa")),
                            ("SK - 971 01 Prievidza", ("97101", "Prievidza")),
                            ("Vásárhelyi út. 74", (None, "Vásárhelyi út. 74"))]:
        if _psc_a_mesto(text) != ocakavane:
            chyby.append(f"_psc_a_mesto({text!r}) = {_psc_a_mesto(text)}, ocakavane {ocakavane}")
    return chyby


def main() -> int:
    chyby_psc = skontroluj_psc()
    print("PSC a mesto:", "OK" if not chyby_psc else "ZLYHALO")
    for c in chyby_psc:
        print("    ", c)

    subory = sorted(Path(__file__).resolve().parent.parent.joinpath("vstup").glob("*.pdf"))
    if not subory:
        print("V priecinku vstup/ nie su ziadne PDF, test sa preskakuje.")
        return 0

    zlyhalo = len(chyby_psc)
    for cesta in subory:
        chyby = skontroluj_fakturu(cesta)
        print(f"{cesta.name}: {'OK' if not chyby else 'ZLYHALO'}")
        for c in chyby:
            print("    ", c)
        zlyhalo += len(chyby)

        vysledok = spracuj_subor(cesta, CFG)
        stav = "OK" if not vysledok.chyby else "ZLYHALO"
        print(f"    prevod do XML: {stav} ({', '.join(v.nazov for v in vysledok.vystupy)}, {vysledok.cislo_faktury})")
        for c in vysledok.chyby:
            print("     chyba:", c)
        zlyhalo += len(vysledok.chyby)

    print("\nZlyhani:", zlyhalo)
    return 1 if zlyhalo else 0


if __name__ == "__main__":
    raise SystemExit(main())
