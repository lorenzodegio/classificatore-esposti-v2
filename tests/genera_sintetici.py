"""Genera i documenti sintetici digitali dei test del servizio (contenuti inventati).

- digitali/esposto_digitale.pdf: email stampata in PDF (testo nativo), veleno e gatti;
- digitali/riscontro_word.docx: riscontro ATS in Word, con protocollo nel testo;
- digitali/riscontro_rif.pdf (contratto 1.3): riscontro ATS con protocollo proprio e due
  richiamati (l'esposto e la nota del Comune);
- digitali/verbale_sopralluogo.pdf (1.3): verbale di sopralluogo che richiama l'esposto;
- digitali/nota_senza_anno.pdf (1.3): nota di un Comune con protocollo senza anno (anno
  dedotto dalla data del documento) che richiama una nota senza anno.

Scrive solo i file che mancano (gli altri restano uguali, byte per byte); `--tutti` li riscrive.
Uso (servizio `prova`, con la cartella di uscita montata in scrittura):
    docker compose run --rm -v ./tests/dati_sintetici:/uscita prova python tests/genera_sintetici.py /uscita
Persone, indirizzi, comuni e protocolli sono inventati.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TESTI = {
    "esposto_digitale.pdf": """Da: Anna Esempio <anna.esempio@posta.example>
Inviato: lunedì 12 maggio 2025 08:30
A: Servizio Veterinario <veterinario@ats.example>
Oggetto: Veleno per gatti in via delle Prove - Borgoverde

Buongiorno,
mi chiamo Anna Esempio, abito in via delle Prove 9 a Borgoverde e do da mangiare ai gatti
che vivono nel cortile di prova dietro casa.

Da sabato 10 maggio 2025 ho trovato due gatti morti vicino al muro e un terzo gatto che
vomitava e non stava in piedi; la veterinaria pensa a un veleno. Ieri sera vicino al muro
ho visto dei pezzi di carne con dentro dei granuli blu: li ho lasciati dove erano e li ho
fotografati.

Chiedo un vostro intervento urgente. Allego le foto.

Saluti
Anna Esempio
tel. 000 000 0000""",
    "riscontro_word.docx": """ATS di prova - Servizio Veterinario
Distretto di Borgoverde

Prot. n. 0098317/2025 del 20/05/2025

Alla sig.ra Anna Esempio
via delle Prove 9 - Borgoverde

Oggetto: riscontro alla Vs. segnalazione del 12 maggio 2025 - veleno per gatti in via delle Prove

In riferimento alla segnalazione in oggetto, si comunica che in data 13 maggio 2025 il
Servizio Veterinario ha fatto un sopralluogo nel cortile di via delle Prove insieme alla
Polizia Locale. I pezzi di carne trovati vicino al muro e uno dei gatti morti sono stati
inviati al laboratorio per le analisi. Il Comune ha disposto la pulizia del cortile.

Si resta a disposizione per ogni ulteriore informazione.

Il Dirigente Veterinario""",
    "riscontro_rif.pdf": """ATS di prova - Servizio Veterinario
Distretto di Castelrovo

Prot. n. 0101422/2025 del 16/06/2025

Al Comune di Castelrovo
Ufficio Ambiente - ambiente@comune-castelrovo.example

Oggetto: cani detenuti in via dei Gelsi 3, Castelrovo - riscontro
Rif. prot. n. 0005120/2025 del 11/04/2025 (esposto) e Vs. nota prot. n. 2231 del 14/04/2025

In riscontro all'esposto in oggetto, si comunica che il Servizio Veterinario ha fatto un
sopralluogo in via dei Gelsi 3 a Castelrovo il 22 aprile 2025. Nel cortile erano presenti
quattro cani di taglia media, con acqua e cibo a disposizione e una cuccia riparata.
Al detentore è stato chiesto di pulire il recinto ogni giorno; il Servizio tornerà sul
posto entro trenta giorni per una verifica.

Si resta a disposizione per ogni ulteriore informazione.

Il Dirigente Veterinario""",
    "verbale_sopralluogo.pdf": """Polizia Locale di Castelrovo - Servizio Veterinario ATS di prova
VERBALE DI SOPRALLUOGO
n. 18/2025

Il giorno 22 aprile 2025 alle ore 10:30 i sottoscritti, agente di Polizia Locale Marco Esempio
e veterinario ATS Paola Prova, si sono recati in via dei Gelsi 3, Castelrovo,
a seguito della segnalazione prot. n. 0005120/2025 del 11/04/2025.

Nel cortile dell'abitazione si è constatata la presenza di quattro cani di taglia media.
Gli animali hanno acqua e cibo a disposizione e una cuccia riparata; il recinto non è pulito.
Al detentore è stata consegnata la prescrizione di pulire il recinto ogni giorno.

Letto, confermato e sottoscritto.
L'agente di Polizia Locale          Il veterinario ATS""",
    "nota_senza_anno.pdf": """Comune di Pievalta
Ufficio Polizia Locale
Pievalta, 3 giugno 2025
Prot. n. 7781

Spett.le ATS di prova - Servizio Veterinario
veterinario@ats.example

Oggetto: colonia felina in via del Mulino 12, Pievalta

In risposta alla Vs. nota prot. 552, si comunica che nella colonia felina di via del Mulino 12
a Pievalta i gatti sono ora circa venti, alcuni con evidenti problemi agli occhi.
Si chiede un sopralluogo del Servizio Veterinario per valutare lo stato di salute degli animali.

Il Comandante della Polizia Locale""",
}


def main() -> None:
    uscita = Path(sys.argv[1]) / "digitali"
    tutti = "--tutti" in sys.argv[2:]
    uscita.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for nome, testo in TESTI.items():
            if (uscita / nome).exists() and not tutti:
                print(f"già presente {uscita / nome}")
                continue
            sorgente = Path(tmp) / (Path(nome).stem + ".txt")
            sorgente.write_text(testo, encoding="utf-8")
            formato = Path(nome).suffix.lstrip(".")
            subprocess.run(["soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{tmp}/.lo",
                            "--infilter=Text (encoded):UTF8,LF,,", "--convert-to", formato,
                            "--outdir", tmp, str(sorgente)],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
            shutil.copyfile(Path(tmp) / nome, uscita / nome)
            print(f"scritto {uscita / nome}")


if __name__ == "__main__":
    main()
