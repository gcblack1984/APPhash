# -*- coding: utf-8 -*-
"""Test del motore di calcolo e dei report (nessuna interfaccia grafica)."""

import hashlib
import os
import re
import sys
import tarfile
import tempfile
import threading
import unittest
import zipfile
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import apphash as A  # noqa: E402

FILES = {
    "nota.txt": b"abc\n",
    "vuoto.bin": b"",
    os.path.join("Allegati", "dati.bin"): bytes(range(256)) * 5000,
    os.path.join("Allegati", "perché.txt"): "testo con accenti àèìòù".encode("utf-8"),
}


class EngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = cls.tmp.name
        cls.folder = os.path.join(cls.base, "Fascicolo")
        for rel, data in FILES.items():
            full = os.path.join(cls.folder, rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "wb") as f:
                f.write(data)
        cls.zip = os.path.join(cls.base, "Fascicolo.zip")
        with zipfile.ZipFile(cls.zip, "w", zipfile.ZIP_DEFLATED) as z:
            for rel in FILES:
                z.write(os.path.join(cls.folder, rel), rel.replace(os.sep, "/"))
        cls.tar = os.path.join(cls.base, "Fascicolo.tar.gz")
        with tarfile.open(cls.tar, "w:gz") as t:
            for rel in FILES:
                t.add(os.path.join(cls.folder, rel), rel.replace(os.sep, "/"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @staticmethod
    def by_name(res, algo):
        return {e["name"].replace("\\", "/"): e["hashes"][algo] for e in res["contents"]}

    def expected(self, algo_fn):
        return {rel.replace(os.sep, "/"): algo_fn(data).hexdigest()
                for rel, data in FILES.items()}

    def test_file_singolo(self):

        """Hash di un file: tutti gli 8 algoritmi coincidono con i valori di riferimento."""
        res = A.Engine(list(A.ALGOS)).analyze(os.path.join(self.folder, "nota.txt"))
        self.assertEqual(res["kind"], "file")
        self.assertEqual(res["contents"], [])
        data = FILES["nota.txt"]
        self.assertEqual(res["main"]["MD5"], hashlib.md5(data).hexdigest())
        self.assertEqual(res["main"]["SHA-1"], hashlib.sha1(data).hexdigest())
        self.assertEqual(res["main"]["SHA-256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(res["main"]["SHA-384"], hashlib.sha384(data).hexdigest())
        self.assertEqual(res["main"]["SHA-512"], hashlib.sha512(data).hexdigest())
        self.assertEqual(res["main"]["SHA3-256"], hashlib.sha3_256(data).hexdigest())
        self.assertEqual(res["main"]["BLAKE2b"], hashlib.blake2b(data).hexdigest())
        self.assertEqual(res["main"]["CRC32"], "%08x" % zlib.crc32(data))

    def test_valore_noto(self):

        """SHA-256 di un file vuoto uguale al valore standard pubblicato."""
        # SHA-256 della stringa vuota
        res = A.Engine(["SHA-256"]).analyze(os.path.join(self.folder, "vuoto.bin"))
        self.assertEqual(
            res["main"]["SHA-256"],
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")

    def test_cartella(self):

        """Cartella: hash di ogni file, comprese le sottocartelle, e dimensione totale corretti."""
        res = A.Engine(["SHA-256"]).analyze(self.folder)
        self.assertEqual(res["kind"], "folder")
        self.assertEqual(self.by_name(res, "SHA-256"), self.expected(hashlib.sha256))
        self.assertEqual(res["total_size"], sum(len(d) for d in FILES.values()))

    def test_cartella_senza_sottocartelle(self):

        """Cartella con l'opzione «senza sottocartelle»: solo i file del primo livello."""
        res = A.Engine(["MD5"]).analyze(self.folder, recursive=False)
        self.assertEqual(sorted(e["name"] for e in res["contents"]),
                         ["nota.txt", "vuoto.bin"])

    def test_impronta_cartella_cambia(self):

        """Impronta della cartella stabile se nulla cambia, diversa se un file viene rinominato."""
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.txt")
            with open(p, "w") as f:
                f.write("uno")
            first = A.Engine(["SHA-256"]).analyze(d)["main"]["SHA-256"]
            again = A.Engine(["SHA-256"]).analyze(d)["main"]["SHA-256"]
            self.assertEqual(first, again)
            os.rename(p, os.path.join(d, "b.txt"))
            renamed = A.Engine(["SHA-256"]).analyze(d)["main"]["SHA-256"]
            self.assertNotEqual(first, renamed)

    def test_zip(self):

        """Archivio ZIP: hash dell'archivio e di ogni file contenuto corretti."""
        res = A.Engine(["SHA-1"]).analyze(self.zip)
        self.assertEqual(res["kind"], "archive")
        with open(self.zip, "rb") as f:
            self.assertEqual(res["main"]["SHA-1"], hashlib.sha1(f.read()).hexdigest())
        self.assertEqual(self.by_name(res, "SHA-1"), self.expected(hashlib.sha1))

    def test_tar(self):

        """Archivio TAR.GZ: hash di ogni file contenuto corretti."""
        res = A.Engine(["MD5"]).analyze(self.tar)
        self.assertEqual(res["kind"], "archive")
        self.assertEqual(self.by_name(res, "MD5"), self.expected(hashlib.md5))

    def test_archivio_senza_hash_dei_contenuti(self):

        """Archivio senza hash dei contenuti: elenco completo dei file comunque presente."""
        res = A.Engine(["MD5"]).analyze(self.zip, hash_members=False)
        self.assertEqual(len(res["contents"]), len(FILES))
        self.assertTrue(all(e["hashes"] is None for e in res["contents"]))
        self.assertTrue(res["contents_note"])

    def test_annullamento(self):

        """Il pulsante Annulla interrompe il calcolo."""
        ev = threading.Event()
        ev.set()
        with self.assertRaises(A.Cancelled):
            A.Engine(["MD5"], cancel=ev).analyze(self.folder)

    def test_report(self):

        """Report TXT, HTML e PDF creati, con tutti i nomi dei file, gli hash e l'operatore."""
        res = A.Engine(list(A.DEFAULT_ALGOS)).analyze(self.zip)
        res["operator"] = "Operatore di prova"
        res["reference"] = "Rif. 1/2026"
        formats = ["txt", "html"] + (["pdf"] if A.pdf_available() else [])
        for ext in formats:
            out = os.path.join(self.base, "report." + ext)
            A.save_report(res, out)
            self.assertGreater(os.path.getsize(out), 500, ext)
        with open(os.path.join(self.base, "report.txt"), encoding="utf-8-sig") as f:
            txt = f.read()
        for e in res["contents"]:
            self.assertIn(e["name"], txt)
            self.assertIn(e["hashes"]["SHA-256"], txt)
        self.assertIn("Operatore di prova", txt)


class SelectionEngineTest(unittest.TestCase):
    """Analisi di più elementi scelti insieme, anche da cartelle diverse."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.d = self.tmp.name
        for rel, data in (("A/uno.txt", b"uno"), ("B/due.txt", b"due"),
                          ("A/sub/tre.txt", b"tre")):
            full = os.path.join(d, *rel.split("/"))
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "wb") as f:
                f.write(data)
        self.zip = os.path.join(d, "B", "pacco.zip")
        with zipfile.ZipFile(self.zip, "w") as z:
            z.writestr("dentro.txt", b"quattro")
        self.sel = [os.path.join(d, "A", "uno.txt"), os.path.join(d, "B", "due.txt"),
                    self.zip, os.path.join(d, "A", "sub")]

    def tearDown(self):
        self.tmp.cleanup()

    def test_selezione_da_cartelle_diverse(self):
        """Selezione da cartelle diverse: ogni file con il suo hash, archivi e cartelle aperti."""
        res = A.Engine(["SHA-256"]).analyze_many(self.sel)
        self.assertEqual(res["kind"], "selection")
        self.assertEqual(res["base"], self.d)
        got = {e["name"].replace("\\", "/"): e["hashes"]["SHA-256"] for e in res["contents"]}
        sha = lambda b: hashlib.sha256(b).hexdigest()
        self.assertEqual(got, {
            "A/uno.txt": sha(b"uno"),
            "B/due.txt": sha(b"due"),
            "B/pacco.zip": got["B/pacco.zip"],
            "B/pacco.zip › dentro.txt": sha(b"quattro"),
            "A/sub/tre.txt": sha(b"tre"),
        })
        with open(self.zip, "rb") as f:
            self.assertEqual(got["B/pacco.zip"], sha(f.read()))

    def test_impronta_indipendente_dall_ordine(self):
        """L'impronta complessiva non cambia se gli elementi sono scelti in un altro ordine."""
        r1 = A.Engine(["SHA-256"]).analyze_many(self.sel)
        r2 = A.Engine(["SHA-256"]).analyze_many(list(reversed(self.sel)))
        self.assertEqual(r1["main"], r2["main"])

    def test_doppioni_e_mancanti(self):
        """Un file scelto due volte compare una volta; un file sparito è segnalato come non trovato."""
        sel = self.sel + [self.sel[0], os.path.join(self.d, "manca.txt")]
        res = A.Engine(["MD5"]).analyze_many(sel)
        names = [e["name"].replace("\\", "/") for e in res["contents"]]
        self.assertEqual(names.count("A/uno.txt"), 1)
        missing = [e for e in res["contents"] if e["name"] == "manca.txt"]
        self.assertEqual(missing[0]["error"], "non trovato")

    def test_un_solo_elemento(self):
        """Selezione di un solo elemento: stessa analisi di sempre."""
        res = A.Engine(["MD5"]).analyze_many([self.sel[0]])
        self.assertEqual(res["kind"], "file")

    def test_report_della_selezione(self):
        """Report di una selezione: elementi scelti, cartella di riferimento e ogni file con il suo hash."""
        res = A.Engine(["SHA-256"]).analyze_many(self.sel)
        out = os.path.join(self.d, "r.txt")
        for ext in (["txt", "html"] + (["pdf"] if A.pdf_available() else [])):
            A.save_report(res, os.path.join(self.d, "r." + ext))
        with open(out, encoding="utf-8-sig") as f:
            txt = f.read()
        self.assertIn("Selezione multipla", txt)
        self.assertIn(self.d, txt)
        for e in res["contents"]:
            self.assertIn(e["name"], txt)
            self.assertIn(e["hashes"]["SHA-256"], txt)


class VersionTest(unittest.TestCase):
    def test_versione_coerente(self):
        """Versione del programma uguale a quella nelle proprietà dell'eseguibile."""
        with open(os.path.join(ROOT, "version_info.txt"), encoding="utf-8") as f:
            info = f.read()
        self.assertRegex(A.APP_VERSION, r"^\d+\.\d+\.\d+$")
        tup = "(%s, 0)" % ", ".join(A.APP_VERSION.split("."))
        self.assertIn("filevers=" + tup, info)
        self.assertIn("prodvers=" + tup, info)
        strings = re.findall(r"StringStruct\('(?:File|Product)Version', '([^']+)'\)", info)
        self.assertEqual(strings, [A.APP_VERSION + ".0"] * 2)
        self.assertIn("StringStruct('ProductName', '%s')" % A.APP_NAME, info)


if __name__ == "__main__":
    unittest.main()
