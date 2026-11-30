"""Verifica delle risposte contro il contratto 1.3 (schemi JSON in tests/contratto/).

Gli schemi in tests/contratto/ sono copie di applicazione-completa-esposti/backend/motore/contratto/
schema_*.json 1.3 (vedi docs/diario.md per le impronte); in più si controllano le
regole di coerenza di contratto/modelli.py (pagine in ordine e senza doppioni, lettura_incerta
coerente con le pagine) e quelle del contratto 1.3 sui protocolli: al massimo un proprio, per
primo; niente doppioni (numero, anno, ruolo); `protocollo` pari al proprio; anno dedotto solo
con un anno; dal nome del file anno e data null; `protocolli`, `da_cache` e tutti i campi di
ogni protocollo presenti (lo schema dell'applicazione li ammette mancanti per i risultati 1.2).
"""
import json
from pathlib import Path

import jsonschema

CARTELLA = Path(__file__).resolve().parent / "contratto"
SCHEMA_RISULTATO = json.loads((CARTELLA / "schema_risultato.json").read_text(encoding="utf-8"))
SCHEMA_STATO = json.loads((CARTELLA / "schema_stato_lavoro.json").read_text(encoding="utf-8"))
_FORMATI = jsonschema.FormatChecker()
VERSIONE = "1.3"


def errori(schema: dict, dato: dict) -> list[str]:
    v = jsonschema.Draft202012Validator(schema, format_checker=_FORMATI)
    return sorted(f"{'/'.join(map(str, e.absolute_path))}: {e.message[:120]}" for e in v.iter_errors(dato))


CAMPI_PROTOCOLLO = {"numero", "anno", "anno_dedotto", "data", "ruolo", "fonte", "frase", "pagina"}


def verifica_protocolli(r: dict) -> None:
    # dalla 1.3 obbligatori (gli schemi dell'applicazione li lasciano facoltativi per accettare la 1.2)
    assert isinstance(r.get("protocolli"), list), "protocolli mancante"
    assert isinstance(r.get("da_cache"), bool), "da_cache mancante"
    elenco = r["protocolli"]
    assert all(set(p) == CAMPI_PROTOCOLLO for p in elenco), "campi del protocollo mancanti o in più"
    propri = [p for p in elenco if p["ruolo"] == "proprio"]
    assert len(propri) <= 1, "più di un protocollo proprio"
    assert not propri or elenco[0] is propri[0], "il proprio non è il primo"
    chiavi = [(p["numero"], p["anno"], p["ruolo"]) for p in elenco]
    assert len(set(chiavi)) == len(chiavi), "protocolli doppi"
    for p in elenco:
        assert not p["anno_dedotto"] or p["anno"] is not None, "anno dedotto senza anno"
        if p["fonte"] == "nome_file":
            assert p["anno"] is None and p["data"] is None and p["frase"].startswith("(nome del file)")
    storico = r["protocollo"]
    if not propri:
        assert storico is None, "protocollo senza un proprio"
        return
    p = propri[0]
    atteso = p["numero"] + (f"/{p['anno']}" if p["anno"] and not p["anno_dedotto"] else "")
    assert storico == {"numero": atteso, "data": p["data"], "frase": p["frase"], "pagina": p["pagina"]}, \
        "protocollo diverso dal proprio"


def verifica_risultato(r: dict) -> None:
    e = errori(SCHEMA_RISULTATO, r)
    assert not e, e
    numeri = [p["numero"] for p in r["pagine"]]
    assert numeri == sorted(numeri) and len(set(numeri)) == len(numeri), "pagine non in ordine o duplicate"
    assert r["lettura_incerta"] == any(p["lettura_incerta"] for p in r["pagine"]), "lettura_incerta incoerente"
    assert r["versione_contratto"] == VERSIONE
    verifica_protocolli(r)


def verifica_stato(s: dict) -> None:
    e = errori(SCHEMA_STATO, s)
    assert not e, e
    if s["stato"] == "completato":
        assert s.get("risultato") is not None
        verifica_risultato(s["risultato"])
    if s["stato"] == "errore":
        assert s.get("errore") is not None
