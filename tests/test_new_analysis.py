# -*- coding: utf-8 -*-
"""Test del pulsante «Nuova analisi» sulla finestra vera del programma."""

import os
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import apphash as A  # noqa: E402

try:
    import tkinter as tk
except ImportError:  # Python senza interfaccia grafica
    tk = None


@unittest.skipIf(tk is None, "tkinter non disponibile")
class NewAnalysisTest(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:  # nessuna sessione grafica disponibile
            self.skipTest("Tk non disponibile: %s" % exc)
        self.root.withdraw()
        self.win = A.MainWindow(self.root)
        self.tmp = tempfile.TemporaryDirectory()
        self.file = os.path.join(self.tmp.name, "prova.txt")
        with open(self.file, "wb") as f:
            f.write(b"abc\n")

    def tearDown(self):
        try:
            self.root.destroy()
        except Exception:
            pass
        self.tmp.cleanup()

    def _analizza(self):
        w = self.win
        w.path_var.set(self.file)
        w.op_var.set("Operatore di prova")
        w.ref_var.set("Rif. 1/2026")
        w.cmp_var.set("hash atteso")
        w.start()
        deadline = time.time() + 10
        while w.result is None and time.time() < deadline:
            self.root.update()
            time.sleep(0.02)
        self.assertIsNotNone(w.result, "il calcolo non è terminato")
        self.root.update()

    def _azzerata(self):
        w = self.win
        self.assertIsNone(w.result)
        self.assertEqual(w.tree.get_children(), ())
        self.assertEqual(w.path_var.get(), "")
        self.assertEqual(w.ref_var.get(), "")
        self.assertEqual(w.cmp_var.get(), "")
        self.assertEqual(w.cmp_lbl.cget("text"), "")
        self.assertEqual(float(w.prog.cget("value")), 0.0)
        self.assertTrue(w.btn_save.instate(["disabled"]))
        self.assertTrue(w.btn_copy.instate(["disabled"]))
        self.assertTrue(w.btn_new.instate(["disabled"]))
        # restano operatore e algoritmi scelti
        self.assertEqual(w.op_var.get(), "Operatore di prova")
        self.assertTrue(w.algo_vars["SHA-256"].get())

    def test_pulsante_disattivo_all_avvio(self):
        """All'apertura il pulsante «Nuova analisi» è disattivato."""
        self.assertTrue(self.win.btn_new.instate(["disabled"]))

    def test_dopo_il_calcolo_si_attiva(self):
        """Al termine del calcolo il pulsante «Nuova analisi» si attiva."""
        self._analizza()
        self.assertTrue(self.win.btn_new.instate(["!disabled"]))
        self.assertTrue(self.win.tree.get_children())

    def test_azzera_dopo_report_salvato(self):
        """Report salvato: «Nuova analisi» azzera la finestra senza chiedere conferma."""
        self._analizza()
        self.win.saved = True
        with mock.patch("tkinter.messagebox.askyesno") as ask:
            self.win.new_analysis()
        ask.assert_not_called()
        self._azzerata()

    def test_conferma_se_report_non_salvato(self):
        """Report non salvato: chiede conferma e, se si risponde Sì, azzera la finestra."""
        self._analizza()
        with mock.patch("tkinter.messagebox.askyesno", return_value=True) as ask:
            self.win.new_analysis()
        ask.assert_called_once()
        self._azzerata()

    def test_rinuncia_mantiene_i_risultati(self):
        """Report non salvato: se si risponde No, i risultati restano dove sono."""
        self._analizza()
        with mock.patch("tkinter.messagebox.askyesno", return_value=False):
            self.win.new_analysis()
        self.assertIsNotNone(self.win.result)
        self.assertTrue(self.win.tree.get_children())
        self.assertEqual(self.win.path_var.get(), self.file)

    def test_nuovo_calcolo_dopo_azzeramento(self):
        """Dopo l'azzeramento si può eseguire subito un nuovo calcolo."""
        self._analizza()
        self.win.saved = True
        self.win.new_analysis()
        self._analizza()
        self.assertEqual(self.win.result["main"]["SHA-256"],
                         "edeaaff3f1774ad2888673770c6d64097e391bc362d7d6fb34982ddf0efd18cb")


    def test_trascinamenti_da_cartelle_diverse(self):
        """Due trascinamenti da cartelle diverse: entrambi i file finiscono nello stesso calcolo."""
        w = self.win
        d2 = os.path.join(self.tmp.name, "altra")
        os.makedirs(d2)
        other = os.path.join(d2, "seconda.txt")
        with open(other, "wb") as f:
            f.write(b"seconda")
        w.on_drop([self.file])
        w.on_drop([other])
        self.assertEqual(len(w.sel), 2)
        self.assertEqual(len(w.tree.get_children()), 2)  # anteprima della selezione
        self.assertTrue(w.path_entry.instate(["readonly"]))
        w.start()
        deadline = time.time() + 10
        while w.result is None and time.time() < deadline:
            self.root.update()
            time.sleep(0.02)
        self.assertEqual(w.result["kind"], "selection")
        names = sorted(e["name"].replace("\\", "/") for e in w.result["contents"])
        self.assertEqual(names, ["altra/seconda.txt", "prova.txt"])

    def test_canc_toglie_un_elemento(self):
        """Prima del calcolo, Canc toglie dalla selezione l'elemento evidenziato."""
        w = self.win
        other = os.path.join(self.tmp.name, "b.txt")
        with open(other, "wb") as f:
            f.write(b"b")
        w.add_items([self.file, other])
        w.tree.selection_set("sel:1")
        w._remove_selected()
        self.assertEqual(w.sel, [os.path.abspath(self.file)])

    def test_trascinamento_dopo_analisi_avvia_nuova_selezione(self):
        """Dopo un'analisi con report salvato, un nuovo trascinamento ricomincia da capo."""
        self._analizza()
        self.win.saved = True
        other = os.path.join(self.tmp.name, "c.txt")
        with open(other, "wb") as f:
            f.write(b"c")
        self.win.on_drop([other])
        self.assertIsNone(self.win.result)
        self.assertEqual(self.win.sel, [os.path.abspath(other)])


if __name__ == "__main__":
    unittest.main()
