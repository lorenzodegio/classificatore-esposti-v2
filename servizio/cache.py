"""Cache dei risultati del servizio (contratto 1.3, `da_cache`).

Un documento con la stessa impronta sha256, la stessa `versione_motore` e la stessa
impronta della configurazione non si rianalizza: si restituisce il risultato
salvato. La cache contiene SOLO risultati (anche il testo delle pagine), mai il
documento; sta in un volume Docker dedicato (`sire_cache`, montato in `/cache` solo
nel servizio `motore`), mai nelle cartelle di lavoro dei dati reali; si cancella
per intero cancellando il volume. `DELETE /v1/analisi/{id}` non la tocca. Nessuna
scadenza (conforme alla specifica).

Chiave: sha256 di "<sha256 del documento>|<versione_motore>|<impronta della
configurazione>". L'impronta della configurazione è quella di
`strumenti/impronta_config.py` (stessi file, senza `docker-compose.yml`, che
descrive il dispiegamento e non l'analisi): così un cambiamento di prompt, regole
o modelli senza cambio di versione non restituisce risultati vecchi. Il nome del
file NON è nella chiave: chi usa la cache ricalcola i protocolli con il nome
attuale (`cerchio2.contratto_v1.ricalcola_protocolli`).

Un file per voce, `<chiave>.json`, scritto in modo atomico, permessi 600, senza
`documento` (l'id è della richiesta che l'ha prodotto) né `da_cache`. Una voce
illeggibile o di forma inattesa vale come assente (si rianalizza e si sovrascrive).
Una scrittura fallita non fa mai fallire il lavoro e non lascia temporanei; quelli
rimasti da un'interruzione si cancellano all'avvio. Il servizio non salva i
risultati con errori di lettura del VLM (errori passeggeri: `Lavoro.errori_lettura`).
Nessun contenuto nei log.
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
PREFISSO_TEMPORANEO = ".scrittura"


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
                for rimasto in self.cartella.glob(f"{PREFISSO_TEMPORANEO}*.tmp"):  # scritture interrotte
                    rimasto.unlink(missing_ok=True)
                prova = tempfile.NamedTemporaryFile(dir=self.cartella, prefix=".prova", delete=True)
                prova.close()
            except Exception as e:
                log.warning("evento=cache_disattivata tipo=%s", type(e).__name__)
                self.cartella = None

    @property
    def attiva(self) -> bool:
        return self.cartella is not None

    def chiave(self, sha256: str) -> str:
        return hashlib.sha256(f"{sha256}|{self.versione_motore}|{self.impronta}".encode()).hexdigest()

    def leggi(self, sha256: str) -> dict | None:
        """Il risultato salvato (senza `documento`), oppure None: qualsiasi errore vale come voce assente."""
        if not self.attiva:
            return None
        try:
            voce = json.loads((self.cartella / f"{self.chiave(sha256)}.json").read_text(encoding="utf-8"))
            r = voce["risultato"]
            if voce["sha256"] != sha256 or r["versione_motore"] != self.versione_motore \
                    or not isinstance(r["pagine"], list) or not isinstance(r["scheda"], dict):
                return None
            return r
        except Exception:
            return None

    def scrivi(self, sha256: str, risultato: dict) -> None:
        """Salva il risultato senza `documento` e `da_cache`. Non solleva mai eccezioni."""
        if not self.attiva:
            return
        temporaneo = None
        try:
            salvato = {k: v for k, v in risultato.items() if k not in ("documento", "da_cache")}
            fd, temporaneo = tempfile.mkstemp(dir=self.cartella, prefix=PREFISSO_TEMPORANEO, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"sha256": sha256, "risultato": salvato}, f, ensure_ascii=False)
            os.chmod(temporaneo, 0o600)
            os.replace(temporaneo, self.cartella / f"{self.chiave(sha256)}.json")
            temporaneo = None
        except Exception as e:  # la cache non deve mai far fallire il lavoro
            log.warning("evento=cache_non_scritta tipo=%s", type(e).__name__)
        finally:
            if temporaneo is not None:
                try:
                    os.unlink(temporaneo)
                except OSError:
                    pass

    def voci(self) -> int:
        if not self.attiva:
            return 0
        try:
            return sum(1 for _ in self.cartella.glob("*.json"))
        except OSError:
            return 0
