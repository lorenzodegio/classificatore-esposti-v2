"""Protocolli letti dal testo del documento (e dal nome del file), contratto 1.3.

Deterministico, nessun modello. Si leggono TUTTE le indicazioni di protocollo
("Prot.", "Protocollo", "prot. n.", "Prot. N°" seguiti da 3-7 cifre) e per
ognuna si decide il ruolo con regole sul testo che la precede:

- **richiamato** (protocollo di un altro documento) se subito prima, sulla stessa
  riga, c'è un richiamo: "rif.", "riferimento", "in riscontro a", "in risposta a",
  "vs." / "vostra", "ns." / "nostra", "nota", "a seguito", "segnalazione",
  "esposto", "precedente", "di cui al", "relativa a" e simili (MARCATORI). Se il
  numero è a inizio riga, conta anche la coda della riga precedente quando il
  richiamo vi resta "aperto" ("In riscontro alla Vs. nota" / "prot. n. …").
  Il testo considerato parte dalla fine dell'indicazione precedente sulla stessa
  riga, così "Prot. n. A del … - Rif. prot. B" dà A proprio e B richiamato.
- **proprio** (il protocollo assegnato a questo documento: timbro, intestazione)
  la PRIMA indicazione senza richiamo, nell'ordine delle pagine. Al massimo uno:
  le indicazioni successive senza richiamo con un numero diverso sono di altri
  documenti (per esempio il protocollo di un ente dentro un'email inoltrata) e
  valgono come richiamate.
- **nome del file**: se il testo non ha un proprio e il numero del nome del file
  non è già tra i richiamati, il numero del nome è il proprio (`fonte: nome_file`,
  anno null, data null, frase "(nome del file) …", pagina 1).

Numero sempre a 7 cifre, SENZA anno. Anno: scritto accanto al numero ("/2025")
o nella data che segue il numero ("del 08/04/2025", che è la data del
protocollo) → `anno_dedotto: false`; altrimenti dalla data del protocollo proprio
(timbro) o, in mancanza, dalla data del documento → `anno_dedotto: true`;
altrimenti null. Ordine: il proprio, poi i richiamati nell'ordine delle pagine;
niente doppioni (stesso numero, anno e ruolo: resta la prima occorrenza).

Il campo storico `protocollo` (forma 1.2) è il proprio, con "/AAAA" solo se l'anno
non è dedotto (`storico`).
"""
import datetime as dt
import re

from cerchio1.ancora import tronca
from cerchio2.consegna import da_nome

CIFRE = 7
MESI = {m: i for i, m in enumerate(["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
                                    "agosto", "settembre", "ottobre", "novembre", "dicembre"], 1)}

PROTOCOLLO = re.compile(
    r"(?<![\w])prot(?:ocollo)?\b\.?\s*"
    r"(?:(?:n|nr|num|no)\b\.?\s*|n°\s*|nº\s*)?[:.]?\s*"
    r"(?P<numero>\d{3,7})(?:\s*/\s*(?P<anno>(?:19|20)\d{2}))?(?!\d)",
    re.IGNORECASE)
DATA_NUMERICA = r"(?P<g>\d{1,2})\s*[/.\-]\s*(?P<m>\d{1,2})\s*[/.\-]\s*(?P<a>(?:19|20)\d{2})"
DATA_ESTESA = r"(?P<g2>\d{1,2})\s*[°º]?\s+(?P<mese>" + "|".join(MESI) + r")\s+(?P<a2>(?:19|20)\d{2})"
DATA_DOPO = re.compile(r"\s*,?\s*(?:del\s+|dell['’]\s*|in\s+data\s+|data\s+)(?:" + DATA_NUMERICA + "|" + DATA_ESTESA + ")",
                       re.IGNORECASE)
# Richiami a un altro documento, nel testo che precede il numero (stessa riga).
MARCATORI = re.compile(
    r"\b(?:rif\b|riferiment\w*|riscontr\w*|rispost\w*|vs\b|vostr\w*|ns\b|nostr\w*|nota\b|note\b|"
    r"seguito|segnalazion\w*|espost\w*|precedent\w*|richiam\w*|citat\w*|di\s+cui\s+al|relativ\w*|"
    r"allegat\w*)", re.IGNORECASE)
# Coda della riga precedente con un richiamo ancora "aperto": al più 4 parole dopo il richiamo,
# senza fine di frase (il punto delle abbreviazioni "rif." "vs." è ammesso).
APERTO = re.compile(MARCATORI.pattern + r"\.?(?:[^\S\n]*[\w'’]+\.?){0,4}[^\S\n,;:]*$", re.IGNORECASE)
ABBREVIAZIONI = {"rif", "vs", "ns", "n", "nr", "num", "prot", "sig", "sigg", "spett"}
CODA_PRECEDENTE = 60   # caratteri della riga precedente considerati
FRASE_PRIMA_MAX = 150  # un richiamo conta solo entro questi caratteri prima del numero (stessa riga)


def _data(g: str, m: str, a: str) -> dt.date | None:
    try:
        return dt.date(int(a), int(m), int(g))
    except ValueError:
        return None


def data_iso(testo: str) -> str | None:
    """"gg/mm/aaaa" (o con - e .) oppure "8 aprile 2025" -> "AAAA-MM-GG"; None se non è una data."""
    t = (testo or "").strip()
    m = re.fullmatch(DATA_NUMERICA, t) or re.fullmatch(DATA_ESTESA, t, re.IGNORECASE)
    if not m:
        return None
    d = m.groupdict()
    if d.get("g"):
        data = _data(d["g"], d["m"], d["a"])
    else:
        data = _data(d["g2"], str(MESI[d["mese"].lower()]), d["a2"])
    return data.isoformat() if data else None


def numero(cifre: str, anno: str | int | None = None) -> str:
    """7 cifre, più "/AAAA" solo se l'anno è noto con certezza (forma del campo storico)."""
    n = cifre.lstrip("0").zfill(CIFRE)
    return f"{n}/{anno}" if anno else n


def _richiamo(testo: str, inizio_riga: int, da: int, inizio: int) -> int | None:
    """Posizione del richiamo che precede il numero (stessa riga, o coda aperta della precedente)."""
    prima = testo[da:inizio]
    vicino_da = max(da, inizio - FRASE_PRIMA_MAX)
    richiamo = MARCATORI.search(testo[vicino_da:inizio])
    if richiamo:  # la frase parte dal primo richiamo vicino al numero (la frase ha al massimo 300 caratteri)
        return vicino_da + richiamo.start()
    if re.search(r"[^\W\d_]{3,}", prima) or inizio_riga == 0 or da > inizio_riga:
        return None  # sulla stessa riga c'è già altro testo senza richiamo
    fine_prec = inizio_riga - 1
    coda_da = max(testo.rfind("\n", 0, fine_prec) + 1, fine_prec - CODA_PRECEDENTE)
    coda = testo[coda_da:fine_prec].rstrip()
    ultima = coda.split()[-1] if coda.split() else ""
    if ultima.endswith(".") and ultima.rstrip(".").casefold() not in ABBREVIAZIONI:
        return None  # la riga precedente finisce con una frase conclusa
    aperto = APERTO.search(coda)
    return coda_da + aperto.start() if aperto else None


def _letti(pagine: list[dict]) -> list[dict]:
    """Ogni indicazione nel testo: numero, anno scritto, data, posizione del richiamo, frase, pagina."""
    uscita = []
    for p in pagine:
        testo = p.get("testo") or ""
        fine_prec = 0
        for m in PROTOCOLLO.finditer(testo):
            fine, data = m.end(), None
            dopo = DATA_DOPO.match(testo, m.end())
            if dopo:
                d = dopo.groupdict()
                data = (_data(d["g"], d["m"], d["a"]) if d.get("g")
                        else _data(d["g2"], str(MESI[d["mese"].lower()]), d["a2"]))
                fine = dopo.end()
            inizio_riga = testo.rfind("\n", 0, m.start()) + 1
            richiamo = _richiamo(testo, inizio_riga, max(inizio_riga, fine_prec), m.start())
            frase_da = richiamo if richiamo is not None else m.start()
            uscita.append({"cifre": m["numero"], "anno": int(m["anno"]) if m["anno"] else None, "data": data,
                           "richiamato": richiamo is not None, "frase": tronca(testo[frase_da:fine]),
                           "pagina": p["n"]})
            fine_prec = fine
    return uscita


def protocolli(pagine: list[dict], nome_file: str = "", data_documento: str | None = None) -> list[dict]:
    """Tutti i protocolli del documento nella forma del contratto 1.3 (lista anche vuota).

    `pagine`: [{"n", "testo"}]; `data_documento`: data ISO del documento (scheda), per l'anno dedotto.
    """
    letti = _letti(pagine)
    proprio = next((x for x in letti if not x["richiamato"]), None)
    anno_rif = None
    if proprio and (proprio["data"] or proprio["anno"]):
        anno_rif = proprio["data"].year if proprio["data"] else proprio["anno"]
    elif data_documento:
        try:
            anno_rif = dt.date.fromisoformat(data_documento).year
        except ValueError:
            anno_rif = None

    def voce(x: dict, ruolo: str) -> dict:
        anno, dedotto = x["anno"] or (x["data"].year if x["data"] else None), False
        if anno is None and anno_rif is not None:
            anno, dedotto = anno_rif, True
        return {"numero": numero(x["cifre"]), "anno": anno, "anno_dedotto": dedotto,
                "data": x["data"].isoformat() if x["data"] else None, "ruolo": ruolo, "fonte": "testo",
                "frase": x["frase"], "pagina": x["pagina"]}

    uscita = [voce(proprio, "proprio")] if proprio else []
    for x in letti:
        if x is proprio:
            continue
        if not x["richiamato"] and proprio and numero(x["cifre"]) == numero(proprio["cifre"]):
            continue  # lo stesso timbro ripetuto (per esempio in testa a ogni pagina)
        uscita.append(voce(x, "richiamato"))
    if not proprio:
        dal_file = dal_nome(nome_file)
        if dal_file and dal_file["numero"] not in {v["numero"] for v in uscita}:
            uscita.insert(0, dal_file)
    visti, unici = set(), []
    for v in uscita:
        chiave = (v["numero"], v["anno"], v["ruolo"])
        if chiave not in visti:
            visti.add(chiave)
            unici.append(v)
    return unici


def dal_nome(nome_file: str) -> dict | None:
    """Proprio dal nome del file (regole di cerchio2/consegna.py).

    Il nome dà il numero senza anno, e la data che vi compare non è con certezza
    quella del protocollo: anno e data restano null. La frase è il nome del file
    preceduto da "(nome del file)": non è testo del documento, e la pagina è
    convenzionalmente 1.
    """
    letti = da_nome(nome_file or "")
    if not letti["protocollo"]:
        return None
    return {"numero": numero(letti["protocollo"]), "anno": None, "anno_dedotto": False, "data": None,
            "ruolo": "proprio", "fonte": "nome_file", "frase": tronca(f"(nome del file) {nome_file}"), "pagina": 1}


def storico(elenco: list[dict]) -> dict | None:
    """Campo `protocollo` (forma 1.2): il proprio, con "/AAAA" solo se l'anno non è dedotto; None senza proprio."""
    p = next((v for v in elenco if v["ruolo"] == "proprio"), None)
    if p is None:
        return None
    anno = None if p["anno_dedotto"] else p["anno"]
    return {"numero": numero(p["numero"], anno), "data": p["data"], "frase": p["frase"], "pagina": p["pagina"]}


def dal_testo(pagine: list[dict]) -> dict | None:
    """Compatibilità 1.2: il proprio letto dal solo testo, nella forma storica."""
    return storico([v for v in protocolli(pagine) if v["fonte"] == "testo"])


def protocollo(pagine: list[dict], nome_file: str, data_documento: str | None = None) -> dict | None:
    """Compatibilità 1.2: il campo storico (proprio dal testo o dal nome del file)."""
    return storico(protocolli(pagine, nome_file, data_documento))
