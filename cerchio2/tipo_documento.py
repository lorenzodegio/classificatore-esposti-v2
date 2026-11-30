"""Tipo di documento nel vocabolario del contratto 1.3, con un motivo per l'operatore.

La scheda (cerchio1/scheda.py, invariata) distingue esposto, riscontro ATS,
lettera avvocato, richiesta ente, altro. Il contratto ha in più
`inoltro_per_competenza` e `integrazione`: un LLM risponde a due domande sul
testo (con la frase che le giustifica) e scrive il motivo; le regole qui sotto
decidono il codice. Riscontri ATS e lettere di avvocato restano come li ha
classificati la scheda.

Contratto 1.3: `verbale_sopralluogo` (verbale di sopralluogo, accertamento,
ispezione o controllo, di qualunque ente) si decide con una regola sulle prime
righe del documento, senza domande in più all'LLM: una riga che COMINCIA con
"Verbale di sopralluogo / accertamento / ispezione / controllo" (anche "Verbale
n. … [del gg/mm/aaaa] di …", "Verbale dei controlli", "Verbale ispettivo") fra le
prime righe non vuote della prima pagina con testo, anche su due righe ("VERBALE" /
"DI SOPRALLUOGO"). La riga deve iniziare con "Verbale": "Oggetto: trasmissione verbale di
sopralluogo" in una lettera non basta. Quando la regola decide, l'LLM del tipo non si chiama. La regola viene prima di tutte le altre
(anche dei riscontri ATS: un verbale redatto da ATS è un verbale); il motivo cita
la riga e la pagina.
"""
import re

from cerchio1.ancora import ancora, tronca
from cerchio1.llm import chiedi_json
from cerchio1.scheda import testo_per_llm

DA_SCHEDA = {"esposto": "esposto", "riscontro ATS": "riscontro_ats", "lettera avvocato": "lettera_avvocato",
             "richiesta ente": "richiesta_ente", "altro": "altro"}
CODICI = ["esposto", "inoltro_per_competenza", "richiesta_ente", "riscontro_ats", "lettera_avvocato",
          "integrazione", "verbale_sopralluogo", "altro"]
RIGHE_TITOLO = 15   # righe non vuote della prima pagina con testo in cui si cerca il titolo del verbale
VERBALE = re.compile(
    r"^[^\w]*verbale\b(?:\s+(?:n(?:r|um)?\.?|n°|nº)\s*[\w/.\-]+)?"
    r"(?:\s+(?:del|in\s+data)\s+\d{1,2}\s*[/.\-]\s*\d{1,2}\s*[/.\-]\s*\d{2,4})?"
    r"\s+(?:di\s+|d['’]\s*|dei\s+|degli\s+|delle\s+|del\s+)?"
    r"(?:avvenuto\s+|congiunto\s+)?(?P<tipo>sopralluog\w*|accertament\w*|ispezion\w*|ispettiv\w*|controll\w*)",
    re.IGNORECASE)
NON_RIDEFINIBILI = {"riscontro_ats", "lettera_avvocato"}

SISTEMA = """Sei un assistente del Servizio Veterinario di ATS Insubria. Ricevi il testo \
estratto da un documento (pagine numerate) e il tipo che gli è stato attribuito. Rispondi in JSON:
- inoltro: true se il documento TRASMETTE ad ATS, per competenza, una segnalazione o un \
esposto ricevuto da altri (per esempio un Comune o la Polizia Locale che inoltra l'esposto di un \
cittadino: "si inoltra per competenza", "si trasmette"). false se chi scrive segnala fatti propri \
o chiede direttamente qualcosa.
- integrazione: true se il documento AGGIUNGE informazioni, foto o documenti a una segnalazione \
già inviata in precedenza dallo stesso mittente ("ad integrazione", "in aggiunta alla mia \
precedente segnalazione"). false altrimenti.
- frase: il tratto del testo, copiato alla lettera, che giustifica inoltro o integrazione \
(stringa vuota se entrambe false).
- motivo: una frase in italiano semplice per l'operatore che spiega perché il documento è del \
tipo attribuito (chi scrive e che cosa chiede), senza riportare nomi di persone.
Non inventare nulla che non sia nel testo."""


def schema() -> dict:
    s, b = {"type": "string"}, {"type": "boolean"}
    return {"type": "object", "properties": {"inoltro": b, "integrazione": b, "frase": s, "motivo": s},
            "required": ["inoltro", "integrazione", "frase", "motivo"]}


def verbale(pagine: list[dict]) -> dict | None:
    """{"valore": "verbale_sopralluogo", "motivo"} se il titolo del documento è un verbale; altrimenti None."""
    for p in pagine:
        righe = [r.strip() for r in (p.get("testo") or "").splitlines() if r.strip()]
        if not righe:
            continue
        for i, riga in enumerate(righe[:RIGHE_TITOLO]):
            titolo = riga
            m = VERBALE.match(titolo)
            if not m and i + 1 < len(righe) and re.fullmatch(r"[^\w]*verbale\b.*", riga, re.IGNORECASE):
                titolo = f"{riga} {righe[i + 1]}"  # titolo su due righe: "VERBALE" / "DI SOPRALLUOGO"
                m = VERBALE.match(titolo)
            if m:
                return {"valore": "verbale_sopralluogo",
                        "motivo": f"Il titolo del documento indica un verbale di {m['tipo'].lower()} "
                                  f"(«{tronca(titolo)}», pagina {p['n']})."}
        return None  # solo la prima pagina con testo
    return None


def decidi(da_scheda: str, risposta: dict, pagine: list[dict]) -> dict:
    """Regole: prima il verbale (titolo); riscontri e lettere di avvocato restano; poi inoltro, integrazione, scheda."""
    v = verbale(pagine)
    if v:
        return v
    codice = DA_SCHEDA.get(da_scheda, "altro")
    motivo = (risposta.get("motivo") or "").strip()
    if codice not in NON_RIDEFINIBILI:
        posto = ancora(risposta.get("frase", ""), pagine)
        citazione = f" («{posto[0]}», pagina {posto[1]})" if posto else ""
        if risposta.get("inoltro"):
            return {"valore": "inoltro_per_competenza",
                    "motivo": f"Il documento trasmette ad ATS per competenza una segnalazione ricevuta da altri"
                              f"{citazione}."}
        if risposta.get("integrazione"):
            return {"valore": "integrazione",
                    "motivo": f"Il documento integra una segnalazione inviata in precedenza{citazione}."}
    return {"valore": codice, "motivo": tronca(motivo, 500) or f"Tipo attribuito dalla scheda: {codice}."}


def classifica(doc: dict, sch: dict, cfg: dict) -> dict:
    v = verbale(doc["pagine"])
    if v:
        return v  # la regola del titolo ha già deciso: nessuna chiamata all'LLM
    da_scheda = sch.get("tipo_documento", "altro")
    utente = f"Tipo attribuito: {da_scheda}\n\nTesto del documento:\n{testo_per_llm(doc)}"
    return decidi(da_scheda, chiedi_json(cfg["llm"], SISTEMA, utente, schema()), doc["pagine"])
