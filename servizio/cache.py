"""Cache dei risultati del servizio (contratto 1.3, `da_cache`).

Un documento con la stessa impronta sha256, la stessa `versione_motore` e la stessa
impronta della configurazione non si rianalizza: si restituisce il risultato
salvato. La cache contiene SOLO risultati (anche il testo delle pagine), mai il
documento; sta in un volume Docker dedicato (`sire_cache`, montato in `/cache` solo
nel servizio `motore`), mai nelle cartelle di lavoro dei dati reali; si cancella
per intero cancellando il volume. `DELETE /v1/analisi/{id}` non la tocca.

Chiave: sha256 di "<sha256 del documento>|<versione_motore>|<impronta della
configurazione>". L'impronta della configurazione è quella di
`strumenti/impronta_config.py` (stessi file, senza `docker-compose.yml`, che
descrive il dispiegamento e non l'analisi): così un cambiamento di prompt, regole
o modelli senza cambio di versione non restituisce risultati vecchi. Il nome del
file NON è nella chiave: chi usa la cache ricalcola i protocolli con il nome
attuale (`cerchio2.contratto_v1.ricalcola_protocolli`).

Un file per voce, `<chiave>.json`, scritto in modo atomico, permessi 600. Una voce
illeggibile vale come assente. Nessun contenuto nei log.
"""
import hashlib
import json
import logging
import os
import tempfile
from pathlib import Path

log = logging.getLogger("motore")
RADICE = Path(__file__).resolve().parents[1]
ESCLUSI_DALL_IMPRONTA = {"docker-compose.yml"}


def impronta_configurazione(radice: Path = RADICE) -> str:
    """Impronta (16 caratteri) dei file di strumenti/impronta_config.py presenti, senza docker-compose.yml."""
    from strumenti.impronta_config import FILE
    complessiva = hashlib.sha256()
    for f in FILE:
        if f in ESCLUSI_DALL_IMPRONTA:
            continue
        h = hashlib.sha256((radice / f).read_bytes()).hexdigest()
        complessiva.update(f"{f}:{h}".encode())
    return complessiva.hexdigest()[:16]


class Cache:
    def __init__(self, cartella: str | Path | None, versione_motore: str, impronta: str):
        self.versione_motore, self.impronta = versione_motore, impronta
        self.cartella = Path(cartella) if cartella else None
        if self.cartella is not None:
            try:
                self.cartella.mkdir(parents=True, exist_ok=True, mode=0o700)
                prova = tempfile.NamedTemporaryFile(dir=self.cartella, prefix=".prova", delete=True)
                prova.close()
            except OSError as e:
                log.warning("evento=cache_disattivata tipo=%s", type(e).__name__)
                self.cartella = None

    @property
    def attiva(self) -> bool:
        return self.cartella is not None

    def chiave(self, sha256: str) -> str:
        return hashlib.sha256(f"{sha256}|{self.versione_motore}|{self.impronta}".encode()).hexdigest()

    def leggi(self, sha256: str) -> dict | None:
        if not self.attiva:
            return None
        percorso = self.cartella / f"{self.chiave(sha256)}.json"
        try:
            voce = json.loads(percorso.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        r = voce.get("risultato") if isinstance(voce, dict) else None
        if not isinstance(r, dict) or r.get("documento", {}).get("sha256") != sha256 \
                or r.get("versione_motore") != self.versione_motore:
            return None
        return r

    def scrivi(self, sha256: str, risultato: dict) -> None:
        if not self.attiva:
            return
        destinazione = self.cartella / f"{self.chiave(sha256)}.json"
        try:
            fd, temporaneo = tempfile.mkstemp(dir=self.cartella, prefix=".scrittura", suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"risultato": risultato}, f, ensure_ascii=False)
            os.chmod(temporaneo, 0o600)
            os.replace(temporaneo, destinazione)
        except OSError as e:
            log.warning("evento=cache_non_scritta tipo=%s", type(e).__name__)

    def voci(self) -> int:
        if not self.attiva:
            return 0
        try:
            return sum(1 for _ in self.cartella.glob("*.json"))
        except OSError:
            return 0
