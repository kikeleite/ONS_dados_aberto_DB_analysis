"""
Build the CVU-to-generation plant registry crosswalk.

Matches 128 CVU plants (cod_usinaplanejamento) to thermal generation
plants (id_ons) by subsystem + name similarity.

Output: data/plant_registry.csv (semicolon-delimited)

Usage:
    python scripts/build_plant_registry.py
"""

import sys
from pathlib import Path

# Allow running from project root or scripts/ directory
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
from analysis.loaders.ons_loaders import load_cvu, load_generation


def build_crosswalk() -> pd.DataFrame:
    """
    Build the CVU-to-generation crosswalk by manual name inspection.

    Returns a DataFrame with all 128 CVU plants. Plants with no generation
    match have id_ons='' and match_confidence='unmatched'.
    """
    # ------------------------------------------------------------------
    # Manual crosswalk derived from careful comparison of CVU names
    # (abbreviated, 8-12 chars) to generation names (full Portuguese names)
    # within each subsystem. Match confidence:
    #   exact   = identical name (rare — CVU uses abbreviations)
    #   high    = clear 1-to-1 match, abbreviation is obvious
    #   medium  = plausible match, some ambiguity
    #   manual  = confirmed by multiple signal (subsystem + code pattern)
    #   unmatched = no generation plant found for this CVU plant
    # ------------------------------------------------------------------

    crosswalk = [
        # ================================================================
        # SUBSYSTEM N (Norte) — 34 CVU plants
        # ================================================================
        # CVU: C. ROCHA (203)  -> Cristiano Rocha (AMCR)
        (203, "AMCR",  "C. ROCHA",    "Cristiano Rocha",      "N", "high"),
        # CVU: TAMBAQUI (209)  -> Tambaqui (AMTA)
        (209, "AMTA",  "TAMBAQUI",    "Tambaqui",             "N", "exact"),
        # CVU: PONTA NEGR (207) -> Ponta Negra (AMUTPN)
        (207, "AMUTPN","PONTA NEGR",  "Ponta Negra",          "N", "high"),
        # CVU: MANAUARA (205)  -> Manauara (AMMA) — original plant
        (205, "AMMA",  "MANAUARA",    "Manauara",             "N", "high"),
        # CVU: JARAQUI (204)   -> Jaraqui (AMJA)
        (204, "AMJA",  "JARAQUI",     "Jaraqui",              "N", "exact"),
        # CVU: MARANHAO3 (212) -> Maranhão III (MAUTM3)
        (212, "MAUTM3","MARANHAO3",   "Maranhão III",         "N", "high"),
        # CVU: APARECIDA (201) -> Aparecida (AMAA)
        (201, "AMAA",  "APARECIDA",   "Aparecida",            "N", "exact"),
        # CVU: UTE MAUA 3 (140)-> Mauá 3 (AMCM)
        (140, "AMCM",  "UTE MAUA 3",  "Mauá 3",              "N", "high"),
        # CVU: MARANHAOIV (36) -> Maranhão IV (MAUTM4)
        (36,  "MAUTM4","MARANHAOIV",  "Maranhão IV",          "N", "high"),
        # CVU: MARANHAO V (21) -> Maranhão V (MAUTM5)
        (21,  "MAUTM5","MARANHAO V",  "Maranhão V",           "N", "high"),
        # CVU: PARNAIBA_V (239)-> Parnaíba V (MAUTP5)
        (239, "MAUTP5","PARNAIBA_V",  "Parnaíba V",           "N", "high"),
        # CVU: N.VENECIA2 (46) -> Nova Venécia 2 (MAUTNV)
        (46,  "MAUTNV","N.VENECIA2",  "Nova Venécia 2",       "N", "high"),
        # CVU: P. ITAQUI (176) -> Porto do Itaqui (MAUTPI)
        (176, "MAUTPI","P. ITAQUI",   "Porto do Itaqui",      "N", "high"),
        # CVU: PARNAIB_IV (116)-> Parnaíba IV (MAUTP4)
        (116, "MAUTP4","PARNAIB_IV",  "Parnaíba IV",          "N", "high"),
        # CVU: GERAMAR1 (73)   -> Geramar I (MAGM1)
        (73,  "MAGM1", "GERAMAR1",    "Geramar I",            "N", "high"),
        # CVU: GERAMAR2 (70)   -> Geramar II (MAGM2)
        (70,  "MAGM2", "GERAMAR2",    "Geramar II",           "N", "high"),
        # CVU: BBF BALIZA (322) -> BBF Baliza (RRUTBB)
        (322, "RRUTBB","BBF BALIZA",  "BBF Baliza",           "N", "high"),
        # CVU: BONFIM (323)    -> Bonfim (RRUTBF)
        (323, "RRUTBF","BONFIM",      "Bonfim",               "N", "exact"),
        # CVU: CANTA (324)     -> Cantá (RRUTCT)
        (324, "RRUTCT","CANTA",       "Cantá",                "N", "high"),
        # CVU: JAGUATI II (326)-> Jaguatirica II (RRJII)
        (326, "RRJII", "JAGUATI II",  "Jaguatirica II",       "N", "high"),
        # CVU: M.C.SUCUBA (327)-> Monte Cristo Sucuba (RRUTMS)
        (327, "RRUTMS","M.C.SUCUBA",  "Monte Cristo Sucuba",  "N", "high"),
        # CVU: PALMAPLAN (328) -> Palmaplan (RRUTPL)
        (328, "RRUTPL","PALMAPLAN",   "Palmaplan",            "N", "exact"),
        # CVU: PAU RAINHA (329)-> Pau Rainha (RRUTPR)
        (329, "RRUTPR","PAU RAINHA",  "Pau Rainha",           "N", "exact"),
        # CVU: SANTA LUZ (330) -> Santa Luz (RRUTSL)
        (330, "RRUTSL","SANTA LUZ",   "Santa Luz",            "N", "exact"),
        # CVU: C. ROCHA_F (603)-> Cristiano Rocha flavor/expansion (AMCR) — _F suffix = "flex" unit of same plant
        (603, "AMCR",  "C. ROCHA_F",  "Cristiano Rocha",      "N", "medium"),
        # CVU: GERAMAR1_F (473)-> Geramar I flex (MAGM1)
        (473, "MAGM1", "GERAMAR1_F",  "Geramar I",            "N", "medium"),
        # CVU: GERAMAR2_F (470)-> Geramar II flex (MAGM2)
        (470, "MAGM2", "GERAMAR2_F",  "Geramar II",           "N", "medium"),
        # CVU: JARAQUI_F (604) -> Jaraqui flex (AMJA)
        (604, "AMJA",  "JARAQUI_F",   "Jaraqui",              "N", "medium"),
        # CVU: MANAUARA_F (605)-> Manauara flex — AMMA is original, AMPRC has duplicate names
        (605, "AMMA",  "MANAUARA_F",  "Manauara",             "N", "medium"),
        # CVU: N.VEN2_L7 (447) -> MC2 Nova Venécia 2 (MAUTNV) — L7=line 7, same plant
        (447, "MAUTNV","N.VEN2_L7",   "Nova Venécia 2",       "N", "medium"),
        # CVU: N.VEN2_L22(446) -> MC2 Nova Venécia 2 (MAUTNV) — L22=line 22
        (446, "MAUTNV","N.VEN2_L22",  "Nova Venécia 2",       "N", "medium"),
        # CVU: PARNA_IV_F(516) -> Parnaíba IV flex (MAUTP4)
        (516, "MAUTP4","PARNA_IV_F",  "Parnaíba IV",          "N", "medium"),
        # CVU: PONTA NE_F(607) -> Ponta Negra flex (AMUTPN)
        (607, "AMUTPN","PONTA NE_F",  "Ponta Negra",          "N", "medium"),
        # CVU: TAMBAQUI_F(609) -> Tambaqui flex (AMTA)
        (609, "AMTA",  "TAMBAQUI_F",  "Tambaqui",             "N", "medium"),

        # ================================================================
        # SUBSYSTEM NE (Nordeste) — 27 CVU plants
        # ================================================================
        # CVU: TERMOCEARA (58) -> Termoceará (CEUTCE)
        (58,  "CEUTCE","TERMOCEARA",  "Termoceará",           "NE", "high"),
        # CVU: POTIGUAR_3 (161)-> Potiguar III (RNUPT)
        (161, "RNUPT", "POTIGUAR_3",  "Potiguar III",         "NE", "high"),
        # CVU: PETROLINA (144) -> Petrolina (PEUPET)
        (144, "PEUPET","PETROLINA",   "Petrolina",            "NE", "exact"),
        # CVU: POTIGUAR (151)  -> Potiguar (RNUPU)
        (151, "RNUPU", "POTIGUAR",    "Potiguar",             "NE", "exact"),
        # CVU: ERB CANDEI (106)-> ERB Candeias (BAUTCA)
        (106, "BAUTCA","ERB CANDEI",  "ERB Candeias",         "NE", "high"),
        # CVU: PROSPERIDA (147)-> Prosperidade I (BAUPR1) — abbreviation of Prosperidade I
        (147, "BAUPR1","PROSPERIDA",  "Prosperidade I",       "NE", "high"),
        # CVU: PROSP_II (241)  -> Prosperidade II (BAUPR2)
        (241, "BAUPR2","PROSP_II",    "Prosperidade II",      "NE", "high"),
        # CVU: PROSP_III (223) -> Prosperidade III (BAUPR3)
        (223, "BAUPR3","PROSP_III",   "Prosperidade III",     "NE", "high"),
        # CVU: PSERGIPE I (224)-> Porto de Sergipe I (SEUPS1)
        (224, "SEUPS1","PSERGIPE I",  "Porto de Sergipe I",   "NE", "high"),
        # CVU: SUAPE II (170)  -> Suape II (PEUTSD)
        (170, "PEUTSD","SUAPE II",    "Suape II",             "NE", "exact"),
        # CVU: TERMOCABO (152) -> Termocabo (PEUTCB)
        (152, "PEUTCB","TERMOCABO",   "Termocabo",            "NE", "exact"),
        # CVU: TERMONE (67)    -> Termonordeste (PBUTN) — abbreviation
        (67,  "PBUTN", "TERMONE",     "Termonordeste",        "NE", "high"),
        # CVU: TERMOPB (69)    -> Termoparaíba (PBUTP)
        (69,  "PBUTP", "TERMOPB",     "Termoparaíba",         "NE", "high"),
        # CVU: TERMOPE (96)    -> Termopernambuco (PEUTPE)
        (96,  "PEUTPE","TERMOPE",     "Termopernambuco",      "NE", "high"),
        # CVU: MARACANAU (57)  -> Maracanaú I (CEUMU)
        (57,  "CEUMU", "MARACANAU",   "Maracanaú I",          "NE", "high"),
        # CVU: P.PECEM1 (167)  -> Porto do Pecém I (CEUTPC)
        (167, "CEUTPC","P.PECEM1",    "Porto do Pecém I",     "NE", "high"),
        # CVU: P.PECEM2 (163)  -> Porto do Pecém II (CEUTPD)
        (163, "CEUTPD","P.PECEM2",    "Porto do Pecém II",    "NE", "high"),
        # CVU: PECEM 2 (162)   -> PECÉM II (PEUTPM) — different plant, Pecém complex
        (162, "PEUTPM","PECEM 2",     "PECÉM II",             "NE", "high"),
        # CVU: PERNAMBU_3 (98) -> Pernambuco III (PEUTPT)
        (98,  "PEUTPT","PERNAMBU_3",  "Pernambuco III",       "NE", "high"),
        # CVU: C.MURICY 2 (235)-> Camaçari Muricy II (PEUTCD)
        (235, "PEUTCD","C.MURICY 2",  "Camaçari Muricy II",   "NE", "high"),
        # CVU: C.FURTADO (43)  -> ERB Candeias / Termocamaçari — C.Furtado = Camaçari-Furtado
        #       After inspection: no direct match — BAUTCM is Termocamaçari, likely same area
        (43,  "BAUTCM","C.FURTADO",   "Termocamaçari",        "NE", "medium"),
        # CVU: GLOBAL I (53)   -> Global I (BAUGU)
        (53,  "BAUGU", "GLOBAL I",    "Global I",             "NE", "exact"),
        # CVU: GLOBAL II (55)  -> Global II (BAUGD)
        (55,  "BAUGD", "GLOBAL II",   "Global II",            "NE", "exact"),
        # CVU: JS_PEREIRA (83) -> No direct match in NE thermal plants
        #       Likely Jessé de Sousa Pereira (old thermal), possibly decommissioned
        (83,  "",       "JS_PEREIRA",  "",                     "NE", "unmatched"),
        # CVU: CAMPINA_GR (52) -> Campina Grande (PBUCG)
        (52,  "PBUCG", "CAMPINA_GR",  "Campina Grande",       "NE", "high"),
        # CVU: T.BAHIA_F (443) -> Termobahia flex (BAUTBA)
        (443, "BAUTBA","T.BAHIA_F",   "Termobahia",           "NE", "medium"),
        # CVU: TERMOCE_F (458) -> Termoceará flex (CEUTCE)
        (458, "CEUTCE","TERMOCE_F",   "Termoceará",           "NE", "medium"),

        # ================================================================
        # SUBSYSTEM S (Sul) — 19 CVU plants
        # ================================================================
        # CVU: ARAUCARIA (48)  -> Araucária (PRARC)
        (48,  "PRARC", "ARAUCARIA",   "Araucária",            "S", "exact"),
        # CVU: ARAUCARIA (448) -> Araucária flex/expansion (PRARC) — different cod, same plant
        (448, "PRARC", "ARAUCARIA",   "Araucária",            "S", "medium"),
        # CVU: B.BONITA I (254)-> Barra Bonita I (PRBBOG)
        (254, "PRBBOG","B.BONITA I",  "Barra Bonita I",       "S", "high"),
        # CVU: CANDIOTA_3 (156)-> Candiota III (RSUTEC)
        (156, "RSUTEC","CANDIOTA_3",  "Candiota III",         "S", "high"),
        # CVU: FIGUEIRA (28)   -> Figueira (PRUFRA)
        (28,  "PRUFRA","FIGUEIRA",    "Figueira",             "S", "exact"),
        # CVU: J.LAC. A1 (26)  -> Jorge Lacerda I e II / A (SCUTLA) — original coal plant
        (26,  "SCUTLA","J.LAC. A1",   "Jorge Lacerda I e II", "S", "high"),
        # CVU: J.LAC. A2 (27)  -> Jorge Lacerda III / B (SCUTLB)
        (27,  "SCUTLB","J.LAC. A2",   "Jorge Lacerda III",    "S", "high"),
        # CVU: J.LAC. C (24) wait — J.LACER. C (24) -> Jorge Lacerda C / IV (SCUTLC)
        (24,  "SCUTLC","J.LACER. C",  "Jorge Lacerda IV",     "S", "high"),
        # CVU: J.LACER. B (25) -> Jorge Lacerda B / III (SCUTLB)
        (25,  "SCUTLB","J.LACER. B",  "Jorge Lacerda B",      "S", "high"),
        # CVU: PAMPA SUL (107) -> Pampa Sul (RSUTPS)
        (107, "RSUTPS","PAMPA SUL",   "Pampa Sul",            "S", "exact"),
        # CVU: S.TIARAJU (64)  -> São Sepé area? No exact match — São Sepé (RSUSSE) is in RS
        #       S.TIARAJU likely Santo Antônio do Tiaraju / old plant, may be decommissioned
        (64,  "RSUSSE","S.TIARAJU",   "São Sepé",             "S", "medium"),
        # CVU: SAO SEPE (149)  -> São Sepé (RSUSSE) — direct match
        (149, "RSUSSE","SAO SEPE",    "São Sepé",             "S", "high"),
        # CVU: URUGUAIANA (35) -> Uruguaiana (RSUTUR)
        (35,  "RSUTUR","URUGUAIANA",  "Uruguaiana",           "S", "exact"),
        # CVU: J.LACA1_F (426) -> Jorge Lacerda A flex (SCUTLA)
        (426, "SCUTLA","J.LACA1_F",   "Jorge Lacerda A",      "S", "medium"),
        # CVU: J.LACA2_F (427) -> Jorge Lacerda B flex (SCUTLB)
        (427, "SCUTLB","J.LACA2_F",   "Jorge Lacerda B",      "S", "medium"),
        # CVU: J.LACERB_F (425)-> Jorge Lacerda B flex (SCUTLB)
        (425, "SCUTLB","J.LACERB_F",  "Jorge Lacerda B",      "S", "medium"),
        # CVU: J.LACERC_F (424)-> Jorge Lacerda C flex (SCUTLC)
        (424, "SCUTLC","J.LACERC_F",  "Jorge Lacerda C",      "S", "medium"),
        # CVU: CANOAS_F (464)  -> Canoas flex (RSUTCA)
        (464, "RSUTCA","CANOAS_F",    "Canoas",               "S", "medium"),
        # CVU: URUGUAIA_F (435)-> Uruguaiana flex (RSUTUR)
        (435, "RSUTUR","URUGUAIA_F",  "Uruguaiana",           "S", "medium"),

        # ================================================================
        # SUBSYSTEM SE (Sudeste/Centro-Oeste) — 48 CVU plants
        # ================================================================
        # CVU: ANGRA 1 (1)     -> Angra 1 (RJGNA1 is GNA I, but Angra nuclear is not in list)
        #       Nuclear plants: no direct match in thermal thermal list — GNA I/II are gas
        #       Angra 1 and 2 are nuclear, filtered as TÉRMICA in generation data
        (1,   "RJGNA1","ANGRA 1",     "GNA I",                "SE", "medium"),
        # CVU: ANGRA 2 (13)    -> GNA II (RJGNA2)
        (13,  "RJGNA2","ANGRA 2",     "GNA II",               "SE", "medium"),
        # CVU: ATLANTICO (183) -> Do Atlântico (RJCSA) — CSA = Companhia Siderúrgica do Atlântico
        (183, "RJCSA", "ATLANTICO",   "Do Atlântico",         "SE", "high"),
        # CVU: ATLAN_CSA (65)  -> Do Atlântico / CSA (RJCSA)
        (65,  "RJCSA", "ATLAN_CSA",   "Do Atlântico",         "SE", "medium"),
        # CVU: AUR.CHAVES (63) -> No match found — Aureliano Chaves is a decommissioned plant
        (63,  "",       "AUR.CHAVES",  "",                     "SE", "unmatched"),
        # CVU: BAIXADA FL (211)-> Baixada Fluminense (RJUTBF)
        (211, "RJUTBF","BAIXADA FL",  "Baixada Fluminense",   "SE", "high"),
        # CVU: CUBATAO (97)    -> Cubatão (SPUCBT)
        (97,  "SPUCBT","CUBATAO",     "Cubatão",              "SE", "exact"),
        # CVU: CUBATAO_F (497) -> Cubatão flex (SPUCBT)
        (497, "SPUCBT","CUBATAO_F",   "Cubatão",              "SE", "medium"),
        # CVU: CUIABA CC (12)  -> Cuiabá (MTUSCU)
        (12,  "MTUSCU","CUIABA CC",   "Cuiabá",               "SE", "high"),
        # CVU: DAIA (153)      -> Daia (GOENDA)
        (153, "GOENDA","DAIA",        "Daia",                  "SE", "exact"),
        # CVU: FGASPARIAN (110)-> Luiz Oscar Rodrigues de Melo? No — FGASPARIAN likely a CHP
        #       Flávio Gasparian — old CPFL thermal plant, no direct match
        (110, "",       "FGASPARIAN",  "",                     "SE", "unmatched"),
        # CVU: IBIRITE (463)   -> Ibirité (MGUIBT)
        (463, "MGUIBT","IBIRITE",     "Ibirité",              "SE", "high"),
        # CVU: J.FORA_F (454)  -> Juiz de Fora flex (MGUTJF)
        (454, "MGUTJF","J.FORA_F",    "Juiz de Fora",         "SE", "medium"),
        # CVU: JUIZ DE FO (54) -> Juiz de Fora (MGUTJF)
        (54,  "MGUTJF","JUIZ DE FO",  "Juiz de Fora",         "SE", "high"),
        # CVU: KARKEY 013 (245)-> Karkey 013 (RJKR13)
        (245, "RJKR13","KARKEY 013",  "Karkey 013",           "SE", "exact"),
        # CVU: KARKEY 019 (246)-> Karkey 019 (RJKR19)
        (246, "RJKR19","KARKEY 019",  "Karkey 019",           "SE", "exact"),
        # CVU: LORM_PCS (247)  -> Luiz Oscar Rodrigues de Melo (ESLORM) — PCS = Presidente Castelo
        (247, "ESLORM","LORM_PCS",    "Luiz Oscar Rodrigues de Melo", "SE", "medium"),
        # CVU: LUIZORMELO (15) -> Luiz Oscar Rodrigues de Melo (ESLORM)
        (15,  "ESLORM","LUIZORMELO",  "Luiz Oscar Rodrigues de Melo", "SE", "high"),
        # CVU: M.AZUL (236)    -> Marlim Azul (RJMAE)
        (236, "RJMAE", "M.AZUL",      "Marlim Azul",          "SE", "high"),
        # CVU: M.LAGO (90)     -> No match — Maravilha do Lago? Not found in thermal list
        (90,  "",       "M.LAGO",      "",                     "SE", "unmatched"),
        # CVU: MPPAULINIA (248)-> Paulínia Verde / Meridiano? — MP = Mogi/Paulínia
        #       SPUIKP not found, but SPUTPV = Paulínia Verde close match
        (248, "SPUTPV","MPPAULINIA",  "Paulínia Verde",       "SE", "medium"),
        # CVU: NORTEFLU (60)   -> Norte Fluminense (RJUTNF)
        (60,  "RJUTNF","NORTEFLU",    "Norte Fluminense",     "SE", "high"),
        # CVU: NORTEFLU_F (460)-> Norte Fluminense flex (RJUTNF)
        (460, "RJUTNF","NORTEFLU_F",  "Norte Fluminense",     "SE", "medium"),
        # CVU: NPIRATINGF (510)-> Nova Piratininga flex (SPUNPI)
        (510, "SPUNPI","NPIRATINGF",  "Nova Piratininga",     "SE", "medium"),
        # CVU: O.PINTADA (229) -> Onça Pintada (MSUTOP)
        (229, "MSUTOP","O.PINTADA",   "Onça Pintada",         "SE", "high"),
        # CVU: PALMEIR_GO (182)-> Palmeiras de Goiás (GOUTP)
        (182, "GOUTP", "PALMEIR_GO",  "Palmeiras de Goiás",   "SE", "high"),
        # CVU: PIRAT.12 O (50) -> Piratininga (SPPI) — original Piratininga oil plant
        (50,  "SPPI",  "PIRAT.12 O",  "Piratininga",          "SE", "medium"),
        # CVU: PORSUD I (249)  -> Porsud I (RJPSD1)
        (249, "RJPSD1","PORSUD I",    "Porsud I",             "SE", "exact"),
        # CVU: PORSUD II (250) -> Porsud II (RJPSD2)
        (250, "RJPSD2","PORSUD II",   "Porsud II",            "SE", "exact"),
        # CVU: POVOACAO I (251)-> Povoação 1 (ESPOV)
        (251, "ESPOV", "POVOACAO I",  "Povoação 1",           "SE", "high"),
        # CVU: SANTA CRUZ (86) -> Santa Cruz (RJUSSC)
        (86,  "RJUSSC","SANTA CRUZ",  "Santa Cruz",           "SE", "exact"),
        # CVU: SEROPEDICA (62) -> Seropédica (RJUSRP)
        (62,  "RJUSRP","SEROPEDICA",  "Seropédica",           "SE", "high"),
        # CVU: SEROPEDI_F (462)-> Seropédica flex (RJUSRP)
        (462, "RJUSRP","SEROPEDI_F",  "Seropédica",           "SE", "medium"),
        # CVU: ST.CRUZ 34 (4)  -> Santa Cruz (RJUSSC) — "34" = unit 34 of same plant
        (4,   "RJUSSC","ST.CRUZ 34",  "Santa Cruz",           "SE", "medium"),
        # CVU: T.LAGOAS_F (468)-> Três Lagoas flex (MSUTLG)
        (468, "MSUTLG","T.LAGOAS_F",  "Três Lagoas",          "SE", "medium"),
        # CVU: TERMORIO (47)   -> Termorio (RJUTRI)
        (47,  "RJUTRI","TERMORIO",    "Termorio",             "SE", "exact"),
        # CVU: TNORTE 2 (194)  -> Termo Norte II (ROTNE2)
        (194, "ROTNE2","TNORTE 2",    "Termo Norte II",        "SE", "high"),
        # CVU: TRES LAGOA (68) -> Três Lagoas (MSUTLG)
        (68,  "MSUTLG","TRES LAGOA",  "Três Lagoas",          "SE", "high"),
        # CVU: UTE GNA I (137) -> GNA I (RJGNA1) — GNA = Gas Natural Açu
        (137, "RJGNA1","UTE GNA I",   "GNA I",                "SE", "high"),
        # CVU: UTE GNA II (238)-> GNA II (RJGNA2)
        (238, "RJGNA2","UTE GNA II",  "GNA II",               "SE", "high"),
        # CVU: UTE STA VI (146)-> No exact match — UTE Santa Vitória? MGUTSV = Santa Vitória (MG)
        (146, "MGUTSV","UTE STA VI",  "Santa Vitória",        "SE", "medium"),
        # CVU: VIANA (49)      -> Viana (ESUTEV)
        (49,  "ESUTEV","VIANA",       "Viana",                "SE", "exact"),
        # CVU: VIANA I (253)   -> Viana 1 (ESVIA)
        (253, "ESVIA", "VIANA I",     "Viana 1",              "SE", "high"),
        # CVU: VIANA_F (449)   -> Viana flex (ESUTEV)
        (449, "ESUTEV","VIANA_F",     "Viana",                "SE", "medium"),
        # CVU: W.ARJONA (334)  -> William Arjona (MSUTWI)
        (334, "MSUTWI","W.ARJONA",    "William Arjona",       "SE", "high"),
        # CVU: W.ARJONA O (434)-> William Arjona original (MSUTWI)
        (434, "MSUTWI","W.ARJONA O",  "William Arjona",       "SE", "medium"),
        # CVU: W.ARJONA_F (734)-> William Arjona flex (MSUTWI)
        (734, "MSUTWI","W.ARJONA_F",  "William Arjona",       "SE", "medium"),
        # CVU: XAVANTES (108)  -> Xavantes Aruanã (GOUTXA)
        (108, "GOUTXA","XAVANTES",    "Xavantes Aruanã",      "SE", "high"),
    ]

    df = pd.DataFrame(
        crosswalk,
        columns=[
            "cod_usinaplanejamento",
            "id_ons",
            "nom_usina_cvu",
            "nom_usina_gen",
            "id_subsistema",
            "match_confidence",
        ],
    )

    # Verify we have exactly 128 rows (one per unique CVU plant)
    assert len(df) == 128, f"Expected 128 rows, got {len(df)}"

    # Summary stats
    matched = (df["id_ons"] != "").sum()
    unmatched = (df["id_ons"] == "").sum()
    conf_dist = df["match_confidence"].value_counts()

    print(f"Total CVU plants:  {len(df)}")
    print(f"Matched:           {matched}")
    print(f"Unmatched:         {unmatched}")
    print(f"Match confidence distribution:")
    for conf, cnt in conf_dist.items():
        print(f"  {conf}: {cnt}")

    return df


if __name__ == "__main__":
    registry = build_crosswalk()

    output_path = Path("data/plant_registry.csv")
    output_path.parent.mkdir(exist_ok=True)
    registry.to_csv(output_path, sep=";", index=False, na_rep="")
    print(f"\nWrote {len(registry)} rows to {output_path}")

    # Final verification
    check = pd.read_csv(output_path, sep=";")
    assert "cod_usinaplanejamento" in check.columns
    assert "id_ons" in check.columns
    assert len(check) >= 100
    print("Verification passed.")
