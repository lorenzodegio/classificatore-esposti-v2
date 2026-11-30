"""Test senza GPU: ancoraggio delle frasi, protocolli, tipo di documento, adattatore 1.3."""
from cerchio1.ancora import FRASE_MAX, ancora, tronca
from cerchio1.voci import carica_modulo
from cerchio2 import contratto_v1, protocollo, tipo_documento
from cerchio1.temi import carica_vocabolario
from tests.verifica_contratto import verifica_risultato

PAGINE = [{"n": 1, "testo": "Oggetto: prova\nProt. n. 0004512/2025 del 08/04/2025\n"},
          {"n": 2, "testo": "Testo di prova: nel cortile di prova ci sono sette cani di esempio,\nquattro grandi e tre piccoli, dentro un recinto di prova."}]


def test_ancora_esatta_con_a_capo_e_maiuscole():
    frase, pagina = ancora("sette cani di esempio, quattro grandi", PAGINE)
    assert pagina == 2 and frase == "sette cani di esempio, quattro grandi"  # spazi uniformati da tronca


def test_ancora_restituisce_il_testo_letterale_del_documento():
    frase, pagina = ancora("SETTE  cani DI esempio, QUATTRO grandi", PAGINE)
    assert pagina == 2 and "sette cani" in frase and "SETTE" not in frase


def test_ancora_approssimata_e_vuota():
    frase, pagina = ancora("sette cani di esempo, quattro grandi e tre picoli", PAGINE)
    assert pagina == 2 and "piccoli" in frase
    assert ancora("", PAGINE) is None
    frase, _ = ancora("frase che non esiste da nessuna parte", PAGINE)
    assert frase == "frase che non esiste da nessuna parte"


def test_ancora_con_puntini_prende_il_tratto_piu_lungo():
    frase, pagina = ancora("sette cani di esempio, quattro grandi ... dentro un", PAGINE)
    assert (frase, pagina) == ("sette cani di esempio, quattro grandi", 2)


def test_tronca():
    assert len(tronca("parola " * 100)) <= FRASE_MAX
    assert tronca("  a \n b  ") == "a b"


def _p(testo, n=1):
    return [{"n": n, "testo": testo}]


def _breve(elenco):
    return [(p["numero"], p["anno"], p["anno_dedotto"], p["data"], p["ruolo"], p["fonte"], p["pagina"])
            for p in elenco]


def test_protocollo_storico_forme_diverse():
    p = protocollo.dal_testo(PAGINE)
    assert p == {"numero": "0004512/2025", "data": "2025-04-08", "frase": "Prot. n. 0004512/2025 del 08/04/2025",
                 "pagina": 1}
    p = protocollo.dal_testo(_p("Protocollo N° 5120 / 2025, del 11-04-2025"))
    assert (p["numero"], p["data"]) == ("0005120/2025", "2025-04-11")
    p = protocollo.dal_testo(_p("ATS di prova\nprot. n. 12345 dell'8 aprile 2025 - prova"))
    assert (p["numero"], p["data"]) == ("0012345/2025", "2025-04-08")
    assert protocollo.dal_testo(_p("Protocollo ATS <protocollo@ats.example>")) is None
    p = protocollo.dal_testo(_p("prot. 4512 senza data"))
    assert (p["numero"], p["data"]) == ("0004512", None)
    # dal 1.3 il "Rif. Prot." è un richiamato: il campo storico non lo prende più
    assert protocollo.dal_testo(_p("x\nRif. Prot. 0003177/2025\ny", 3)) is None


def test_protocolli_riscontro_proprio_e_richiamato():
    testo = ("ATS di prova - Servizio Veterinario\nProt. n. 0098317/2025 del 20/05/2025\n\n"
             "Oggetto: riscontro alla segnalazione di cani in via dei Gelsi 3, Castelrovo\n"
             "Rif. prot. n. 0004512/2025 del 08/04/2025\n")
    elenco = protocollo.protocolli(_p(testo), "riscontro.pdf")
    assert _breve(elenco) == [("0098317", 2025, False, "2025-05-20", "proprio", "testo", 1),
                              ("0004512", 2025, False, "2025-04-08", "richiamato", "testo", 1)]
    assert elenco[0]["frase"] == "Prot. n. 0098317/2025 del 20/05/2025"
    assert elenco[1]["frase"] == "Rif. prot. n. 0004512/2025 del 08/04/2025"
    assert protocollo.storico(elenco)["numero"] == "0098317/2025"


def test_protocolli_piu_richiamati_e_riga_precedente():
    pagine = [{"n": 1, "testo": "Prot. n. 0007001/2025 del 02/06/2025\nIn riscontro alla Vs. nota\n"
                                "prot. n. 3177 del 02/04/2025 e alla segnalazione prot. 4512/2025,\n"},
              {"n": 2, "testo": "come da ns. prot. 777 si comunica che il sopralluogo è stato svolto.\n"
                                "Prot. n. 0007001/2025 del 02/06/2025"}]  # timbro ripetuto: niente doppione
    elenco = protocollo.protocolli(pagine, "")
    assert _breve(elenco) == [("0007001", 2025, False, "2025-06-02", "proprio", "testo", 1),
                              ("0003177", 2025, False, "2025-04-02", "richiamato", "testo", 1),
                              ("0004512", 2025, False, None, "richiamato", "testo", 1),
                              ("0000777", 2025, True, None, "richiamato", "testo", 2)]
    assert elenco[1]["frase"].startswith("riscontro alla Vs. nota prot. n. 3177")
    assert elenco[2]["frase"] == "segnalazione prot. 4512/2025"


def test_protocolli_senza_anno_anno_dedotto():
    testo = "Comune di Pievalta\nPievalta, 3 giugno 2025\nProt. n. 7781\nin risposta alla Vs. nota prot. 552\n"
    elenco = protocollo.protocolli(_p(testo), "nota.pdf", "2025-06-03")
    assert _breve(elenco) == [("0007781", 2025, True, None, "proprio", "testo", 1),
                              ("0000552", 2025, True, None, "richiamato", "testo", 1)]
    assert protocollo.storico(elenco)["numero"] == "0007781"  # anno dedotto: niente "/AAAA"
    elenco = protocollo.protocolli(_p(testo), "nota.pdf")  # senza data del documento
    assert [(p["anno"], p["anno_dedotto"]) for p in elenco] == [(None, False), (None, False)]


def test_protocolli_stessa_riga_e_frase_conclusa():
    elenco = protocollo.protocolli(_p("Rif. prot. 4512/2025 - Prot. n. 98317/2025"))
    assert [(p["numero"], p["ruolo"]) for p in elenco] == [("0098317", "proprio"), ("0004512", "richiamato")]
    elenco = protocollo.protocolli(_p("con riferimento alla segnalazione del 3 marzo.\nProt. n. 777/2025"))
    assert [(p["numero"], p["ruolo"]) for p in elenco] == [("0000777", "proprio")]
    # un secondo numero senza richiamo (protocollo di un ente dentro un'email inoltrata) è un richiamato
    elenco = protocollo.protocolli(_p("Prot. n. 1111/2025\n\nComune di Borgoverde\nProt. n. 2222/2025"))
    assert [(p["numero"], p["ruolo"]) for p in elenco] == [("0001111", "proprio"), ("0002222", "richiamato")]
    assert protocollo.protocolli(_p("Protocollo ATS <protocollo@ats.example>")) == []


def test_protocolli_dal_nome_del_file():
    p = protocollo.protocollo(_p("nessun numero"), "Prot. 54321.14-03-2025.pdf")
    assert (p["numero"], p["data"], p["pagina"]) == ("0054321", None, 1)  # l'anno non si inventa
    assert p["frase"].startswith("(nome del file)")
    assert protocollo.protocollo(_p(""), "esposto.pdf") is None
    elenco = protocollo.protocolli(_p("Rif. prot. 4512/2025"), "Esposto 66001.pdf", "2025-04-08")
    assert _breve(elenco) == [("0066001", None, False, None, "proprio", "nome_file", 1),
                              ("0004512", 2025, False, None, "richiamato", "testo", 1)]
    # il numero del nome è già un richiamato: non diventa proprio
    elenco = protocollo.protocolli(_p("Rif. prot. 45120/2025"), "Prot. 45120.08-04-2025.pdf")
    assert _breve(elenco) == [("0045120", 2025, False, None, "richiamato", "testo", 1)]
    # c'è già un proprio nel testo: il nome del file non conta
    elenco = protocollo.protocolli(_p("Prot. n. 98317/2025"), "Prot. 54321.pdf")
    assert [(p["numero"], p["fonte"]) for p in elenco] == [("0098317", "testo")]


def test_data_iso():
    assert protocollo.data_iso("09/04/2025") == "2025-04-09"
    assert protocollo.data_iso("9 aprile 2025") == "2025-04-09"
    assert protocollo.data_iso("31/02/2025") is None
    assert protocollo.data_iso("") is None


def test_tipo_documento_regole():
    r = {"inoltro": True, "integrazione": False, "frase": "frase di prova", "motivo": "m"}
    pag = [{"n": 1, "testo": "Frase di prova numero uno"}]
    assert tipo_documento.decidi("richiesta ente", r, pag)["valore"] == "inoltro_per_competenza"
    assert tipo_documento.decidi("riscontro ATS", r, pag)["valore"] == "riscontro_ats"
    assert tipo_documento.decidi("lettera avvocato", r, pag)["valore"] == "lettera_avvocato"
    r = {"inoltro": False, "integrazione": True, "frase": "", "motivo": "m"}
    assert tipo_documento.decidi("esposto", r, pag)["valore"] == "integrazione"
    r = {"inoltro": False, "integrazione": False, "frase": "", "motivo": "Motivo di prova."}
    assert tipo_documento.decidi("esposto", r, pag) == {"valore": "esposto", "motivo": "Motivo di prova."}
    assert set(tipo_documento.DA_SCHEDA.values()) <= set(tipo_documento.CODICI)


def test_tipo_verbale_sopralluogo_dal_titolo():
    r = {"inoltro": True, "integrazione": False, "frase": "", "motivo": "m"}
    for titolo, tipo in [("VERBALE DI SOPRALLUOGO", "sopralluogo"), ("Verbale n. 12/2025 di accertamento", "accertamento"),
                         ("- Verbale d'ispezione -", "ispezione"), ("Verbale ispettivo", "ispettivo"),
                         ("Verbale di controllo congiunto", "controllo")]:
        pag = [{"n": 1, "testo": ""}, {"n": 2, "testo": f"Comune di Castelrovo\nPolizia Locale\n{titolo}\nIn data ..."}]
        d = tipo_documento.decidi("riscontro ATS", r, pag)
        assert d["valore"] == "verbale_sopralluogo", titolo
        assert tipo in d["motivo"] and f"«{titolo}», pagina 2" in d["motivo"]
    # una lettera che trasmette un verbale non è un verbale; il titolo va cercato solo in testa
    pag = [{"n": 1, "testo": "Oggetto: trasmissione verbale di sopralluogo\nSi trasmette il verbale."}]
    assert tipo_documento.decidi("riscontro ATS", r, pag)["valore"] == "riscontro_ats"
    pag = [{"n": 1, "testo": "riga\n" * 20 + "Verbale di sopralluogo"}]
    assert tipo_documento.verbale(pag) is None


def test_vocabolari_del_contratto():
    modulo = carica_modulo()
    assert modulo["Ambito"]["valori"] == ["Medicina Veterinaria", "Igiene pubblica", "Disturbo/rumori", "ARPA", "Altro"]
    assert [t["valore"] for t in carica_vocabolario()] == ["Cani", "Gatti e colonie feline", "Animali da reddito",
                                                          "Avvelenamenti"]
    assert tipo_documento.CODICI == ["esposto", "inoltro_per_competenza", "richiesta_ente", "riscontro_ats",
                                     "lettera_avvocato", "integrazione", "verbale_sopralluogo", "altro"]


def _doc(incerta=False):
    return {"pagine": [{"n": 1, "modalita": "digitale", "testo": PAGINE[0]["testo"], "lettura_incerta": False,
                        "divergenza_pct": None, "segnali": []},
                       {"n": 2, "modalita": "vlm", "testo": PAGINE[1]["testo"], "lettura_incerta": incerta,
                        "divergenza_pct": 12.5 if incerta else 0.0, "segnali": ["illeggibile"] if incerta else []},
                       {"n": 3, "modalita": "vuota", "testo": "", "lettura_incerta": False,
                        "divergenza_pct": None, "segnali": []}]}


SCHEDA = {"tipo_documento": "esposto", "data_doc": "08/04/2025", "comune": "Borgoverde", "luogo": "cortile di prova",
          "ambito": ["Medicina Veterinaria"], "ambito_altro": "", "problematica": ["Condizione di inidonea detenzione"],
          "prob_altro": "", "elementi": ["Altro"], "elementi_altro": "valore di prova",
          "giustificazioni": {"data_doc": "del 08/04/2025", "comune": "", "ambito": "sette cani",
                              "luogo": "nel cortile di prova ci sono sette cani"}}
DECISIONE = {"esito": "Accolto", "urgenza": "Normale", "azione": ["Sopralluogo congiunto"], "determinante": "3",
             "frase_determinante": "dentro un recinto di prova", "note": "Istanza completa."}


def test_adattatore_produce_un_risultato_conforme():
    doc = _doc(incerta=True)
    frasi = {"ambito": [{"valore": "Medicina Veterinaria", "frase": "sette cani", "pagina": 2}],
             "problematica": [{"valore": "Condizione di inidonea detenzione", "frase": "x" * 400, "pagina": 2}],
             "elementi": [{"valore": "Altro", "frase": "tre piccoli", "pagina": 2}]}
    temi = [{"valore": "Cani", "motivo": "Motivo di prova.", "frase": "sette cani", "pagina": 2}]
    r = contratto_v1.risultato(doc=doc, documento_id="d1", sha256="a" * 64, sch=SCHEDA, dec=DECISIONE, frasi=frasi,
                               temi=temi, tipo={"valore": "esposto", "motivo": "m"},
                               nome_file="Prot. 54321.pdf", versione_motore="2.3.0")
    verifica_risultato(r)
    assert [p["acquisizione"] for p in r["pagine"]] == ["testo_nativo", "ocr", "nessuna"]
    assert r["lettura_incerta"] and "12.5%" in r["pagine"][1]["motivo_incertezza"]
    assert r["scheda"]["data_doc"] == {"valore": "2025-04-08", "frase": "del 08/04/2025", "pagina": 1}
    assert r["scheda"]["comune"]["valore"] == "Borgoverde"
    assert len(r["scheda"]["problematica"][0]["frase"]) <= FRASE_MAX
    assert r["scheda"]["elementi_altro"] == "valore di prova" and r["scheda"]["ambito_altro"] is None
    assert r["proposta"]["domanda_decisiva"] == contratto_v1.DOMANDE_BREVI["3"]
    assert r["proposta"]["da_verificare_sull_originale"] == ["Pagina 2: lettura incerta, leggere l'originale."]
    assert r["protocollo"]["numero"] == "0004512/2025" and r["da_cache"] is False
    assert [(p["numero"], p["ruolo"]) for p in r["protocolli"]] == [("0004512", "proprio")]
    assert r["scheda"]["luogo"] == {"valore": "cortile di prova", "frase": "nel cortile di prova ci sono sette cani",
                                    "pagina": 2}
    # ricalcolo (cache): stesso testo, altro nome del file, senza proprio nel testo
    r2 = contratto_v1.ricalcola_protocolli({**r, "pagine": r["pagine"][1:]}, "Prot. 54321.pdf")
    assert r2["protocollo"]["numero"] == "0054321" and r2["protocolli"][0]["fonte"] == "nome_file"


def test_adattatore_scheda_vuota():
    sch = {"tipo_documento": "altro", "data_doc": "", "comune": "", "ambito": [], "problematica": [], "elementi": [],
           "giustificazioni": {}}
    r = contratto_v1.risultato(doc=_doc(), documento_id="d1", sha256="b" * 64, sch=sch,
                               dec={**DECISIONE, "determinante": "5", "frase_determinante": ""},
                               frasi={"ambito": [], "problematica": [], "elementi": []}, temi=[],
                               tipo={"valore": "altro", "motivo": "m"}, nome_file="", versione_motore="2.3.0")
    verifica_risultato(r)
    assert r["scheda"]["data_doc"] is None and r["scheda"]["comune"] is None and r["scheda"]["luogo"] is None
    assert not r["lettura_incerta"] and r["proposta"]["da_verificare_sull_originale"] == []
