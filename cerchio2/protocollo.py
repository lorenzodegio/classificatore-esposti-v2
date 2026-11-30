"""Protocolli letti dal testo del documento (e dal nome del file), contratto 1.3.

Deterministico, nessun modello. Si leggono TUTTE le indicazioni di protocollo e
per ognuna si decide il ruolo con regole sul testo che la precede.

Forme lette (TROVA):
- "Prot." / "Protocollo" con al più due parole di un elenco chiuso prima del numero
  ("Prot. ATS n.", "Protocollo generale n.", "in entrata", "arrivo"…; mai un richiamo;
  "Prot. ATS rif. …" è un richiamato), "n." / "n.ro" / "nr." / "N°" facoltativi; il numero
  può andare a capo (timbro su due righe: "PROTOCOLLO GENERALE" / "0005120 11/04/2025");
- "Vs. rif." / "Ns. rif." seguiti dal numero, senza la parola "prot." (sempre richiamati);
- numero di 3-7 cifre, anche con uno spazio di OCR dopo gli zeri iniziali ("0005 120");
  anno dopo "/" o "-" ("/2025", "-2025") o a due cifre dopo "/" ("/25" → 2025, scritto);
  forma anno/numero ("2025/0005120"): si scambiano; "2025/12" (anno e due cifre) non si
  legge. Quattro cifre che sembrano un anno, senza anno dopo, senza "n." prima e senza
  data dopo ("Prot. 2025 tel …") non sono un numero di protocollo ("Prot. n. 2031 del …" sì).

Ruolo:
- **richiamato** (protocollo di un altro documento) se subito prima, sulla stessa
  riga, c'è un richiamo: "rif.", "riferimento", "in riscontro a", "in risposta a",
  "vs." / "vostra", "ns." / "nostra", "nota", "a seguito", "segnalazione",
  "esposto", "precedente", "di cui al", "relativa a" e simili (MARCATORI). Se il
  numero è a inizio riga conta anche la coda della riga precedente, ma solo con un
  richiamo che chiede un numero ("rif.", "riferimento a", "in riscontro/risposta a",
  "vs./ns. nota/prot.", "a seguito della …", "alla nota") rimasto aperto (APERTO: non
  scatta su "Oggetto: Segnalazione cani", "ESPOSTO", "NOTA INFORMATIVA"; scatta su
  "Oggetto: riscontro alla Vs. nota", anche in maiuscolo).
  Il testo considerato parte dalla fine dell'indicazione precedente sulla stessa
  riga, così "Prot. n. A del … - Rif. prot. B" dà A proprio e B richiamato.
- **proprio** (il protocollo assegnato a questo documento: timbro, intestazione)
  la PRIMA indicazione senza richiamo, nell'ordine delle pagine, con un numero che
  non sia già stato richiamato prima (una copia dell'esposto allegata a un riscontro
  porta il timbro dell'esposto, già richiamato dal riscontro); un richiamo solo
  "ns./nostro" non lo impedisce ("Ns. rif." in intestazione è spesso il documento
  stesso: decisione del coordinatore). Al massimo
  uno. Le altre indicazioni senza richiamo con un numero diverso sono di altri
  documenti e valgono come richiamate; un richiamato uguale al proprio si toglie.
- **nome del file**: se il testo non ha un proprio e il numero del nome del file
  non è già tra i richiamati, il numero del nome è il proprio (`fonte: nome_file`,
  anno null, data null, frase "(nome del file) …", pagina 1).

Numero sempre a 7 cifre, SENZA anno. Anno: scritto accanto al numero o nella data
che segue il numero ("del 08/04/2025", o subito dopo nel timbro) → `anno_dedotto:
false`; altrimenti dalla data del protocollo proprio (timbro) o, in mancanza, dalla
data del documento → `anno_dedotto: true`; altrimenti null. Ordine: il proprio, poi
i richiamati nell'ordine delle pagine; niente doppioni (stesso numero, anno e
ruolo: resta la prima occorrenza).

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

def _n(nome: str) -> str:
    """"n." "n.ro" "nr." "N°" facoltativi (gruppo `nome` se presenti)."""
    return rf"(?:(?P<{nome}>(?:n\.?\s*ro|nr|num|no|n)\b\.?\s*|n[°º]\s*))?[:.]?\s*"


# Parole ammesse fra "prot." e il numero (al più due): solo un elenco chiuso, mai un richiamo.
_PAROLA = (r"(?:[^\S\n]+(?:ats|generale|gen|in[^\S\n]+entrata|in[^\S\n]+uscita|entrata|uscita|arrivo|partenza|"
           r"interno|int|ingresso|ufficiale|informatico)\b\.?)")
PREFISSO_PROT = (r"(?<![\w])prot(?:ocollo)?\b\.?" + _PAROLA + r"{0,2}"
                 r"(?P<rif2>[^\S\n]+rif(?:erimento)?\b\.?)?\s*" + _n("n1"))   # "Prot. ATS rif. …": richiamato
PREFISSO_RIF = r"(?<![\w])(?:vs|ns|vostr[oa]|nostr[oa])\b\.?[^\S\n]*rif(?:erimento)?\b\.?\s*" + _n("n2")
CORPO = (r"(?P<primo>0\d{0,3}[ ]\d{3}(?!\d)|\d{1,7})"
         r"(?:[^\S\n]*(?P<sep>[/\-])[^\S\n]*(?P<secondo>\d{1,7}))?(?!\d)")
TROVA = re.compile(r"(?:(?P<rif>" + PREFISSO_RIF + r")|" + PREFISSO_PROT + r")" + CORPO, re.IGNORECASE)
ANNO_SIMILE = re.compile(r"(?:19|20)\d{2}")

DATA_NUMERICA = r"(?P<g>\d{1,2})\s*[/.\-]\s*(?P<m>\d{1,2})\s*[/.\-]\s*(?P<a>(?:19|20)\d{2})"
DATA_ESTESA = r"(?P<g2>\d{1,2})\s*[°º]?\s+(?P<mese>" + "|".join(MESI) + r")\s+(?P<a2>(?:19|20)\d{2})"
DATA_DOPO = re.compile(r"\s*,?\s*(?:del\s+|dell['’]\s*|in\s+data\s+|data\s+)(?:" + DATA_NUMERICA + "|" + DATA_ESTESA + ")",
                       re.IGNORECASE)
DATA_TIMBRO = re.compile(r"[^\S\n]+" + DATA_NUMERICA + r"(?!\d)")   # "0005120 11/04/2025" (timbro)
# Richiami a un altro documento, nel testo che precede il numero (stessa riga).
MARCATORI = re.compile(
    r"\b(?:rif\b|riferiment\w*|riscontr\w*|rispost\w*|vs\b|vostr\w*|ns\b|nostr\w*|nota\b|note\b|"
    r"seguito|segnalazion\w*|espost\w*|precedent\w*|richiam\w*|citat\w*|di\s+cui\s+al|relativ\w*|"
    r"allegat\w*)", re.IGNORECASE)
# Riga precedente: solo richiami che chiedono un numero, ancora "aperti" (al più 4 parole dopo,
# senza fine di frase; il punto delle abbreviazioni "rif." "vs." è ammesso).
APERTO = re.compile(
    r"(?:\brif(?:erimento)?\b\.?(?:\s+(?:a|al|alla|alle|ai|agli)\b)?"
    r"|\bin\s+(?:riscontro|risposta)\s+(?:a|al|alla|alle|ai|agli)\b"
    r"|\b(?:vs|ns|vostr[oa]|nostr[oa])\b\.?\s+(?:nota|prot\w*|lettera|richiesta|segnalazione|comunicazione|rif\w*)\b"
    r"|\ba\s+seguito\s+(?:del|della|dello|dei|delle|di)\b"
    r"|\b(?:alla|della|la|citata)\s+nota\b)"
    r"\.?(?:[^\S\n]*[\w'’]+\.?){0,4}[^\S\n,;:]*$", re.IGNORECASE)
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
    n = cifre.replace(" ", "").lstrip("0").zfill(CIFRE)
    return f"{n}/{anno}" if anno else n


def _numero_e_anno(m: re.Match) -> tuple[str, int | None, int, bool] | None:
    """(cifre, anno scritto, fine, sembra un anno) dalle parti lette; None se non è un numero di protocollo.

    "sembra un anno": quattro cifre 19xx/20xx senza anno dopo; chi chiama lo scarta se mancano
    sia "n."/"N°"/"nr" prima sia una data dopo ("Prot. 2025 tel …").
    """
    primo = m["primo"].replace(" ", "")
    sep, secondo = m["sep"], m["secondo"]
    if secondo is not None:
        if ANNO_SIMILE.fullmatch(secondo):                        # 5120/2025, 5120-2025
            cifre, anno, fine = primo, int(secondo), m.end("secondo")
        elif sep == "/" and ANNO_SIMILE.fullmatch(primo) and len(secondo) >= 3:   # 2025/0005120
            cifre, anno, fine = secondo, int(primo), m.end("secondo")
        elif sep == "/" and ANNO_SIMILE.fullmatch(primo):
            return None                                           # "Prot. 2025/12": ambiguo, non si legge
        elif sep == "/" and len(secondo) == 2:                    # 5120/25: anno scritto a due cifre
            aa = int(secondo)
            cifre, anno, fine = primo, (2000 + aa if aa <= 50 else 1900 + aa), m.end("secondo")
        else:
            cifre, anno, fine = primo, None, m.end("primo")
    else:
        cifre, anno, fine = primo, None, m.end("primo")
    if not 3 <= len(cifre) <= CIFRE:
        return None
    return cifre, anno, fine, anno is None and bool(ANNO_SIMILE.fullmatch(cifre))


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
    coda =testo[coda_da:fine_prec].rstrip()
    ultima = coda.split()[-1] if coda.split() else ""
    if ultima.endswith(".") and ultima.rstrip(".").casefold() not in ABBREVIAZIONI:
        return None  # la riga precedente finisce con una frase conclusa
    aperto = APERTO.search(coda)
    return coda_da + aperto.start() if aperto else None


def _letti(pagine: list[dict]) -> list[dict]:
    """Ogni indicazione nel testo: numero, anno scritto, data, se è richiamata, frase, pagina."""
    uscita = []
    for p in pagine:
        testo = p.get("testo") or ""
        fine_prec = 0
        for m in TROVA.finditer(testo):
            letto = _numero_e_anno(m)
            if letto is None:
                continue
            cifre, anno, fine, sembra_anno = letto
            data = None
            dopo = DATA_DOPO.match(testo, fine) or DATA_TIMBRO.match(testo, fine)
            if dopo:
                d = dopo.groupdict()
                data = (_data(d["g"], d["m"], d["a"]) if d.get("g")
                        else _data(d["g2"], str(MESI[d["mese"].lower()]), d["a2"]))
                fine = dopo.end()
            if sembra_anno and not data and not (m["n1"] or m["n2"]):
                continue  # "Prot. 2025 tel …": è un anno, non un numero
            inizio_riga = testo.rfind("\n", 0, m.start()) + 1
            richiamo = _richiamo(testo, inizio_riga, max(inizio_riga, fine_prec), m.start())
            if richiamo is None and (m["rif"] or m["rif2"]):
                richiamo = m.start()  # "Vs. rif. 4512/2025", "Prot. ATS rif. …": richiamato per forma
            frase_da = richiamo if richiamo is not None else m.start()
            # richiamo solo "ns./nostro": nelle intestazioni è spesso il riferimento del documento stesso
            solo_ns = richiamo is not None and re.match(r"(?:ns\b|nostr)", testo[richiamo:], re.IGNORECASE)
            uscita.append({"cifre": numero(cifre), "anno": anno, "data": data,
                           "richiamato": richiamo is not None, "solo_ns": bool(solo_ns),
                           "frase": tronca(testo[frase_da:fine]), "pagina": p["n"]})
            fine_prec = fine
    return uscita


def protocolli(pagine: list[dict], nome_file: str = "", data_documento: str | None = None) -> list[dict]:
    """Tutti i protocolli del documento nella forma del contratto 1.3 (lista anche vuota).

    `pagine`: [{"n", "testo"}]; `data_documento`: data ISO del documento (scheda), per l'anno dedotto.
    """
    letti = _letti(pagine)
    proprio, richiamati_prima = None, set()
    for x in letti:  # il primo senza richiamo il cui numero non è già stato richiamato PRIMA
        if x["richiamato"]:
            if not x["solo_ns"]:  # "Ns. rif./ns. prot." non impedisce il proprio (decisione del coordinatore)
                richiamati_prima.add(x["cifre"])
        elif x["cifre"] not in richiamati_prima:
            proprio = x
            break
    anno_rif = None
    if proprio and (proprio["data"] or proprio["anno"]):
        anno_rif = proprio["anno"] or proprio["data"].year
    elif data_documento:
        try:
            anno_rif = dt.date.fromisoformat(data_documento).year
        except ValueError:
            anno_rif = None

    def voce(x: dict, ruolo: str) -> dict:
        anno, dedotto = x["anno"] or (x["data"].year if x["data"] else None), False
        if anno is None and anno_rif is not None:
            anno, dedotto = anno_rif, True
        return {"numero": x["cifre"], "anno": anno, "anno_dedotto": dedotto,
                "data": x["data"].isoformat() if x["data"] else None, "ruolo": ruolo, "fonte": "testo",
                "frase": x["frase"], "pagina": x["pagina"]}

    uscita = [voce(proprio, "proprio")] if proprio else []
    for x in letti:
        if x is proprio or (proprio and x["cifre"] == proprio["cifre"]):
            continue  # il timbro ripetuto, o il proprio citato di nuovo ("ns. prot." dello stesso numero)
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
