import json
import os
import subprocess
import sys
import tempfile
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(RAIZ, "gestor-marketplace")
SCRIPT = os.path.join(SKILL, "scripts", "gestor.py")
TAXAS = os.path.join(SKILL, "modelos", "taxas.exemplo.json")
sys.path.insert(0, os.path.join(SKILL, "scripts"))

import gestor  # noqa: E402
import margem  # noqa: E402


def rodar(*args):
    proc = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, timeout=20)
    return proc.returncode, proc.stdout, proc.stderr


class CalculoTest(unittest.TestCase):
    def test_margem_cli(self):
        cod, out, _ = rodar("margem", "--preco", "100", "--custo", "40", "--percentual", "10",
                            "--custo-fixo", "5", "--frete", "10", "--imposto", "6", "--outros-custos", "2")
        self.assertEqual(cod, 0)
        d = json.loads(out)
        self.assertEqual(d["tarifa_marketplace"], 15)
        self.assertEqual(d["lucro"], 27)
        self.assertEqual(d["margem_percentual"], 27)

    def test_preco_minimo_com_faixas(self):
        faixas = '[{"ate": 79.99, "percentual": 20, "custo_fixo": 4}, {"ate": null, "percentual": 14, "custo_fixo": 20}]'
        cod, out, _ = rodar("preco-minimo", "--custo", "52", "--faixas", faixas, "--margem", "20")
        self.assertEqual(cod, 0)
        d = json.loads(out)
        p = d["preco_minimo"]
        canal = margem.canal_de_dict("f", {"faixas": json.loads(faixas)})
        custos = margem.Custos(custo_produto=52)
        self.assertGreaterEqual(margem.lucro_exato(p, canal, custos) / p * 100, 20 - 1e-9)
        q = round(p - 0.01, 2)
        self.assertLess(margem.lucro_exato(q, canal, custos) / q * 100, 20)

    def test_comparar(self):
        cod, out, _ = rodar("comparar", "--preco", "129.90", "--custo", "52", "--frete", "18", "--imposto", "6",
                            "--taxas", TAXAS, "--canais", "mercadolivre_classico", "mercadolivre_premium")
        self.assertEqual(cod, 0)
        d = json.loads(out)
        self.assertEqual(d["melhor_canal"], "mercadolivre_classico")
        self.assertEqual([r["lucro"] for r in d["ranking"]], [36.52, 30.02])

    def test_erro_sem_tarifa(self):
        cod, out, err = rodar("margem", "--preco", "10", "--custo", "5")
        self.assertEqual(cod, 1)
        self.assertIn("erro", json.loads(err))


class NumeroTest(unittest.TestCase):
    def test_formatos(self):
        casos = {"1234.56": 1234.56, "1234,56": 1234.56, "1.234,56": 1234.56, "R$ 1.234,56": 1234.56,
                 "1,234.56": 1234.56, "49,90": 49.9, "": 0.0, "12%": 12.0}
        for texto, esperado in casos.items():
            with self.subTest(texto=texto):
                self.assertAlmostEqual(gestor.numero_br(texto, "x", 1), esperado)

    def test_invalido(self):
        with self.assertRaises(margem.ErroEntrada):
            gestor.numero_br("abc", "preco", 3)


class VendasTest(unittest.TestCase):
    def test_exemplo(self):
        cod, out, _ = rodar("vendas", os.path.join(SKILL, "modelos", "vendas_exemplo.csv"), "--taxas", TAXAS, "--imposto", "6")
        self.assertEqual(cod, 0)
        d = json.loads(out)
        self.assertEqual(d["total"]["pedidos"], 6)
        self.assertEqual(d["total"]["receita"], 1018.3)
        self.assertEqual(d["total"]["tarifas"], 228.38)  # inclui a tarifa real de 3,20 da linha do cabo
        self.assertEqual(d["total"]["lucro"], 279.33)
        self.assertEqual(d["avisos"], [])
        soma = sum(c["lucro"] for c in d["por_canal"])
        self.assertAlmostEqual(soma, d["total"]["lucro"], places=1)

    def test_prejuizo_avisos_e_virgula(self):
        csv_texto = (
            "canal,sku,quantidade,preco_unitario,custo_unitario\n"
            "loja_x,A,1,50.00,60.00\n"
            "loja_x,B,2,30.00,10.00\n"
            ",C,1,10,1\n"
        )
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as arq:
            arq.write(csv_texto)
        try:
            cod, out, _ = rodar("vendas", arq.name)
        finally:
            os.unlink(arq.name)
        self.assertEqual(cod, 0)
        d = json.loads(out)
        self.assertEqual([p["sku"] for p in d["com_prejuizo"]], ["A"])
        self.assertEqual(d["produtos"][0]["sku"], "B")
        self.assertTrue(any("ignorada" in a for a in d["avisos"]))
        self.assertTrue(any("tarifa = 0" in a for a in d["avisos"]))

    def test_colunas_faltando(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as arq:
            arq.write("sku;quantidade\nA;1\n")
        try:
            cod, _, err = rodar("vendas", arq.name)
        finally:
            os.unlink(arq.name)
        self.assertEqual(cod, 1)
        self.assertIn("Faltam colunas", json.loads(err)["erro"])


class SkillTest(unittest.TestCase):
    def test_frontmatter(self):
        with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as arq:
            texto = arq.read()
        self.assertTrue(texto.startswith("---\n"))
        cabecalho = texto.split("---\n")[1]
        self.assertIn("name: gestor-marketplace", cabecalho)
        self.assertIn("description:", cabecalho)


if __name__ == "__main__":
    unittest.main()
